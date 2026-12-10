from eth_consensus_specs.test.context import (
    expect_assertion_error,
    ForkMeta,
    get_copy_of_spec,
    never_bls,
    spec_with_config_overrides,
    with_fork_metas,
)
from eth_consensus_specs.test.helpers.attestations import (
    build_attestation_data,
    next_slots_with_attestations,
    state_transition_with_full_block,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block,
    build_empty_block_for_next_slot,
    sign_block,
)
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.deposits import prepare_deposit_request
from eth_consensus_specs.test.helpers.fork_transition import (
    _state_transition_and_sign_block_at_slot,
    state_transition_across_slots,
)
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.attestations import (
    get_single_attestations,
    next_epoch_with_attestations,
)
from eth_consensus_specs.test.helpers.pq.fork import register_xmss_pubkeys
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block

ADDRESS = b"\x22" * 20


def _transition_to_pq_after_full_payload(spec, post_spec, state, fork_epoch, pre_tag, requests):
    """
    Build blocks up to the last pre-fork slot, whose bid commits to
    ``requests``, then upgrade the state at the fork slot. Return the pre-fork
    blocks and the post-fork state.
    """
    last_pre_fork_slot = spec.Uint64(fork_epoch) * spec.SLOTS_PER_EPOCH - 1
    blocks = [
        pre_tag(block)
        for block in state_transition_across_slots(spec, state, last_pre_fork_slot - 1)
    ]

    block = build_empty_block_for_next_slot(spec, state)
    bid = block.body.signed_execution_payload_bid.message
    bid.execution_requests_root = spec.hash_tree_root(requests)
    bid.block_hash = spec.Hash32(b"\x42" * 32)
    blocks.append(pre_tag(state_transition_and_sign_block(spec, state, block)))
    assert state.slot == last_pre_fork_slot

    spec.process_slots(state, state.slot + 1)
    state = post_spec.upgrade_to_pq(state)

    return blocks, state


def _prepare_pre_fork_deposit_requests(spec, state):
    return spec.DepositRequests(
        data=[
            prepare_deposit_request(
                spec, len(state.validators), spec.MIN_ACTIVATION_BALANCE, signed=True
            )
        ]
    )


def _to_post_fork_deposit_requests(post_spec, deposits):
    return post_spec.ssz_deserialize(post_spec.DepositRequests, post_spec.ssz_serialize(deposits))


