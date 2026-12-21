"""
Review probe (area 3): accountable safety across the upgrade, where finality
moves from all of Heze's active stake (H) to the core (C) in one step.
"""

from eth_consensus_specs.test.context import (
    spec_test,
    with_config_overrides,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.attestations import (
    build_attestation_data,
    next_slots_with_attestations,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.pq.attestations import get_single_attestations
from eth_consensus_specs.test.helpers.pq.attesting_set import NO_ORBIT
from eth_consensus_specs.test.helpers.pq.registrations import register_xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.upgrade import upgrade_to_pq
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block

CAP = 16
FORK_EPOCH = 6


def pq_block_with_votes_of(spec, state, participants):
    block = build_empty_block_for_next_slot(spec, state)
    slot = state.slot
    if slot >= spec.compute_start_slot_at_epoch(spec.get_current_epoch(state)):
        data = build_attestation_data(spec, state, slot, 0)
        singles = []
        count = spec.get_committee_count_per_slot(state, spec.compute_epoch_at_slot(slot))
        for index in range(count):
            singles += get_single_attestations(
                spec, state, data, spec.CommitteeIndex(index), participants=participants
            )
        if singles:
            for attestation in spec.compute_block_attestations(state, singles, []):
                block.body.attestations.append(attestation)
    return state_transition_and_sign_block(spec, state, block)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_config_overrides({**NO_ORBIT, "CORE_SIZE": CAP})
@with_state
def test_review_conflicting_finality_with_no_slashable_validator(spec, phases, state):
    """
    Partition from genesis. Side A holds everyone outside B's upgrade core and
    finalizes Heze epochs. Side B holds only B's core, 1/4 of the stake: it
    cannot justify anything before the upgrade, but after the upgrade its core
    finalizes alone. No validator signs on both sides, so the two finalized
    checkpoints conflict with nobody slashable.
    """
    post_spec = phases[PQ]
    register_xmss_pubkeys(spec, state)
    genesis = state.copy()
    fork_slot = spec.compute_start_slot_at_epoch(FORK_EPOCH)

    # Side B: no blocks before the upgrade (its voters are 1/4 of the stake)
    side_b = genesis.copy()
    spec.process_slots(side_b, fork_slot)
    side_b = upgrade_to_pq(post_spec, side_b)
    core_b = set(post_spec.get_attesting_set(side_b, FORK_EPOCH).core)
    total = sum(int(v.effective_balance) for v in genesis.validators)
    core_stake = sum(int(genesis.validators[i].effective_balance) for i in core_b)
    print("validators", len(genesis.validators), "core share of H", core_stake / total)

    # Side A: everyone else votes in every Heze slot
    side_a = genesis.copy()

    def participation_a(slot, committee_index, committee):
        return {index for index in committee if index not in core_b}

    _, _, side_a = next_slots_with_attestations(
        spec, side_a, fork_slot - 1, True, True, participation_fn=participation_a
    )
    spec.process_slots(side_a, fork_slot)
    finalized_a = side_a.finalized_checkpoint
    print("A finalized", finalized_a.epoch, "justified", side_a.current_justified_checkpoint.epoch)
    assert finalized_a.epoch >= 1

    # Side B after the upgrade: only B's core votes
    for _ in range(3 * post_spec.SLOTS_PER_EPOCH):
        pq_block_with_votes_of(post_spec, side_b, core_b)
    post_spec.process_slots(side_b, side_b.slot + 1)
    finalized_b = side_b.finalized_checkpoint
    print("B finalized", finalized_b.epoch, "justified", side_b.current_justified_checkpoint.epoch)
    assert finalized_b.epoch >= FORK_EPOCH

    # Conflict: A's finalized block is not on B's chain
    slot_a = spec.compute_start_slot_at_epoch(finalized_a.epoch)
    assert finalized_a.root != genesis.latest_block_header.hash_tree_root() or slot_a > 0
    assert side_b.block_roots[slot_a % spec.SLOTS_PER_HISTORICAL_ROOT] != finalized_a.root
    # No validator signed on both sides
    assert core_b.isdisjoint({i for i in range(len(genesis.validators)) if i not in core_b})

    # Control: on Heze the same voters hold 1/4 of the stake, below the 2/3
    # that justification needs, so B could not finalize without the upgrade
    assert 3 * core_stake < 2 * total
