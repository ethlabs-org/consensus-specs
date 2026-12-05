from collections import Counter

from eth_consensus_specs.test.context import (
    spec_state_test,
    with_config_overrides,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.state import next_epoch


def set_target_votes(spec, state, indices):
    """
    Give exactly ``indices`` the source and target flags in the current epoch.
    """
    flags = spec.add_flag(
        spec.add_flag(spec.ParticipationFlags(0), spec.TIMELY_SOURCE_FLAG_INDEX),
        spec.TIMELY_TARGET_FLAG_INDEX,
    )
    for index in range(len(state.validators)):
        state.current_epoch_participation[index] = (
            flags if index in indices else spec.ParticipationFlags(0)
        )


def setup_two_dynasties(spec, state, first, second):
    """
    Move to an epoch of dynasty 2 whose seats are ``second`` and whose previous
    dynasty's seats are ``first``.
    """
    for _ in range(4):
        next_epoch(spec, state)
    state.dynasty = 2
    state.dynasty_start_epoch = spec.get_current_epoch(state)
    state.dynasty_seats[1] = spec.DynastySeats(data=first)
    state.dynasty_seats[2] = spec.DynastySeats(data=second)


def holders_up_to(seat_counts, target_seats):
    """
    Return holders, most seats first, until they hold at least
    ``target_seats`` seats, and the seats they hold.
    """
    holders, held = set(), 0
    for holder, count in seat_counts.most_common():
        if held >= target_seats:
            break
        holders.add(holder)
        held += count
    return holders, held


@with_phases([PQ])
@spec_state_test
def test_balance_without_seats_does_not_justify(spec, state):
    seats = [spec.ValidatorIndex(i % 4) for i in range(spec.config.DYNASTY_SEAT_COUNT)]
    setup_two_dynasties(spec, state, seats, seats)
    # Every validator but the four seat holders votes
    set_target_votes(spec, state, set(range(4, len(state.validators))))

    yield from run_epoch_processing_with(spec, state, "process_justification_and_finalization")

    assert not state.justification_bits[0]


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"DYNASTY_SEAT_COUNT": 32})
def test_two_thirds_of_seats_justify(spec, state):
    """
    Seats count, not validators: holders of two thirds of the seats justify,
    one seat less does not.
    """
    count = spec.config.DYNASTY_SEAT_COUNT
    # Validator 0 holds a third of the seats, the rest one seat each
    seats = [spec.ValidatorIndex(0)] * (count // 3) + [
        spec.ValidatorIndex(1 + i) for i in range(count - count // 3)
    ]
    setup_two_dynasties(spec, state, seats, seats)
    needed = (2 * count + 2) // 3
    voters = {0} | {1 + i for i in range(needed - count // 3)}
    assert sum(1 for seat in seats if seat in voters) == needed

    set_target_votes(spec, state, voters - {max(voters)})
    assert not spec.has_quorum(state, spec.get_current_epoch(state))

    set_target_votes(spec, state, voters)
    yield from run_epoch_processing_with(spec, state, "process_justification_and_finalization")

    assert state.justification_bits[0]
    assert state.current_justified_checkpoint.epoch == spec.get_current_epoch(state)


@with_phases([PQ])
@spec_state_test
def test_dual_quorum_needs_previous_dynasty(spec, state):
    count = spec.config.DYNASTY_SEAT_COUNT
    half = len(state.validators) // 2
    first = [spec.ValidatorIndex(i % half) for i in range(count)]
    second = [spec.ValidatorIndex(half + i % half) for i in range(count)]
    setup_two_dynasties(spec, state, first, second)
    set_target_votes(spec, state, set(second))

    yield from run_epoch_processing_with(spec, state, "process_justification_and_finalization")

    assert not state.justification_bits[0]


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"DYNASTY_QUORUM_COUNT": 1})
def test_single_quorum_counts_current_dynasty_only(spec, state):
    count = spec.config.DYNASTY_SEAT_COUNT
    half = len(state.validators) // 2
    first = [spec.ValidatorIndex(i % half) for i in range(count)]
    second = [spec.ValidatorIndex(half + i % half) for i in range(count)]
    setup_two_dynasties(spec, state, first, second)
    set_target_votes(spec, state, set(second))

    yield from run_epoch_processing_with(spec, state, "process_justification_and_finalization")

    assert state.justification_bits[0]


@with_phases([PQ])
@spec_state_test
def test_dual_quorum_with_both_dynasties(spec, state):
    count = spec.config.DYNASTY_SEAT_COUNT
    half = len(state.validators) // 2
    first = [spec.ValidatorIndex(i % half) for i in range(count)]
    second = [spec.ValidatorIndex(half + i % half) for i in range(count)]
    setup_two_dynasties(spec, state, first, second)
    first_voters, _ = holders_up_to(Counter(first), (2 * count + 2) // 3)
    set_target_votes(spec, state, set(second) | first_voters)

    yield from run_epoch_processing_with(spec, state, "process_justification_and_finalization")

    assert state.justification_bits[0]


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"DYNASTY_SEAT_COUNT": 32})
def test_inactive_seats_lose_weight(spec, state):
    """
    Seats whose holder has the maximum inactivity score weigh nothing, so the
    remaining half of the seats justify.
    """
    count = spec.config.DYNASTY_SEAT_COUNT
    seats = [spec.ValidatorIndex(i) for i in range(count)]
    setup_two_dynasties(spec, state, seats, seats)
    voters = set(range(count // 2))
    set_target_votes(spec, state, voters)
    assert not spec.has_quorum(state, spec.get_current_epoch(state))

    for index in range(count // 2, count):
        state.inactivity_scores[index] = spec.config.SEAT_INACTIVITY_SCORE_LIMIT
    yield from run_epoch_processing_with(spec, state, "process_justification_and_finalization")

    assert state.justification_bits[0]


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"DYNASTY_SEAT_COUNT": 32})
def test_exited_holder_leaves_total(spec, state):
    count = spec.config.DYNASTY_SEAT_COUNT
    seats = [spec.ValidatorIndex(i) for i in range(count)]
    setup_two_dynasties(spec, state, seats, seats)
    current_epoch = spec.get_current_epoch(state)
    # Half the holders vote; the other half less one have exited
    voters = set(range(count // 2))
    for index in range(count // 2, count - 1):
        state.validators[index].exit_epoch = current_epoch
    set_target_votes(spec, state, voters)

    yield from run_epoch_processing_with(spec, state, "process_justification_and_finalization")

    assert state.justification_bits[0]


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"DYNASTY_SEAT_COUNT": 32})
def test_slashed_holder_stays_in_total(spec, state):
    count = spec.config.DYNASTY_SEAT_COUNT
    seats = [spec.ValidatorIndex(i) for i in range(count)]
    setup_two_dynasties(spec, state, seats, seats)
    voters = set(range(count))
    # A third of the seat holders plus one are slashed but still vote
    for index in range(count // 3 + 1):
        state.validators[index].slashed = True
    set_target_votes(spec, state, voters)

    yield from run_epoch_processing_with(spec, state, "process_justification_and_finalization")

    assert not state.justification_bits[0]
