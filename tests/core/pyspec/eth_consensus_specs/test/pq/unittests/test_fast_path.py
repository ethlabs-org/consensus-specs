from eth_consensus_specs.test.context import spec_state_test, with_config_overrides, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.pq.dynasty import seat_half


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"HEAD_VOTE_SUBSET_DIVISOR": 4})
def test_committee_fraction_counts_head_voters(spec, state):
    total = int(spec.get_total_active_balance(state))
    committee_weight = total // (
        int(spec.SLOTS_PER_EPOCH) * int(spec.config.HEAD_VOTE_SUBSET_DIVISOR)
    )
    assert spec.calculate_committee_fraction(state, 40) == committee_weight * 40 // 100


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"HEAD_VOTE_SUBSET_DIVISOR": 4})
def test_head_voters_are_every_divisor_th_member(spec, state):
    epoch = spec.get_current_epoch(state)
    expected = set()
    for slot in range(state.slot, state.slot + spec.SLOTS_PER_EPOCH):
        for index in range(spec.get_committee_count_per_slot(state, epoch)):
            committee = spec.get_beacon_committee(
                state, spec.Slot(slot), spec.CommitteeIndex(index)
            )
            expected |= {
                committee[i] for i in range(0, len(committee), spec.config.HEAD_VOTE_SUBSET_DIVISOR)
            }
    assert spec.get_head_voter_indices(state, epoch) == expected
    assert len(expected) < len(spec.get_active_validator_indices(state, epoch))


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"HEAD_VOTE_SUBSET_DIVISOR": 4})
def test_voting_committee_is_head_voters_and_seat_holders(spec, state):
    seat_half(spec, state)
    epoch = spec.get_current_epoch(state)
    holders = set(spec.get_finality_voter_indices(state, epoch))
    assert len(holders) > 0
    for index in range(spec.get_committee_count_per_slot(state, epoch)):
        committee = spec.get_beacon_committee(state, state.slot, spec.CommitteeIndex(index))
        voting = spec.get_voting_committee(state, state.slot, spec.CommitteeIndex(index))
        assert voting == [
            member
            for position, member in enumerate(committee)
            if position % spec.config.HEAD_VOTE_SUBSET_DIVISOR == 0 or member in holders
        ]


@with_phases([PQ])
@spec_state_test
def test_builder_payment_quorum_of_finality_voters(spec, state):
    seat_half(spec, state)
    slot = state.slot
    epoch = spec.get_current_epoch(state)
    voters = spec.get_finality_voter_indices(state, epoch)
    voter_balance = sum(
        int(state.validators[member].effective_balance)
        for index in range(spec.get_committee_count_per_slot(state, epoch))
        for member in spec.get_beacon_committee(state, slot, spec.CommitteeIndex(index))
        if member in voters
    )
    expected = (
        voter_balance
        * spec.BUILDER_PAYMENT_THRESHOLD_NUMERATOR
        // spec.BUILDER_PAYMENT_THRESHOLD_DENOMINATOR
    )
    assert spec.get_builder_payment_quorum_threshold(state, slot) == expected


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"PQ_FORK_EPOCH": 1})
def test_builder_payment_quorum_before_fork(spec, state):
    """
    A slot before the fork keeps the quorum of a slot's share of all active
    stake, since its weight was counted over whole committees.
    """
    expected = (
        int(spec.get_total_active_balance(state))
        // int(spec.SLOTS_PER_EPOCH)
        * spec.BUILDER_PAYMENT_THRESHOLD_NUMERATOR
        // spec.BUILDER_PAYMENT_THRESHOLD_DENOMINATOR
    )
    assert spec.get_builder_payment_quorum_threshold(state, state.slot) == expected


@with_phases([PQ])
@spec_state_test
def test_seats_proportional_to_balance(spec, state):
    """
    A validator with sixteen times the effective balance of the others holds
    many more seats than any of them.
    """
    big = spec.ValidatorIndex(3)
    state.validators[big].effective_balance = spec.MAX_EFFECTIVE_BALANCE_ELECTRA
    # With no seats before it, every seat of the dynasty is drawn
    state.dynasty_seats[0] = spec.DynastySeats()
    seats = list(spec.compute_dynasty_seats(state, 0, spec.get_current_epoch(state)))
    counts = {index: seats.count(index) for index in set(seats)}
    others = [count for index, count in counts.items() if index != big]
    assert counts[big] > 3 * max(others)
