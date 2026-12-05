from collections import Counter

from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.pq.seats import (
    count_seats,
    find_holder_with_seats,
    run_epoch_processing_capturing,
)
from eth_consensus_specs.test.helpers.state import next_epoch


def cursor_positions(spec, state):
    """
    The positions the cursor passes at the end of the current epoch.
    """
    count = spec.compute_seat_rotation_count(spec.get_current_epoch(state))
    return [(state.seat_cursor + offset) % spec.config.SEAT_COUNT for offset in range(count)]


def run_rotation(spec, state):
    """
    Run epoch processing through ``process_seat_rotation`` and return the
    seats, cursor and cursor positions just before it.
    """
    pre = {}

    def capture(state):
        pre["seats"] = list(state.seats)
        pre["cursor"] = int(state.seat_cursor)
        pre["positions"] = cursor_positions(spec, state)

    yield from run_epoch_processing_capturing(spec, state, "process_seat_rotation", capture)
    return pre


def assert_redrawn(spec, state, pre_seats, positions):
    """
    The seats at ``positions`` were re-drawn to start at
    ``compute_activation_exit_epoch``, and every other seat is unchanged.
    """
    start_epoch = spec.compute_activation_exit_epoch(spec.get_current_epoch(state))
    for position, (pre, post) in enumerate(zip(pre_seats, state.seats, strict=True)):
        if position in positions:
            assert post.start_epoch == start_epoch
            assert post.previous_holder == pre.holder
            validator = state.validators[post.holder]
            assert spec.is_active_validator(validator, start_epoch)
            assert not validator.slashed
        else:
            assert post == pre


@with_phases([PQ])
@spec_state_test
def test_redraws_seats_at_cursor(spec, state):
    next_epoch(spec, state)

    pre = yield from run_rotation(spec, state)

    positions = pre["positions"]
    assert len(positions) == spec.config.SEAT_COUNT // spec.config.SEAT_ROTATION_PERIOD
    assert_redrawn(spec, state, pre["seats"], positions)
    assert state.seat_cursor == (pre["cursor"] + len(positions)) % spec.config.SEAT_COUNT


@with_phases([PQ])
@spec_state_test
def test_holders_fixed_through_lookahead(spec, state):
    """
    A step changes no holder, and no committee, of any epoch up to
    ``current_epoch + MAX_SEED_LOOKAHEAD``.
    """
    next_epoch(spec, state)
    current_epoch = spec.get_current_epoch(state)
    epochs = range(current_epoch - 1, current_epoch + spec.MAX_SEED_LOOKAHEAD + 1)
    next_slots = range(
        spec.compute_start_slot_at_epoch(current_epoch + 1),
        spec.compute_start_slot_at_epoch(current_epoch + 2),
    )

    def committees(state):
        return [
            list(spec.get_beacon_committee(state, slot, index))
            for slot in next_slots
            for index in range(spec.get_committee_count_per_slot(state, current_epoch + 1))
        ]

    pre = {}

    def capture(state):
        pre["counts"] = {epoch: spec.get_seat_counts(state, epoch) for epoch in epochs}
        pre["committees"] = committees(state)

    yield from run_epoch_processing_capturing(spec, state, "process_seat_rotation", capture)

    for epoch in epochs:
        assert spec.get_seat_counts(state, epoch) == pre["counts"][epoch]
    assert committees(state) == pre["committees"]
    # The step changes holders from its start epoch on
    start_epoch = spec.compute_activation_exit_epoch(current_epoch)
    assert all(seat.start_epoch <= start_epoch for seat in state.seats)
    assert any(seat.start_epoch == start_epoch for seat in state.seats)


def run_until_seat_redrawn(spec, state, position):
    """
    Process empty epochs until the cursor re-draws the seat at ``position``.
    Return the epoch at the end of which it did, and the seat's new start.
    """
    while True:
        epoch = spec.get_current_epoch(state)
        pre_seat = state.seats[position].copy()
        next_epoch(spec, state)
        if state.seats[position] != pre_seat:
            return epoch, state.seats[position].start_epoch


def run_exit_waits_for_seats(spec, state, initiate):
    next_epoch(spec, state)
    current_epoch = spec.get_current_epoch(state)
    exclude = {int(state.seats[position].holder) for position in cursor_positions(spec, state)}
    holder = find_holder_with_seats(spec, state, current_epoch, 1, exclude=exclude)
    position = next(p for p, seat in enumerate(state.seats) if seat.holder == holder)
    yield "pre", state
    initiate(holder)
    exit_epoch = state.validators[holder].exit_epoch
    # The churn alone would let it exit at the earliest possible epoch
    assert exit_epoch > spec.compute_activation_exit_epoch(current_epoch)
    assert exit_epoch == spec.get_seat_release_epoch(state, holder)

    redraw_epoch, start_epoch = run_until_seat_redrawn(spec, state, position)
    yield "post", state

    # The cursor re-drew the seat in its turn, and the exit takes effect just as
    # the next holder takes over, with no gap
    assert start_epoch == spec.compute_activation_exit_epoch(redraw_epoch)
    assert start_epoch == exit_epoch
    assert count_seats(spec, state, exit_epoch - 1)[holder] == 1
    assert count_seats(spec, state, exit_epoch)[holder] == 0
    assert sum(count_seats(spec, state, exit_epoch).values()) == spec.config.SEAT_COUNT


