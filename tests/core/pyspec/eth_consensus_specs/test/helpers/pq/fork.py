from eth_consensus_specs.test.context import dump_skipping_message
from eth_consensus_specs.test.helpers.constants import (
    PQ,
)
from eth_consensus_specs.test.helpers.forks import is_post_pq
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_builder_pubkeys, xmss_pubkeys

PQ_FORK_TEST_META_TAGS = {
    "fork": PQ,
}


def skip_deposits_ignored(spec):
    """
    Skip a test inherited from an earlier fork that expects deposit requests
    after the PQ fork to be processed. They are ignored.
    """
    if is_post_pq(spec):
        dump_skipping_message("pq: deposit requests after the fork are ignored")


def get_registration_pq_data(xmss_pubkey, vrf_root):
    """
    The PQ material of a registration, the XMSS public key followed by VRF root.
    """
    return xmss_pubkey + vrf_root


def register_xmss_pubkeys(spec, state, indices=None):
    """
    Add a PQ registration of each validator's XMSS public key and VRF root.
    """
    if indices is None:
        indices = range(len(state.validators))
    for index in indices:
        state.validator_pq_registrations.append(
            spec.ValidatorPQRegistration(
                validator_index=index,
                pq_data=get_registration_pq_data(xmss_pubkeys[index], get_vrf_root(index)),
            )
        )


def register_builder_xmss_pubkeys(spec, state, indices=None):
    """
    Add a PQ registration of each builder's XMSS public key.
    """
    if indices is None:
        indices = range(len(state.builders))
    for index in indices:
        state.builder_pq_registrations.append(
            spec.BuilderPQRegistration(
                builder_pubkey=state.builders[index].pubkey, pq_data=xmss_builder_pubkeys[index]
            )
        )


