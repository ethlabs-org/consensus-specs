from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ

SEATS_PER_HOLDER = 8


def seat_holders(spec, state, list_index, holders):
    """
    Give each of ``holders`` an equal share of the seats in stored list
    ``list_index``, so that each holds ``SEATS_PER_HOLDER`` seats.
    """
    seats = []
    for holder in holders:
        seats += [holder] * SEATS_PER_HOLDER
    assert len(seats) == len(state.dynasty_seats[list_index])
    state.dynasty_seats[list_index] = spec.Seats(data=seats)


def exit_balance_to_consume_after(spec, state, index):
    """
    Return the churn the exit of ``index`` consumes, measured from the churn
    bookkeeping, independent of ``get_exit_churn_balance``.
    """
    before = (state.earliest_exit_epoch, state.exit_balance_to_consume)
    spec.initiate_validator_exit(state, index)
    after = (state.earliest_exit_epoch, state.exit_balance_to_consume)
    churn = int(spec.get_exit_churn_limit(state))
    return (int(after[0]) - int(before[0])) * churn + int(before[1]) - int(after[1])


def prepare(spec, state):
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    # Make the exit queue empty and settled at the earliest epoch
    state.earliest_exit_epoch = spec.compute_activation_exit_epoch(spec.get_current_epoch(state))
    state.exit_balance_to_consume = spec.get_exit_churn_limit(state)


@with_phases([PQ])
@spec_state_test
def test_seated_exit_consumes_churn_for_its_seats(spec, state):
    seat_count = len(state.dynasty_seats[0])
    holders = list(range(seat_count // SEATS_PER_HOLDER))
    for list_index in range(len(state.dynasty_seats)):
        seat_holders(spec, state, list_index, holders)
    prepare(spec, state)

    # Every validator holds the same effective balance, and a seat stands for
    # the total over the seat count: one validator's balance per seat when the
    # seat count equals the validator count.
    total = spec.get_total_active_balance(state)
    seat_balance = total // seat_count
    holder_balance = state.validators[holders[0]].effective_balance
    assert seat_balance * SEATS_PER_HOLDER > holder_balance

    consumed = exit_balance_to_consume_after(spec, state, holders[0])
    assert consumed == seat_balance * SEATS_PER_HOLDER

    # A validator without a seat consumes its own effective balance, as before
    unseated = len(state.validators) - 1
    assert unseated not in holders
    consumed = exit_balance_to_consume_after(spec, state, unseated)
    assert consumed == state.validators[unseated].effective_balance


@with_phases([PQ])
@spec_state_test
def test_seats_leave_no_faster_than_churn(spec, state):
    """
    Exits of holders of more than a third of the seats, initiated together, as
    an attack chain could include them. Their seats must leave the totals no
    faster than the churn allows for the stake they stand for.
    """
    seat_count = len(state.dynasty_seats[0])
    holders = list(range(seat_count // SEATS_PER_HOLDER))
    for list_index in range(len(state.dynasty_seats)):
        seat_holders(spec, state, list_index, holders)
    prepare(spec, state)

    current_epoch = spec.get_current_epoch(state)
    first_exit_epoch = spec.compute_activation_exit_epoch(current_epoch)
    churn = int(spec.get_exit_churn_limit(state))
    seat_balance = int(spec.get_total_active_balance(state)) // seat_count
    leaving = holders[: len(holders) // 3 + 1]
    for index in leaving:
        spec.initiate_validator_exit(state, index)

    for epoch in range(int(first_exit_epoch), int(first_exit_epoch) + 64):
        exited_seats = sum(
            SEATS_PER_HOLDER for index in leaving if state.validators[index].exit_epoch <= epoch
        )
        allowed = (epoch - int(first_exit_epoch) + 1) * churn
        assert exited_seats * seat_balance <= allowed
    # Every exit is scheduled
    assert all(state.validators[index].exit_epoch < spec.FAR_FUTURE_EPOCH for index in leaving)


@with_phases([PQ])
@spec_state_test
def test_entrant_of_pending_dynasty_consumes_churn_for_its_seats(spec, state):
    """
    A validator drawn into the dynasty that has been entered but has not
    started yet holds no seat in effect, but its seats count for its exit.
    """
    seat_count = len(state.dynasty_seats[0])
    holders = list(range(seat_count // SEATS_PER_HOLDER))
    entrant = len(state.validators) - 1
    pending_index = state.dynasty % spec.DYNASTY_SEATS_LENGTH
    other_index = (pending_index + spec.DYNASTY_SEATS_LENGTH - 1) % spec.DYNASTY_SEATS_LENGTH
    seat_holders(spec, state, other_index, holders)
    seat_holders(spec, state, pending_index, holders[:-1] + [entrant])
    prepare(spec, state)
    state.dynasty_start_epoch = spec.get_current_epoch(state) + 1
    assert entrant not in spec.get_signer_indices(state, spec.get_current_epoch(state))

    seat_balance = spec.get_total_active_balance(state) // seat_count
    consumed = exit_balance_to_consume_after(spec, state, entrant)
    assert consumed == seat_balance * SEATS_PER_HOLDER
