from eth_consensus_specs.test.context import spec_state_test, with_phases, with_presets
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.seats import get_dynasty_seats
from eth_consensus_specs.test.helpers.state import next_epoch

SLOW_MAINNET = "seat draws are slow with the mainnet seat count"


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_aggregation_committee_window_follows_seats(spec, state):
    """
    Test that the aggregation committees in the window, kept from earlier epoch
    transitions, are those of the seat committees of their epoch on both sides
    of a dynasty switch: the epoch before the switch draws its aggregators from
    the committees of the dynasty before, which include a validator that left
    its seats, and the switch epoch from those of the new one.
    """
    # A validator without a seat takes the seats the first rotation replaces,
    # so that it leaves at dynasty 1
    seats = get_dynasty_seats(spec, state, 0)
    leaver = next(index for index in range(len(state.validators)) if index not in seats)
    step = max(1, len(seats) // spec.config.SEAT_ROTATION_QUOTIENT)
    seats[:step] = [leaver] * step
    for dynasty in range(spec.DYNASTY_SEATS_LENGTH):
        state.dynasty_seats[dynasty] = spec.Seats(data=seats)
    state.aggregation_committee_window = spec.initialize_aggregation_committee_window(state)

    next_epoch(spec, state)
    assert state.dynasty == 1
    start_epoch = state.dynasty_start_epoch
    old_seats = set(get_dynasty_seats(spec, state, 0))
    new_seats = set(get_dynasty_seats(spec, state, 1))
    assert leaver in old_seats - new_seats
    while spec.get_current_epoch(state) + 1 < start_epoch:
        next_epoch(spec, state)

    # The window now holds the epoch before the switch and the switch epoch
    leaver_epochs = set()
    for epoch, holders in ((start_epoch - 1, old_seats), (start_epoch, new_seats)):
        start_slot = spec.compute_start_slot_at_epoch(epoch)
        for slot in range(start_slot, start_slot + spec.SLOTS_PER_EPOCH):
            slot = spec.Slot(slot)
            for index in range(spec.get_committee_count_per_slot(state, epoch)):
                index = spec.CommitteeIndex(index)
                committee = spec.get_beacon_committee(state, slot, index)
                assert set(committee) <= holders
                aggregators = spec.get_aggregation_committee(state, slot, index)
                assert list(aggregators) == list(
                    spec.compute_aggregation_committee(state, slot, index)
                )
                assert len(aggregators) == min(spec.AGGREGATORS_PER_COMMITTEE, len(committee))
                assert set(aggregators) <= set(committee)
                if leaver in committee:
                    leaver_epochs.add(epoch)
    # The leaver can aggregate only before the switch
    assert leaver_epochs == {start_epoch - 1}
