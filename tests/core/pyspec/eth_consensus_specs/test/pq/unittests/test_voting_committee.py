from eth_consensus_specs.test.context import (
    single_phase,
    spec_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.state import next_epoch


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
@single_phase
def test_voters_are_first_committees_of_each_slot(spec, state):
    """
    The voters of an epoch are the members of the first committee of each of
    its slots, and of no other committee.
    """
    next_epoch(spec, state)
    epoch = spec.get_current_epoch(state)
    committee_count = spec.get_committee_count_per_slot(state, epoch)
    assert committee_count >= 2
    start_slot = spec.compute_start_slot_at_epoch(epoch)
    first = set()
    rest = set()
    for slot in range(start_slot, start_slot + spec.SLOTS_PER_EPOCH):
        first |= set(spec.get_beacon_committee(state, slot, spec.CommitteeIndex(0)))
        for index in range(1, committee_count):
            rest |= set(spec.get_beacon_committee(state, slot, spec.CommitteeIndex(index)))
    assert spec.get_voting_validator_indices(state, epoch) == first
    assert not first & rest
    assert first | rest == set(spec.get_active_validator_indices(state, epoch))


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
@single_phase
def test_proposer_boost_is_share_of_one_committee(spec, state):
    """
    The proposer boost is a share of the expected stake of one committee, the
    one that votes in a slot, not of all the committees of a slot.
    """
    epoch = spec.get_current_epoch(state)
    committee_count = spec.get_committee_count_per_slot(state, epoch)
    assert committee_count >= 2
    total = sum(
        int(state.validators[index].effective_balance)
        for index in spec.get_active_validator_indices(state, epoch)
    )
    committee_weight = total // (int(spec.SLOTS_PER_EPOCH) * int(committee_count))
    assert int(spec.compute_proposer_score(state)) == (
        committee_weight * int(spec.config.PROPOSER_SCORE_BOOST) // 100
    )