def run_fork_test(post_spec, pre_state):
    yield "pre", pre_state

    post_state = post_spec.upgrade_to_pq(pre_state.copy())

    # Stable fields
    stable_fields = [
        "genesis_time",
        "genesis_validators_root",
        "slot",
        "latest_block_header",
        "block_roots",
        "state_roots",
        "historical_roots",
        "randao_mixes",
        "slashings",
        "justification_bits",
        "previous_justified_checkpoint",
        "current_justified_checkpoint",
        "finalized_checkpoint",
        "latest_block_hash",
        "next_withdrawal_index",
        "next_withdrawal_validator_index",
        "historical_summaries",
        "deposit_balance_to_consume",
        "exit_balance_to_consume",
        "earliest_exit_epoch",
        "consolidation_balance_to_consume",
        "earliest_consolidation_epoch",
        "pending_partial_withdrawals",
        "pending_consolidations",
        "next_withdrawal_builder_index",
        "execution_payload_availability",
        "latest_execution_payload_bid",
        "payload_expected_withdrawals",
        "ptc_window",
    ]
    for field in stable_fields:
        assert getattr(pre_state, field) == getattr(post_state, field)
    assert len(post_state.validator_preregistrations) == 0

    # Every validator moves to the PQ registry at the same index. A registration
    # of a key derived from a validator's BLS public key is ignored.
    validator_legacy_pubkeys = [
        post_spec.compute_legacy_xmss_pubkey(validator.pubkey) for validator in pre_state.validators
    ]
    registered = {
        int(registration.validator_index): registration.pq_data
        for registration in pre_state.validator_pq_registrations
        if registration.pq_data[:32] not in validator_legacy_pubkeys
    }
    # Registered validators that are active and already exiting keep their
    # places. The others that are active stay active in the places left, largest
    # effective balance first and then lowest index; the rest join the inactive
    # set
    fork_epoch = post_state.fork.epoch
    active = [
        index
        for index in sorted(registered)
        if pre_state.validators[index].activation_epoch
        <= fork_epoch
        < pre_state.validators[index].exit_epoch
    ]
    exiting = [
        index
        for index in active
        if pre_state.validators[index].exit_epoch != post_spec.FAR_FUTURE_EPOCH
    ]
    candidates = [index for index in active if index not in exiting]
    candidates.sort(
        key=lambda index: int(pre_state.validators[index].effective_balance), reverse=True
    )
    room = max(0, int(post_spec.config.MAX_ACTIVE_VALIDATORS) - len(exiting))
    kept = set(candidates[:room])
    for index, (pre_validator, post_validator) in enumerate(
        zip(pre_state.validators, post_state.validators[: len(pre_state.validators)], strict=True)
    ):
        assert post_validator.withdrawal_credentials == pre_validator.withdrawal_credentials
        assert post_validator.effective_balance == pre_validator.effective_balance
        assert post_validator.slashed == pre_validator.slashed
        # A registered validator scheduled to activate after the fork is
        # activated again under the cap
        if index in registered and (
            fork_epoch < pre_validator.activation_epoch < post_spec.FAR_FUTURE_EPOCH
        ):
            assert post_validator.activation_epoch == post_spec.FAR_FUTURE_EPOCH
        else:
            assert post_validator.activation_epoch == pre_validator.activation_epoch
        if index in registered:
            pq_data = registered[index]
            assert post_validator.pubkey == pq_data[:32]
            assert post_validator.vrf_root == pq_data[32:]
            is_inactive = index in candidates and index not in kept
            if is_inactive:
                assert post_validator.exit_epoch == fork_epoch
                assert post_validator.withdrawable_epoch == post_spec.FAR_FUTURE_EPOCH
            else:
                assert post_validator.exit_epoch == pre_validator.exit_epoch
                assert post_validator.withdrawable_epoch == pre_validator.withdrawable_epoch
            assert post_spec.is_in_inactive_set(post_validator, fork_epoch) == is_inactive
        else:
            assert post_validator.pubkey == post_spec.compute_legacy_xmss_pubkey(
                pre_validator.pubkey
            )
            assert post_validator.vrf_root == post_spec.compute_legacy_vrf_root(
                pre_validator.pubkey
            )
            assert post_validator.exit_epoch == min(pre_validator.exit_epoch, post_state.fork.epoch)
            # In the inactive set if it was active and not exiting, with an execution address
            is_inactive = (
                not pre_validator.slashed
                and pre_validator.activation_epoch <= fork_epoch
                and pre_validator.exit_epoch == post_spec.FAR_FUTURE_EPOCH
                and pre_validator.withdrawal_credentials[:1]
                in (
                    post_spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX,
                    post_spec.COMPOUNDING_WITHDRAWAL_PREFIX,
                )
            )
            if pre_validator.slashed:
                assert post_validator.withdrawable_epoch == pre_validator.withdrawable_epoch
            elif is_inactive:
                assert post_validator.withdrawable_epoch == post_spec.FAR_FUTURE_EPOCH
            else:
                assert post_validator.withdrawable_epoch == min(
                    pre_validator.withdrawable_epoch,
                    post_state.fork.epoch
                    + post_spec.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY,
                )
            assert post_spec.is_in_inactive_set(post_validator, fork_epoch) == is_inactive

    # The proposer lookahead is computed again from the validators that stay
    # active
    active_indices = post_spec.get_active_validator_indices(post_state, fork_epoch)
    if len(active_indices) == 0:
        assert post_state.proposer_lookahead == pre_state.proposer_lookahead
    else:
        proposers = []
        for offset in range(post_spec.MIN_SEED_LOOKAHEAD + 1):
            proposers.extend(post_spec.get_beacon_proposer_indices(post_state, fork_epoch + offset))
        assert list(post_state.proposer_lookahead) == proposers
        for index in post_state.proposer_lookahead[: post_spec.SLOTS_PER_EPOCH]:
            assert index in active_indices

    # Deposits stop at the fork, which applies every pending deposit: a top-up
    # is credited to its validator, and a deposit for a new key creates a
    # validator that is exited at once so that the sweep refunds it
    assert len(post_state.pending_deposits) == 0
    pre_pubkeys = [validator.pubkey for validator in pre_state.validators]
    expected_balances = [int(balance) for balance in pre_state.balances]
    new_pubkeys = []
    for deposit in pre_state.pending_deposits:
        if deposit.pubkey in pre_pubkeys:
            expected_balances[pre_pubkeys.index(deposit.pubkey)] += int(deposit.amount)
        elif deposit.pubkey in new_pubkeys:
            index = len(pre_pubkeys) + new_pubkeys.index(deposit.pubkey)
            expected_balances[index] += int(deposit.amount)
        else:
            new_pubkeys.append(deposit.pubkey)
            expected_balances.append(int(deposit.amount))
    assert [int(balance) for balance in post_state.balances] == expected_balances
    assert len(post_state.validators) == len(pre_state.validators) + len(new_pubkeys)
    for offset, pubkey in enumerate(new_pubkeys):
        validator = post_state.validators[len(pre_state.validators) + offset]
        assert validator.pubkey == post_spec.compute_legacy_xmss_pubkey(pubkey)
        assert validator.exit_epoch == fork_epoch
        assert validator.withdrawable_epoch == (
            fork_epoch + post_spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
        )

    # The aggregator window is empty for the previous epoch and filled for the
    # current and lookahead epochs
    start_slot = post_spec.compute_start_slot_at_epoch(post_spec.get_current_epoch(post_state))
    for offset, aggregation_committees in enumerate(post_state.aggregation_committee_window):
        if offset < post_spec.SLOTS_PER_EPOCH:
            assert len(aggregation_committees) == 0
        else:
            slot = post_spec.Slot(start_slot + offset - post_spec.SLOTS_PER_EPOCH)
            assert aggregation_committees == post_spec.compute_aggregation_committees(
                post_state, slot
            )

    # Sync committees are removed
    assert not hasattr(post_state, "current_sync_committee")
    assert not hasattr(post_state, "next_sync_committee")

    # Every builder moves to the PQ registry at the same index. A registration
    # of a key derived from a builder's BLS public key is ignored.
    builder_legacy_pubkeys = [
        post_spec.compute_legacy_xmss_pubkey(builder.pubkey) for builder in pre_state.builders
    ]
    registered_builders = {
        registration.builder_pubkey: registration.pq_data
        for registration in pre_state.builder_pq_registrations
        if registration.pq_data not in builder_legacy_pubkeys
    }
    assert len(post_state.builders) == len(pre_state.builders)
    for pre_builder, post_builder in zip(pre_state.builders, post_state.builders, strict=True):
        assert post_builder.execution_address == pre_builder.execution_address
        assert post_builder.balance == pre_builder.balance
        if pre_builder.pubkey in registered_builders:
            assert post_builder.pubkey == registered_builders[pre_builder.pubkey]
            assert post_builder.withdrawable_epoch == pre_builder.withdrawable_epoch
        else:
            assert post_builder.pubkey == post_spec.compute_legacy_xmss_pubkey(pre_builder.pubkey)
            assert post_builder.withdrawable_epoch != post_spec.FAR_FUTURE_EPOCH

    assert pre_state.fork.current_version == post_state.fork.previous_version
    assert post_state.fork.current_version == post_spec.config.PQ_FORK_VERSION
    assert post_state.fork.epoch == post_spec.get_current_epoch(post_state)

    yield "post", post_state

    return post_state