def _build_block_on_full_parent(post_spec, state, requests):
    block = build_empty_block(post_spec, state, slot=state.slot)
    block.body.signed_execution_payload_bid.message.parent_block_hash = (
        state.latest_execution_payload_bid.block_hash
    )
    block.body.parent_execution_requests = requests
    return block


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=2)])
def test_transition_full_last_pre_fork_payload(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that the first PQ block can build on the full payload of the last
    Heze block, whose bid commits to the Heze ``ExecutionRequests`` type, and
    processes its deposit requests.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"PQ_FORK_EPOCH": fork_epoch}
    )
    register_xmss_pubkeys(spec, state)
    yield "pre", state

    deposits = _prepare_pre_fork_deposit_requests(spec, state)
    blocks, state = _transition_to_pq_after_full_payload(
        spec, post_spec, state, fork_epoch, pre_tag, spec.ExecutionRequests(deposits=deposits)
    )
    requests = post_spec.ExecutionRequests(
        deposits=_to_post_fork_deposit_requests(post_spec, deposits)
    )
    assert (
        post_spec.hash_tree_root(requests)
        != state.latest_execution_payload_bid.execution_requests_root
    )

    block = _build_block_on_full_parent(post_spec, state, requests)
    pre_pending_deposits_len = len(state.pending_deposits)
    post_spec.process_block(state, block)
    block.state_root = state.hash_tree_root()
    blocks.append(post_tag(sign_block(post_spec, state, block)))

    assert state.latest_block_hash == post_spec.Hash32(b"\x42" * 32)
    assert len(state.pending_deposits) == pre_pending_deposits_len + 1

    yield "blocks", blocks
    yield "post", state


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=2)])
def test_transition_full_last_pre_fork_payload_with_pq_key_change(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that the first PQ block processes the PQ registration requests of the
    full payload of the last Heze block under PQ rules, so a request that would
    change the key of a validator registered in the state that the upgrade
    starts from is ignored.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"PQ_FORK_EPOCH": fork_epoch}
    )
    validator_index = 0
    state.validators[validator_index].withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    register_xmss_pubkeys(spec, state)
    yield "pre", state

    deposits = _prepare_pre_fork_deposit_requests(spec, state)
    new_pubkey = xmss_pubkeys[len(state.validators)]
    registrations = spec.ValidatorPQRegistrationRequests(
        data=[
            spec.ValidatorPQRegistrationRequest(
                source_address=ADDRESS,
                validator_pubkey=state.validators[validator_index].pubkey,
                pq_data=new_pubkey + b"\x33" * 32,
            )
        ]
    )
    pre_fork_requests = spec.ExecutionRequests(
        deposits=deposits, validator_pq_registrations=registrations
    )
    blocks, state = _transition_to_pq_after_full_payload(
        spec, post_spec, state, fork_epoch, pre_tag, pre_fork_requests
    )
    assert (
        post_spec.get_validator_xmss_pubkey(state, validator_index)
        == (xmss_pubkeys[validator_index])
    )
    requests = post_spec.ExecutionRequests(
        deposits=_to_post_fork_deposit_requests(post_spec, deposits),
        validator_pq_registrations=registrations,
    )

    block = _build_block_on_full_parent(post_spec, state, requests)
    pre_pending_deposits_len = len(state.pending_deposits)
    post_spec.process_block(state, block)
    block.state_root = state.hash_tree_root()
    blocks.append(post_tag(sign_block(post_spec, state, block)))

    assert state.latest_block_hash == post_spec.Hash32(b"\x42" * 32)
    assert len(state.pending_deposits) == pre_pending_deposits_len + 1
    assert (
        post_spec.get_validator_xmss_pubkey(state, validator_index)
        == (xmss_pubkeys[validator_index])
    )
    assert post_spec.get_validator_vrf_root(state, validator_index) != b"\x33" * 32

    yield "blocks", blocks
    yield "post", state


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=2)])
def test_transition_full_last_pre_fork_payload_with_voluntary_exit(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that the first PQ block cannot add voluntary exit requests to the
    requests of a full pre-fork parent, since its bid does not commit to them.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"PQ_FORK_EPOCH": fork_epoch}
    )
    register_xmss_pubkeys(spec, state)
    yield "pre", state

    deposits = _prepare_pre_fork_deposit_requests(spec, state)
    blocks, state = _transition_to_pq_after_full_payload(
        spec, post_spec, state, fork_epoch, pre_tag, spec.ExecutionRequests(deposits=deposits)
    )
    requests = post_spec.ExecutionRequests(
        deposits=_to_post_fork_deposit_requests(post_spec, deposits),
        voluntary_exits=post_spec.VoluntaryExitRequests(
            data=[post_spec.VoluntaryExitRequest(pubkey=xmss_pubkeys[0])]
        ),
    )

    block = _build_block_on_full_parent(post_spec, state, requests)
    expect_assertion_error(lambda: post_spec.process_block(state, block))
    blocks.append(post_tag(sign_block(post_spec, state, block)))

    yield "blocks", blocks
    yield "post", None


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=2)])
@never_bls
def test_transition_with_reserve(state, fork_epoch, spec, post_spec, pre_tag, post_tag):
    """
    Blocks across the fork when some validators with an execution withdrawal
    address did not register: they join the reserve and are paid after the
    fork, while the registered ones attest.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"PQ_FORK_EPOCH": fork_epoch}
    )
    count = len(state.validators)
    for index in range(count):
        state.validators[index].withdrawal_credentials = (
            spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
        )
    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    # The upgrade draws the proposers from the signers, so every block after it
    # has a proposer with a key
    unregistered = [count - 3, count - 2, count - 1]
    # Registered before the pre state, so that the vector replays
    register_xmss_pubkeys(spec, state, [i for i in range(count) if i not in unregistered])
    yield "pre", state

    blocks = [pre_tag(block) for block in state_transition_across_slots(spec, state, fork_slot - 1)]
    spec.process_slots(state, fork_slot)
    state = post_spec.upgrade_to_pq(state)
    for index in unregistered:
        assert post_spec.is_reserve_validator(state, index, fork_epoch)
    pre_balances = [int(balance) for balance in state.balances]

    for fill_prev_epoch in (False, True):
        new_blocks = next_epoch_with_attestations(
            post_spec, state, fill_cur_epoch=True, fill_prev_epoch=fill_prev_epoch
        )
        blocks += [post_tag(block) for block in new_blocks]

    current_epoch = post_spec.get_current_epoch(state)
    for index in unregistered:
        assert post_spec.is_reserve_validator(state, index, current_epoch)
        assert int(state.balances[index]) > pre_balances[index]
    yield "blocks", blocks
    yield "post", state


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=2)])
def test_transition_full_last_pre_fork_payload_with_late_registration(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that a PQ registration request in the full payload of the last Heze
    block, for a validator that did not register, is processed by the first PQ
    block as a late registration.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"PQ_FORK_EPOCH": fork_epoch}
    )
    validator_index = 0
    for validator in state.validators:
        validator.withdrawal_credentials = (
            spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
        )
    register_xmss_pubkeys(spec, state, range(1, len(state.validators)))
    yield "pre", state

    key_index = len(state.validators)
    pq_data = xmss_pubkeys[key_index] + get_vrf_root(key_index)
    registrations = spec.ValidatorPQRegistrationRequests(
        data=[
            spec.ValidatorPQRegistrationRequest(
                source_address=ADDRESS,
                validator_pubkey=state.validators[validator_index].pubkey,
                pq_data=pq_data,
            )
        ]
    )
    blocks, state = _transition_to_pq_after_full_payload(
        spec,
        post_spec,
        state,
        fork_epoch,
        pre_tag,
        spec.ExecutionRequests(validator_pq_registrations=registrations),
    )
    # Not registered at the upgrade, so it is in the reserve
    assert post_spec.is_reserve_validator(state, validator_index, fork_epoch)
    assert post_spec.get_validator_xmss_pubkey(state, validator_index) == post_spec.XMSSPubkey()

    block = _build_block_on_full_parent(
        post_spec, state, post_spec.ExecutionRequests(validator_pq_registrations=registrations)
    )
    post_spec.process_block(state, block)
    block.state_root = state.hash_tree_root()
    blocks.append(post_tag(sign_block(post_spec, state, block)))

    assert post_spec.get_validator_xmss_pubkey(state, validator_index) == xmss_pubkeys[key_index]
    assert state.validators[validator_index].activation_eligibility_epoch == fork_epoch + 1

    yield "blocks", blocks
    yield "post", state


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=2)])
@never_bls
def test_transition_merged_target_above_electra_cap_attests(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Blocks across the fork when two validators registered consolidation entries
    naming a third: the upgrade merges them into a target above ``MAX_EFFECTIVE_BALANCE_ELECTRA``, which
    attests and is paid from the first epoch after the fork.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"PQ_FORK_EPOCH": fork_epoch}
    )
    for validator in state.validators:
        validator.withdrawal_credentials = (
            spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
        )
    target, merged = 0, [1, 2]
    for index in [target] + merged:
        state.validators[index].effective_balance = 1000 * spec.EFFECTIVE_BALANCE_INCREMENT
        state.balances[index] = 1000 * spec.EFFECTIVE_BALANCE_INCREMENT
    register_xmss_pubkeys(spec, state, [i for i in range(len(state.validators)) if i not in merged])
    for index in merged:
        state.validator_pq_registrations.append(
            spec.ValidatorPQRegistration(
                validator_index=index,
                pq_data=spec.PQ_CONSOLIDATION_PREFIX + state.validators[target].pubkey,
            )
        )
    yield "pre", state

    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    blocks = [pre_tag(block) for block in state_transition_across_slots(spec, state, fork_slot - 1)]
    spec.process_slots(state, fork_slot)
    state = post_spec.upgrade_to_pq(state)
    effective_balance = state.validators[target].effective_balance
    assert effective_balance > post_spec.MAX_EFFECTIVE_BALANCE_ELECTRA
    assert post_spec.is_attesting_validator(state, target, fork_epoch)
    pre_balance = state.balances[target]

    for fill_prev_epoch in (False, True):
        new_blocks = next_epoch_with_attestations(
            post_spec, state, fill_cur_epoch=True, fill_prev_epoch=fill_prev_epoch
        )
        blocks += [post_tag(block) for block in new_blocks]

    current_epoch = post_spec.get_current_epoch(state)
    assert post_spec.is_attesting_validator(state, target, current_epoch)
    assert state.validators[target].effective_balance == effective_balance
    assert state.balances[target] > pre_balance
    for index in merged:
        assert state.balances[index] == 0
    yield "blocks", blocks
    yield "post", state


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=3)])
@never_bls
def test_transition_epoch_before_upgrade_stays_unjustified(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Only the registered half of the validators, the attesting set from the
    upgrade on, votes in the epoch before the upgrade, so Heze does not justify
    it. Its votes are all of the attesting set's stake, but the attesting set
    starts at the upgrade, and the upgrade clears the flags, so the epoch stays
    unjustified at the end of the upgrade epoch, and nothing is finalized.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"PQ_FORK_EPOCH": fork_epoch}
    )
    registered = range(len(state.validators) // 2)
    register_xmss_pubkeys(spec, state, registered)
    yield "pre", state

    last_epoch = fork_epoch - 1

    def participation_fn(slot, index, committee):
        if spec.compute_epoch_at_slot(slot) < last_epoch:
            return committee
        return [member for member in committee if member in registered]

    blocks = []
    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    while state.slot < fork_slot - 1:
        blocks.append(
            pre_tag(
                state_transition_with_full_block(
                    spec,
                    state,
                    fill_cur_epoch=True,
                    fill_prev_epoch=False,
                    participation_fn=participation_fn,
                )
            )
        )
    spec.process_slots(state, fork_slot)
    assert state.current_justified_checkpoint.epoch == last_epoch - 1
    assert any(flags != 0 for flags in state.previous_epoch_participation)

    state = post_spec.upgrade_to_pq(state)
    attesting = post_spec.get_active_validator_indices(state, fork_epoch)
    assert set(attesting) == set(registered)
    blocks.append(post_tag(_state_transition_and_sign_block_at_slot(post_spec, state)))
    next_epoch_slot = post_spec.compute_start_slot_at_epoch(fork_epoch + 1)
    while state.slot < next_epoch_slot:
        block = build_empty_block_for_next_slot(post_spec, state)
        blocks.append(post_tag(state_transition_and_sign_block(post_spec, state, block)))

    assert state.current_justified_checkpoint.epoch == last_epoch - 1
    assert state.finalized_checkpoint.epoch == spec.GENESIS_EPOCH

    yield "blocks", blocks
    yield "post", state


def _two_thirds(count):
    """
    The fewest of ``count`` equal votes that reach 2/3 of them.
    """
    return (2 * count + 2) // 3


def _includable_duties(spec, state, epoch, members):
    """
    Map each validator in ``members`` to its attestation slot in ``epoch``,
    for the slots whose votes a block includes before the end of ``epoch``.
    """
    start = spec.compute_start_slot_at_epoch(epoch)
    duties = {}
    for slot in range(start, start + spec.SLOTS_PER_EPOCH - spec.MIN_ATTESTATION_INCLUSION_DELAY):
        for committee_index in range(spec.get_committee_count_per_slot(state, epoch)):
            for index in spec.get_beacon_committee(state, slot, committee_index):
                if index in members:
                    duties[int(index)] = slot
    return duties


def _voters(spec, state, epoch, members, count):
    """
    The ``count`` lowest indices in ``members`` whose vote in ``epoch`` is
    included before the end of ``epoch``.
    """
    duties = _includable_duties(spec, state, epoch, members)
    assert len(duties) >= count
    return set(sorted(duties)[:count])


def _stake(state, indices):
    return sum(int(state.validators[index].effective_balance) for index in indices)


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=4)])
@never_bls
def test_transition_upgrade_epoch_justified_by_own_votes_against_attesting_set(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    As ``test_transition_epoch_before_upgrade_stays_unjustified``, but the
    upgrade epoch F has votes of its own: at least 2/3 of the stake of
    F's attesting set, short of 2/3 of Heze's stake. The spec weighs them
    against the attesting set and justifies F at the end of F. A client that
    carried its participation and active-balance totals across the upgrade
    weighs them against Heze's stake and does not, so its checkpoints split
    from the spec's at the end of F.

    Both vote sets are fixed by rule, not by what a helper includes: in each
    epoch, the fewest registered validators that reach 2/3 of the attesting
    set's stake, lowest indices first, among those whose vote is included
    before the epoch ends.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"PQ_FORK_EPOCH": fork_epoch}
    )
    count = len(state.validators)
    for index in range(count):
        state.validators[index].withdrawal_credentials = (
            spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
        )
    registered = {index for index in range(count) if index % 2 == 0}
    register_xmss_pubkeys(spec, state, sorted(registered))
    yield "pre", state

    # Every validator attests until the epoch before the upgrade
    blocks = []
    _, new_blocks, state = next_slots_with_attestations(
        spec,
        state,
        (int(fork_epoch) - 1) * spec.SLOTS_PER_EPOCH - 1,
        fill_cur_epoch=True,
        fill_prev_epoch=True,
    )
    blocks += [pre_tag(block) for block in new_blocks]

    # In the epoch before, only a fixed set of registered validators does
    previous_voters = _voters(spec, state, fork_epoch - 1, registered, _two_thirds(len(registered)))
    _, new_blocks, state = next_slots_with_attestations(
        spec,
        state,
        spec.SLOTS_PER_EPOCH,
        fill_cur_epoch=True,
        fill_prev_epoch=True,
        participation_fn=lambda slot, index, committee: committee & previous_voters,
    )
    blocks += [pre_tag(block) for block in new_blocks]
    spec.process_slots(state, spec.compute_start_slot_at_epoch(fork_epoch))
    target_flag = spec.TIMELY_TARGET_FLAG_INDEX
    flagged = {
        index
        for index in range(count)
        if spec.has_flag(state.previous_epoch_participation[index], target_flag)
    }
    assert flagged == previous_voters
    previous_stake = _stake(state, previous_voters)
    heze_stake = spec.get_total_active_balance(state)
    # Not justified by Heze, so not ever
    assert 3 * previous_stake < 2 * heze_stake
    assert state.current_justified_checkpoint.epoch == fork_epoch - 2
    justified = state.current_justified_checkpoint
    finalized = state.finalized_checkpoint

    state = post_spec.upgrade_to_pq(state)
    attesting = set(post_spec.get_active_validator_indices(state, fork_epoch))
    assert attesting == registered
    attesting_stake = _stake(state, attesting)
    assert post_spec.get_total_active_balance(state) == attesting_stake
    # Against the attesting set, the epoch before's flags would justify it
    assert 3 * previous_stake >= 2 * attesting_stake

    # Through F, a fixed set of the attesting set votes for F, in the slots
    # whose votes are included before the end of F
    voters = _voters(post_spec, state, fork_epoch, attesting, _two_thirds(len(attesting)))
    voted_stake = _stake(state, voters)
    # Enough of the attesting set's stake, not enough of Heze's
    assert 3 * voted_stake >= 2 * attesting_stake
    assert 3 * voted_stake < 2 * heze_stake
    end_slot = post_spec.compute_start_slot_at_epoch(fork_epoch + 1)
    while state.slot < end_slot:
        block = build_empty_block_for_next_slot(post_spec, state)
        slot = state.slot
        if post_spec.compute_epoch_at_slot(slot) == fork_epoch and block.slot < end_slot:
            data = build_attestation_data(post_spec, state, slot, 0)
            singles = []
            for committee_index in range(post_spec.get_committee_count_per_slot(state, fork_epoch)):
                singles += get_single_attestations(
                    post_spec, state, data, post_spec.CommitteeIndex(committee_index), voters
                )
            for attestation in post_spec.compute_block_attestations(state, singles):
                block.body.attestations.append(attestation)
        blocks.append(post_tag(state_transition_and_sign_block(post_spec, state, block)))

    assert post_spec.get_current_epoch(state) == fork_epoch + 1
    # F is justified by its own votes, and nothing is finalized
    assert state.current_justified_checkpoint.epoch == fork_epoch
    assert state.current_justified_checkpoint.root == post_spec.get_block_root(state, fork_epoch)
    assert state.previous_justified_checkpoint == justified
    assert state.finalized_checkpoint == finalized
    assert [bool(bit) for bit in state.justification_bits] == [True, False, True, True]

    yield "blocks", blocks
    yield "post", state