@with_phases([PQ])
@spec_state_test
def test_exit_waits_for_seat_redraw(spec, state):
    yield from run_exit_waits_for_seats(
        spec, state, lambda index: spec.initiate_validator_exit(state, index)
    )


@with_phases([PQ])
@spec_state_test
def test_slashed_holder_exit_waits_for_seat_redraw(spec, state):
    yield from run_exit_waits_for_seats(
        spec, state, lambda index: spec.slash_validator(state, index)
    )


@with_phases([PQ])
@spec_state_test
def test_candidates_exclude_pending_exits(spec, state):
    """
    A validator with an exit pending is never drawn, so a draw cannot hand a
    seat to a holder that leaves before its turn at the cursor.
    """
    next_epoch(spec, state)
    current_epoch = spec.get_current_epoch(state)
    exiting = set()
    for index in range(len(state.validators)):
        if index % 2 == 0 and index not in count_seats(spec, state, current_epoch):
            state.validators[index].exit_epoch = current_epoch + 100
            exiting.add(index)
    assert len(exiting) > 0

    pre = yield from run_rotation(spec, state)

    for position in pre["positions"]:
        assert state.seats[position].holder not in exiting


@with_phases([PQ])
@spec_state_test
def test_pending_seat_not_redrawn(spec, state):
    """
    A seat whose last change has not taken effect before the current epoch
    keeps its holders, but the cursor still moves past it.
    """
    next_epoch(spec, state)
    current_epoch = spec.get_current_epoch(state)
    pending = cursor_positions(spec, state)[0]
    seat = state.seats[pending]
    state.seats[pending] = spec.Seat(
        holder=seat.holder, previous_holder=seat.holder, start_epoch=current_epoch
    )

    pre = yield from run_rotation(spec, state)

    assert pre["positions"][0] == pending
    assert_redrawn(spec, state, pre["seats"], pre["positions"][1:])
    assert state.seats[pending] == pre["seats"][pending]
    assert state.seat_cursor == (pre["cursor"] + len(pre["positions"])) % spec.config.SEAT_COUNT


@with_phases([PQ])
@spec_state_test
def test_every_seat_redrawn_once_per_period(spec, state):
    start_epoch = spec.get_current_epoch(state)
    for _ in range(spec.config.SEAT_ROTATION_PERIOD):
        next_epoch(spec, state)
    assert state.seat_cursor == 0
    # Each seat was re-drawn exactly once, in the step of the epoch it was due
    redraw_epochs = sorted(
        int(seat.start_epoch) - spec.MAX_SEED_LOOKAHEAD - 1 for seat in state.seats
    )
    expected = []
    for epoch in range(start_epoch, start_epoch + spec.config.SEAT_ROTATION_PERIOD):
        expected += [epoch] * spec.compute_seat_rotation_count(epoch)
    assert redraw_epochs == expected
    assert len(redraw_epochs) == spec.config.SEAT_COUNT
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"SEAT_COUNT": 1024})
def test_draw_weighted_by_effective_balance(spec, state):
    """
    A validator with four times the effective balance of another gets about
    four times as many seats.
    """
    heavy = range(0, len(state.validators), 2)
    for index in heavy:
        state.validators[index].effective_balance = 4 * state.validators[index].effective_balance
    seats = spec.initialize_seats(state)
    counts = Counter(int(seat.holder) for seat in seats)
    heavy_seats = sum(counts[index] for index in heavy)
    light_seats = spec.config.SEAT_COUNT - heavy_seats
    # Expected ratio 4; 1,024 draws keep it within 3 and 5.5 with overwhelming probability
    assert 3 * light_seats < heavy_seats < 5.5 * light_seats
    yield "post", None


@with_phases([PQ])
@spec_configured_state_test({"SEAT_ROTATION_INTERVAL": 4})
def test_redraws_batched_by_interval(spec, state):
    """
    With an interval of four epochs, steps happen only at the end of every
    fourth epoch and re-draw four epochs' worth of seats at once.
    """
    per_epoch = spec.config.SEAT_COUNT // spec.config.SEAT_ROTATION_PERIOD
    for epoch in range(8):
        pre_seats = list(state.seats)
        pre_cursor = int(state.seat_cursor)
        next_epoch(spec, state)
        changed = sum(pre != post for pre, post in zip(pre_seats, state.seats, strict=True))
        if (epoch + 1) % 4 == 0:
            assert changed == 4 * per_epoch
            assert state.seat_cursor == (pre_cursor + 4 * per_epoch) % spec.config.SEAT_COUNT
        else:
            assert changed == 0
            assert state.seat_cursor == pre_cursor
    yield "post", state
