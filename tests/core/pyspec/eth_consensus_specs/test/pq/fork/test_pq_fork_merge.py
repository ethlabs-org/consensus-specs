from eth_consensus_specs.test.context import (
    _with_config_overrides_emit,
    spec_test,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.attesting_set import get_core, is_outside_core
from eth_consensus_specs.test.helpers.pq.fork import (
    PQ_FORK_TEST_META_TAGS,
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.utils import with_meta_tags

CAP = 32
ADDRESS = b"\x22" * 20
ETH = 10**9


def set_compounding_credentials(spec, state):
    for validator in state.validators:
        validator.withdrawal_credentials = (
            spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
        )


def set_balance(state, index, eth):
    state.validators[index].effective_balance = eth * ETH
    state.balances[index] = eth * ETH


def get_registration(state, index):
    return next(r for r in state.validator_pq_registrations if r.validator_index == index)


def set_sweep_threshold(state, index, eth):
    get_registration(state, index).sweep_threshold = eth


def register_consolidation(spec, state, source, target):
    """
    Register for ``source`` a consolidation into ``target``, repeating the
    target's PQ data and sweep threshold.
    """
    target_registration = get_registration(state, target)
    state.validator_pq_registrations.append(
        spec.ValidatorPQRegistration(
            validator_index=source,
            target_index=target,
            pq_data=target_registration.pq_data,
            sweep_threshold=target_registration.sweep_threshold,
        )
    )


def run_upgrade(post_spec, state):
    yield "pre", state
    post_state = post_spec.upgrade_to_pq(state.copy())
    yield "post", post_state
    return post_state


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@_with_config_overrides_emit({"CORE_SIZE": CAP}, emitted_fork=PQ)
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_merges_validators_sharing_a_key(spec, phases, state):
    set_compounding_credentials(spec, state)
    set_balance(state, 3, 1000)
    set_balance(state, 5, 1500)
    set_balance(state, 9, 700)
    # Not merged, at the old cap
    set_balance(state, 10, 2048)
    # A consolidation into 5 and a partial withdrawal from 9 are queued. The
    # consolidation is queued as by an earlier request, since the mainnet
    # genesis state has no consolidation churn to queue one now.
    source = state.validators[40]
    source.exit_epoch = spec.compute_activation_exit_epoch(spec.get_current_epoch(state))
    source.withdrawable_epoch = source.exit_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    state.pending_consolidations.append(spec.PendingConsolidation(source_index=40, target_index=5))
    state.pending_partial_withdrawals.append(
        spec.PendingPartialWithdrawal(validator_index=9, amount=10 * ETH, withdrawable_epoch=7)
    )
    register_xmss_pubkeys(
        spec, state, [i for i in range(len(state.validators)) if i not in (5, 9, 40)]
    )
    set_sweep_threshold(state, 3, 8192)
    register_consolidation(spec, state, 5, 3)
    register_consolidation(spec, state, 9, 3)
    total_balance = sum(state.balances)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    epoch = post_state.fork.epoch
    assert sum(post_state.balances) == total_balance
    # 3 takes the balances of 5 and 9, above the old cap, and attests
    assert post_state.balances[3] == 3200 * ETH
    assert post_state.validators[3].effective_balance == 3200 * ETH
    assert post_spec.get_max_effective_balance(post_state.validators[3]) == 8192 * ETH
    # The cap is stored in bytes 1 and 2 of the credentials, the address kept
    credentials = post_state.validators[3].withdrawal_credentials
    assert credentials[1:3] == (8192).to_bytes(2, "little")
    assert credentials[12:] == ADDRESS
    assert 3 in get_core(post_spec, post_state, post_state.fork.epoch)
    assert post_spec.get_max_effective_balance(post_state.validators[3]) == 8192 * ETH
    assert post_state.validators[3].pubkey == xmss_pubkeys[3]
    assert post_state.validators[3].vrf_root == get_vrf_root(3)
    # 5 and 9 are exited with nothing, hold no key, and never propose
    for index in (5, 9):
        validator = post_state.validators[index]
        assert post_state.balances[index] == 0
        assert validator.effective_balance == 0
        assert validator.exit_epoch == validator.withdrawable_epoch == epoch
        assert post_state.validators[index].pubkey == post_spec.compute_legacy_xmss_pubkey(
            state.validators[index].pubkey
        )
        assert index not in get_core(post_spec, post_state, post_state.fork.epoch)
        assert not is_outside_core(post_spec, post_state, index, epoch)
        assert index not in post_state.proposer_lookahead
    pubkeys = [validator.pubkey for validator in post_state.validators]
    assert pubkeys.count(xmss_pubkeys[3]) == 1
    # The queued consolidation and withdrawal now name 3
    assert post_state.pending_consolidations[0].source_index == 40
    assert post_state.pending_consolidations[0].target_index == 3
    assert post_state.pending_partial_withdrawals[0].validator_index == 3
    # A validator that was not merged keeps the old cap, and so its sweep
    assert post_spec.get_max_effective_balance(post_state.validators[10]) == 2048 * ETH


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_merge_above_cap(spec, phases, state):
    set_compounding_credentials(spec, state)
    set_balance(state, 0, 6000)
    set_balance(state, 1, 6000)
    register_xmss_pubkeys(spec, state, [i for i in range(len(state.validators)) if i != 1])
    set_sweep_threshold(state, 0, 8192)
    register_consolidation(spec, state, 1, 0)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    # The balance above the cap stays on the target for the sweep
    assert post_state.balances[0] == 12000 * ETH
    assert post_state.validators[0].effective_balance == 8192 * ETH
    assert post_state.balances[1] == 0


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_merge_eth1_source(spec, phases, state):
    set_compounding_credentials(spec, state)
    # A `0x01` source with the target's address
    state.validators[7].withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    register_xmss_pubkeys(spec, state, [i for i in range(len(state.validators)) if i != 7])
    register_consolidation(spec, state, 7, 2)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    epoch = post_state.fork.epoch
    assert post_state.balances[2] == 64 * ETH
    assert post_state.validators[2].effective_balance == 64 * ETH
    # Neither validator's credentials change
    assert (
        post_state.validators[2].withdrawal_credentials
        == state.validators[2].withdrawal_credentials
    )
    assert (
        post_state.validators[7].withdrawal_credentials
        == state.validators[7].withdrawal_credentials
    )
    assert 2 in get_core(post_spec, post_state, post_state.fork.epoch)
    assert post_state.balances[7] == 0
    assert post_state.validators[7].exit_epoch == epoch
    assert post_state.validators[7].pubkey == post_spec.compute_legacy_xmss_pubkey(
        state.validators[7].pubkey
    )


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_consolidations_dropped_or_kept(spec, phases, state):
    set_compounding_credentials(spec, state)
    # 11 names a target at another address and 12 a target with `0x01`
    # credentials, both kept as in Heze; 13 names 15, which registered a
    # consolidation itself; 14 and 16 repeat stale PQ data or sweep threshold
    state.validators[3].withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x44" * 20
    )
    state.validators[4].withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    sources = [11, 12, 13, 14, 15, 16]
    register_xmss_pubkeys(
        spec, state, [i for i in range(len(state.validators)) if i not in sources]
    )
    register_consolidation(spec, state, 11, 3)
    register_consolidation(spec, state, 12, 4)
    register_consolidation(spec, state, 15, 5)
    register_consolidation(spec, state, 13, 15)
    register_consolidation(spec, state, 14, 6)
    register_consolidation(spec, state, 16, 6)
    get_registration(state, 14).pq_data = b"\x99" * 72
    get_registration(state, 16).sweep_threshold = 4096

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    epoch = post_state.fork.epoch
    for index in [13, 14, 16]:
        # Not consolidated: it keeps its balance, holds no key, and is exited
        assert post_state.balances[index] == state.balances[index]
        assert post_state.validators[index].pubkey == post_spec.compute_legacy_xmss_pubkey(
            state.validators[index].pubkey
        )
        assert post_state.validators[index].exit_epoch == epoch
    for source, target in [(11, 3), (12, 4), (15, 5)]:
        assert post_state.balances[source] == 0
        assert post_state.balances[target] == state.balances[target] + state.balances[source]
    # The `0x01` target keeps 32 ETH effective, and the sweep takes the rest
    assert post_state.validators[4].effective_balance == 32 * ETH
    assert (
        post_state.validators[4].withdrawal_credentials
        == state.validators[4].withdrawal_credentials
    )


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_applies_sweep_thresholds(spec, phases, state):
    set_compounding_credentials(spec, state)
    set_balance(state, 0, 2048)
    # 1 is `0x01` and chooses 2,048, so it switches to `0x02`
    state.validators[1].withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    register_xmss_pubkeys(spec, state)
    # 0 lowers its maximum to 32 ETH below its balance; 2 asks for 2,048,
    # which it already has; 3 asks for a value out of range
    set_sweep_threshold(state, 0, 32)
    set_sweep_threshold(state, 1, 2048)
    set_sweep_threshold(state, 2, 2048)
    set_sweep_threshold(state, 3, 9000)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    assert post_state.validators[0].effective_balance == 32 * ETH
    assert post_spec.get_max_effective_balance(post_state.validators[0]) == 32 * ETH
    assert post_state.balances[0] == 2048 * ETH
    assert post_spec.is_partially_withdrawable_validator(
        post_state.validators[0], post_state.balances[0]
    )
    assert post_spec.has_compounding_withdrawal_credential(post_state.validators[1])
    assert post_spec.get_max_effective_balance(post_state.validators[1]) == 2048 * ETH
    for index in (2, 3):
        assert (
            post_state.validators[index].withdrawal_credentials
            == state.validators[index].withdrawal_credentials
        )


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_merge_to_exactly_electra_cap(spec, phases, state):
    set_compounding_credentials(spec, state)
    set_balance(state, 0, 1024)
    set_balance(state, 1, 1024)
    register_xmss_pubkeys(spec, state, [i for i in range(len(state.validators)) if i != 1])
    register_consolidation(spec, state, 1, 0)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    target = post_state.validators[0]
    assert target.effective_balance == 2048 * ETH
    # Not above the default cap, so the credentials are not rewritten
    assert target.withdrawal_credentials == state.validators[0].withdrawal_credentials
    assert post_spec.get_max_effective_balance(target) == 2048 * ETH


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_deposit_to_merged_validator(spec, phases, state):
    set_compounding_credentials(spec, state)
    register_xmss_pubkeys(spec, state, [i for i in range(len(state.validators)) if i != 5])
    register_consolidation(spec, state, 5, 3)
    amount = 10 * ETH
    state.pending_deposits.append(
        spec.PendingDeposit(
            pubkey=state.validators[5].pubkey,
            withdrawal_credentials=state.validators[5].withdrawal_credentials,
            amount=amount,
            slot=spec.GENESIS_SLOT,
        )
    )

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    target_balance = post_state.balances[3]
    post_spec.process_pending_deposits(post_state)

    # The deposit tops up the merged validator, not the target, and the sweep
    # can withdraw it at once
    assert post_state.balances[5] == amount
    assert post_state.balances[3] == target_balance
    assert post_spec.is_fully_withdrawable_validator(
        post_state.validators[5], post_state.balances[5], post_spec.get_current_epoch(post_state)
    )
