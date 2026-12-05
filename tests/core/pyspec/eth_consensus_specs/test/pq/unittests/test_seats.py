from fractions import Fraction

from eth_consensus_specs.test.context import (
    single_phase,
    spec_configured_state_test,
    spec_state_test,
    spec_test,
    with_config_overrides,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store
from eth_consensus_specs.test.helpers.pq.seats import count_seats


def check_rotation_counts(spec):
    period = int(spec.config.SEAT_ROTATION_PERIOD)
    interval = int(spec.config.SEAT_ROTATION_INTERVAL)
    low = spec.config.SEAT_COUNT * interval // period
    for start in (0, interval * 7, interval * 12345):
        counts = [spec.compute_seat_rotation_count(start + i) for i in range(period)]
        # Every window of a period, starting at a step boundary, re-draws every seat once
        assert sum(counts) == spec.config.SEAT_COUNT
        # Steps happen only at the end of every ``interval``-th epoch, and are even
        for i, count in enumerate(counts):
            if (start + i + 1) % interval == 0:
                assert count in (low, low + 1)
            else:
                assert count == 0


@with_phases([PQ])
@spec_test
@single_phase
def test_rotation_counts_cover_every_seat_once_per_period(spec):
    check_rotation_counts(spec)


@with_phases([PQ])
@spec_test
@with_config_overrides(
    {"SEAT_COUNT": 10000, "SEAT_ROTATION_PERIOD": 4500, "SEAT_ROTATION_INTERVAL": 100}
)
@single_phase
def test_rotation_counts_mainnet_values(spec):
    check_rotation_counts(spec)
    # 222.2 seats every 100 epochs: 222 in most steps, 223 in some
    counts = [spec.compute_seat_rotation_count(epoch) for epoch in range(4500)]
    assert counts.count(223) == 10000 - 222 * 45
    assert counts.count(222) == 45 - counts.count(223)


@with_phases([PQ])
@spec_test
@single_phase
def test_seat_holder_switches_at_start_epoch(spec):
    seat = spec.Seat(holder=7, previous_holder=3, start_epoch=10)
    assert spec.get_seat_holder(seat, 9) == 3
    assert spec.get_seat_holder(seat, 10) == 7
    assert spec.get_seat_holder(seat, 11) == 7


@with_phases([PQ])
@spec_state_test
def test_seat_counts_count_repeats_and_skip_inactive(spec, state):
    epoch = spec.get_current_epoch(state)
    holders = [int(seat.holder) for seat in state.seats]
    repeated = next(index for index in holders if holders.count(index) > 1)
    assert spec.get_seat_counts(state, epoch)[repeated] == holders.count(repeated)
    assert spec.get_seat_counts(state, epoch) == count_seats(spec, state, epoch)
    # A holder that has exited no longer counts, and its seats leave the total
    state.validators[repeated].exit_epoch = epoch
    assert repeated not in spec.get_seat_counts(state, epoch)
    assert spec.get_total_seats(state, epoch) == spec.config.SEAT_COUNT - holders.count(repeated)
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_initial_seats(spec, state):
    assert len(state.seats) == spec.config.SEAT_COUNT
    assert state.seat_cursor == 0
    epoch = spec.get_current_epoch(state)
    for seat in state.seats:
        assert seat.holder == seat.previous_holder
        assert seat.start_epoch == spec.GENESIS_EPOCH
        assert spec.is_active_validator(state.validators[seat.holder], epoch)
    yield "post", state


def largest_safe_period(spec):
    """
    The largest ``s`` with ``(s + SEAT_ROTATION_INTERVAL) / SEAT_ROTATION_PERIOD
    <= SAFETY_DECAY / 100``, found by search in exact arithmetic.
    """
    period = int(spec.config.SEAT_ROTATION_PERIOD)
    interval = int(spec.config.SEAT_ROTATION_INTERVAL)
    s = 0
    while Fraction(s + 1 + interval, period) <= Fraction(int(spec.SAFETY_DECAY), 100):
        s += 1
    return s


@with_phases([PQ])
@spec_state_test
def test_weak_subjectivity_period_minimal(spec, state):
    # A 16-epoch rotation re-draws more than SAFETY_DECAY of the seats in two epochs
    period = spec.compute_weak_subjectivity_period(state)
    assert period == largest_safe_period(spec) == 0
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"SEAT_ROTATION_PERIOD": 4500, "SEAT_ROTATION_INTERVAL": 100})
def test_weak_subjectivity_period_mainnet_rotation(spec, state):
    period = spec.compute_weak_subjectivity_period(state)
    assert period == largest_safe_period(spec) == 350
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"SEAT_ROTATION_PERIOD": 2250, "SEAT_ROTATION_INTERVAL": 1})
def test_weak_subjectivity_period_ten_percent_per_day(spec, state):
    period = spec.compute_weak_subjectivity_period(state)
    assert period == largest_safe_period(spec) == 224
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_fork_choice_weight_per_seat(spec, state):
    store = get_genesis_forkchoice_store(spec, state)
    epoch = spec.get_current_epoch(state)
    counts = count_seats(spec, state, epoch)
    voter = next(index for index in sorted(counts) if counts[index] > 1)
    unseated = next(i for i in range(len(state.validators)) if i not in counts)
    root = store.justified_checkpoint.root
    for index in (voter, unseated):
        store.latest_messages[index] = spec.LatestMessage(
            slot=state.slot, root=root, payload_present=False
        )
    node = spec.ForkChoiceNode(root=root, payload_status=spec.PAYLOAD_STATUS_PENDING)
    justified_state = store.checkpoint_states[store.justified_checkpoint]
    score = spec.get_attestation_score(store, node, justified_state)
    assert score == counts[voter] * spec.EFFECTIVE_BALANCE_INCREMENT
    total = sum(counts.values()) * int(spec.EFFECTIVE_BALANCE_INCREMENT)
    assert spec.get_total_weight(justified_state) == total
    fraction = spec.calculate_committee_fraction(justified_state, 100)
    assert fraction == total // int(spec.SLOTS_PER_EPOCH)
    yield "post", state
