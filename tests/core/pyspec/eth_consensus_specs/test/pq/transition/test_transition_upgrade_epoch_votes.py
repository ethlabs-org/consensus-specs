from eth_consensus_specs.test.context import (
    ForkMeta,
    get_copy_of_spec,
    never_bls,
    spec_with_config_overrides,
    with_fork_metas,
)
from eth_consensus_specs.test.helpers.attestations import (
    build_attestation_data,
    next_slots_with_attestations,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.pq.attestations import get_single_attestations
from eth_consensus_specs.test.helpers.pq.fork import register_xmss_pubkeys
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block

ADDRESS = b"\x22" * 20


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
    end = start + spec.SLOTS_PER_EPOCH
    # In the upgrade epoch, slots whose proposer did not register are missed
    proposed = [
        slot
        for slot in range(start, end)
        if not hasattr(spec, "get_validator_xmss_pubkey")
        or spec.get_validator_xmss_pubkey(state, state.proposer_lookahead[slot - start])
        != spec.XMSSPubkey()
    ]
    duties = {}
    for slot in range(start, end):
        if not any(slot < later for later in proposed):
            continue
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
    As ``test_transition_epoch_before_upgrade_not_justified_from_carried_flags``,
    but the upgrade epoch F has votes of its own: at least 2/3 of the stake of
    F's attesting set, short of 2/3 of Heze's stake. The spec weighs them
    against the attesting set and, as the end of F counts no vote, justifies F at
    the end of F + 1. A client that carried its participation and
    active-balance totals across the upgrade weighs them against Heze's stake
    and does not, so its checkpoints split from the spec's.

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
    assert set(post_spec.get_attesting_set(state, fork_epoch).core) == attesting
    attesting_stake = _stake(state, attesting)
    assert post_spec.get_total_core_balance(state) == attesting_stake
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
    pending = []
    while state.slot < end_slot:
        slot = state.slot
        # The votes of this slot, included by the next block that is proposed
        if post_spec.compute_epoch_at_slot(slot) == fork_epoch and slot + 1 < end_slot:
            data = build_attestation_data(post_spec, state, slot, 0)
            for committee_index in range(post_spec.get_committee_count_per_slot(state, fork_epoch)):
                pending += get_single_attestations(
                    post_spec, state, data, post_spec.CommitteeIndex(committee_index), voters
                )
        # A slot that Heze gave to a validator that did not register is missed
        future_state = state.copy()
        post_spec.process_slots(future_state, state.slot + 1)
        proposer_index = post_spec.get_beacon_proposer_index(future_state)
        if (
            post_spec.get_validator_xmss_pubkey(future_state, proposer_index)
            == post_spec.XMSSPubkey()
        ):
            post_spec.process_slots(state, state.slot + 1)
            continue
        block = build_empty_block_for_next_slot(post_spec, state)
        for attestation in post_spec.compute_block_attestations(state, pending):
            block.body.attestations.append(attestation)
        pending = []
        blocks.append(post_tag(state_transition_and_sign_block(post_spec, state, block)))

    assert post_spec.get_current_epoch(state) == fork_epoch + 1
    # The end of F counts no vote: F is not justified yet
    assert state.current_justified_checkpoint == justified
    assert state.finalized_checkpoint == finalized

    # Through F + 1, with no votes: F's votes count at its end, as previous
    # epoch votes against the core's stake
    end_slot = post_spec.compute_start_slot_at_epoch(fork_epoch + 2)
    while state.slot < end_slot:
        block = build_empty_block_for_next_slot(post_spec, state)
        blocks.append(post_tag(state_transition_and_sign_block(post_spec, state, block)))
    assert state.current_justified_checkpoint.epoch == fork_epoch
    assert state.current_justified_checkpoint.root == post_spec.get_block_root(state, fork_epoch)
    assert state.finalized_checkpoint == finalized

    yield "blocks", blocks
    yield "post", state
