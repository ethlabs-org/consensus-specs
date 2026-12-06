from eth_consensus_specs.test.context import spec_state_test, with_phases, with_presets
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.seats import get_dynasty_seats, seat_leaver
from eth_consensus_specs.test.helpers.state import next_epoch

SLOW_MAINNET = "seat draws are slow with the mainnet seat count"


def get_window_entries(spec, state, epoch):
    """
    Return the aggregation committee in the state's window of each committee
    of ``epoch``, checked against a recomputation, by slot and index.
    """
    entries = {}
    start_slot = spec.compute_start_slot_at_epoch(epoch)
    for slot in range(start_slot, start_slot + spec.SLOTS_PER_EPOCH):
        slot = spec.Slot(slot)
        for index in range(spec.get_committee_count_per_slot(state, epoch)):
            index = spec.CommitteeIndex(index)
            committee = spec.get_beacon_committee(state, slot, index)
            aggregators = list(spec.get_aggregation_committee(state, slot, index))
            assert aggregators == list(spec.compute_aggregation_committee(state, slot, index))
            assert len(aggregators) == min(spec.AGGREGATORS_PER_COMMITTEE, len(committee))
            assert set(aggregators) <= set(committee)
            entries[(slot, index)] = (list(committee), aggregators)
    return entries


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_aggregation_committee_window_follows_seats(spec, state):
    """
    Test that the aggregation committees in the window, kept from earlier epoch
    transitions, are those of the seat committees of their epoch on both sides
    of a dynasty switch: the epoch before the switch draws its aggregators from
    the committees of the dynasty before, which include a validator that left
    its seats, and the switch epoch from those of the new one. Once the switch
    epoch is current, the window still answers for the epoch before from its
    previous-epoch entries.
    """
    leaver = seat_leaver(spec, state)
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
    before = get_window_entries(spec, state, start_epoch - 1)
    after = get_window_entries(spec, state, start_epoch)
    for committees, holders in ((before, old_seats), (after, new_seats)):
        for committee, _ in committees.values():
            assert set(committee) <= holders
    # The leaver is in a committee, and so can aggregate, only before the switch
    assert any(leaver in committee for committee, _ in before.values())
    assert not any(leaver in committee for committee, _ in after.values())

    # In the switch epoch, the epoch before is read from the window's
    # previous-epoch entries, which differ from the current epoch's
    next_epoch(spec, state)
    assert spec.get_current_epoch(state) == start_epoch
    assert get_window_entries(spec, state, start_epoch - 1) == before
    assert any(
        aggregators != after[(slot + spec.SLOTS_PER_EPOCH, index)][1]
        for (slot, index), (_, aggregators) in before.items()
        if (slot + spec.SLOTS_PER_EPOCH, index) in after
    )
