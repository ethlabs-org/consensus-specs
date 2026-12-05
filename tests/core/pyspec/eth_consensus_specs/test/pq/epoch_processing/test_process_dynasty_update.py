from eth_consensus_specs.test.context import (
    spec_state_test,
    with_config_overrides,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import (
    run_epoch_processing_to,
    run_epoch_processing_with,
)
from eth_consensus_specs.test.helpers.state import next_epoch


def finalize(spec, state, epoch):
    """
    Set the finalized checkpoint to ``epoch`` without changing the
    justification bits, so that justification leaves it alone.
    """
    state.finalized_checkpoint = spec.Checkpoint(
        epoch=epoch, root=spec.get_block_root(state, epoch) if epoch > 0 else spec.Root()
    )


def rotated_positions(spec, dynasty):
    return {
        (dynasty * spec.config.DYNASTY_ROTATION_SEAT_COUNT + offset)
        % spec.config.DYNASTY_SEAT_COUNT
        for offset in range(spec.config.DYNASTY_ROTATION_SEAT_COUNT)
    }


def to_dynasty_one(spec, state):
    """
    Finalize epoch 1 by hand, so that the transition at the end of epoch 2
    enters dynasty 1, which starts two epochs later.
    """
    next_epoch(spec, state)
    next_epoch(spec, state)
    assert state.dynasty == 0
    finalize(spec, state, 1)
    next_epoch(spec, state)
    assert state.dynasty == 1
    assert state.dynasty_start_epoch == 2 + spec.MIN_SEED_LOOKAHEAD + 1


@with_phases([PQ])
@spec_state_test
def test_genesis_checkpoint_does_not_enter_dynasty(spec, state):
    next_epoch(spec, state)
    assert state.finalized_checkpoint.epoch == spec.GENESIS_EPOCH

    yield from run_epoch_processing_with(spec, state, "process_dynasty_update")

    assert state.dynasty == 0
    assert state.dynasty_start_epoch == spec.GENESIS_EPOCH


@with_phases([PQ])
@spec_state_test
def test_no_advance_without_finality_in_current_dynasty(spec, state):
    to_dynasty_one(spec, state)
    next_epoch(spec, state)
    next_epoch(spec, state)
    # The current dynasty has started, but nothing in it is finalized
    assert spec.get_current_epoch(state) >= state.dynasty_start_epoch
    finalize(spec, state, state.dynasty_start_epoch - 1)
    pre_seats = [list(seats) for seats in state.dynasty_seats]

    yield from run_epoch_processing_with(spec, state, "process_dynasty_update")

    assert state.dynasty == 1
    assert state.dynasty_start_epoch == 2 + spec.MIN_SEED_LOOKAHEAD + 1
    assert [list(seats) for seats in state.dynasty_seats] == pre_seats


@with_phases([PQ])
@spec_state_test
def test_advance_rotates_scheduled_seats(spec, state):
    to_dynasty_one(spec, state)
    for _ in range(3):
        next_epoch(spec, state)
    finalize(spec, state, state.dynasty_start_epoch)
    previous_seats = list(state.dynasty_seats[1])
    # The entry overwritten is that of dynasty ``-1``, the genesis seats
    overwritten = list(state.dynasty_seats[2])
    current_epoch = spec.get_current_epoch(state)

    yield from run_epoch_processing_with(spec, state, "process_dynasty_update")

    assert state.dynasty == 2
    assert state.dynasty_start_epoch == current_epoch + 2
    new_seats = list(state.dynasty_seats[2])
    assert new_seats != overwritten
    assert len(new_seats) == spec.config.DYNASTY_SEAT_COUNT
    # The previous dynasty's seats are kept for the dual quorum
    assert list(state.dynasty_seats[1]) == previous_seats
    rotated = rotated_positions(spec, 2)
    assert len(rotated) == spec.config.DYNASTY_ROTATION_SEAT_COUNT
    for position in range(spec.config.DYNASTY_SEAT_COUNT):
        holder = state.validators[new_seats[position]]
        assert spec.is_active_validator(holder, state.dynasty_start_epoch)
        assert not holder.slashed
        if position not in rotated:
            assert new_seats[position] == previous_seats[position]


@with_phases([PQ])
@spec_state_test
def test_advance_replaces_slashed_and_exited_holders(spec, state):
    to_dynasty_one(spec, state)
    for _ in range(3):
        next_epoch(spec, state)
    finalize(spec, state, state.dynasty_start_epoch)
    previous_seats = list(state.dynasty_seats[1])
    rotated = rotated_positions(spec, 2)
    kept_positions = [p for p in range(spec.config.DYNASTY_SEAT_COUNT) if p not in rotated]
    current_epoch = spec.get_current_epoch(state)
    start_epoch = current_epoch + 2

    slashed_holder = previous_seats[kept_positions[0]]
    state.validators[slashed_holder].slashed = True
    # Exits before the new dynasty starts
    exited_holder = next(
        previous_seats[p] for p in kept_positions if previous_seats[p] != slashed_holder
    )
    state.validators[exited_holder].exit_epoch = start_epoch
    # Exits after the new dynasty starts, so it keeps its seats until then
    exiting_holder = next(
        previous_seats[p]
        for p in kept_positions
        if previous_seats[p] not in (slashed_holder, exited_holder)
    )
    state.validators[exiting_holder].exit_epoch = start_epoch + 1
    state.validators[exiting_holder].withdrawable_epoch = start_epoch + 10

    yield from run_epoch_processing_with(spec, state, "process_dynasty_update")

    new_seats = list(state.dynasty_seats[2])
    for position in kept_positions:
        if previous_seats[position] in (slashed_holder, exited_holder):
            assert new_seats[position] != previous_seats[position]
        else:
            assert new_seats[position] == previous_seats[position]
    assert slashed_holder not in new_seats
    assert exited_holder not in new_seats
    assert exiting_holder in new_seats


@with_phases([PQ])
@spec_state_test
def test_advance_keeps_finality_voters_of_known_epochs(spec, state):
    """
    The finality voters of every epoch whose committees are already fixed do
    not change when a dynasty is entered.
    """
    to_dynasty_one(spec, state)
    for _ in range(3):
        next_epoch(spec, state)
    finalize(spec, state, state.dynasty_start_epoch)
    run_epoch_processing_to(spec, state, "process_dynasty_update")
    current_epoch = spec.get_current_epoch(state)
    voters_before = {
        epoch: spec.get_finality_voter_indices(state, epoch)
        for epoch in (current_epoch - 1, current_epoch, current_epoch + 1)
    }

    yield "pre", state
    spec.process_dynasty_update(state)
    yield "post", state

    assert state.dynasty == 2
    for epoch, voters in voters_before.items():
        assert spec.get_finality_voter_indices(state, epoch) == voters
    # The new dynasty votes from its start, with the previous one under the
    # dual quorum
    new_holders = set(state.dynasty_seats[2]) | set(state.dynasty_seats[1])
    assert spec.get_finality_voter_indices(state, current_epoch + 2) == new_holders


@with_phases([PQ])
@spec_state_test
def test_at_most_one_pending_dynasty(spec, state):
    to_dynasty_one(spec, state)
    # The finalized epoch is at the start of dynasty 1, but dynasty 2 has not
    # started yet, so nothing is entered in its first epoch
    for _ in range(3):
        next_epoch(spec, state)
    finalize(spec, state, state.dynasty_start_epoch)
    next_epoch(spec, state)
    assert state.dynasty == 2
    start_epoch = state.dynasty_start_epoch
    assert spec.get_current_epoch(state) < start_epoch
    finalize(spec, state, spec.get_current_epoch(state) - 1)

    yield from run_epoch_processing_with(spec, state, "process_dynasty_update")

    assert state.dynasty == 2
    assert state.dynasty_start_epoch == start_epoch


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"DYNASTY_QUORUM_COUNT": 1})
def test_single_quorum_finality_voters(spec, state):
    to_dynasty_one(spec, state)
    for _ in range(3):
        next_epoch(spec, state)
    finalize(spec, state, state.dynasty_start_epoch)

    yield from run_epoch_processing_with(spec, state, "process_dynasty_update")

    epoch = state.dynasty_start_epoch
    assert spec.get_finality_voter_indices(state, epoch) == set(state.dynasty_seats[2])
    assert spec.get_finality_voter_indices(state, epoch - 1) == set(state.dynasty_seats[1])


@with_phases([PQ])
@spec_state_test
def test_draws_exiting_validators_when_no_other_is_left(spec, state):
    current_epoch = spec.get_current_epoch(state)
    start_epoch = current_epoch + spec.MIN_SEED_LOOKAHEAD + 1
    for validator in state.validators:
        validator.exit_epoch = start_epoch + 10
        validator.withdrawable_epoch = start_epoch + 20
    state.dynasty_seats[0] = spec.DynastySeats()
    yield "pre", state

    seats = spec.compute_dynasty_seats(state, 0, start_epoch)

    yield "post", state
    assert len(seats) == spec.config.DYNASTY_SEAT_COUNT


@with_phases([PQ])
@spec_state_test
def test_draws_validator_activating_at_start(spec, state):
    """
    A validator active from the dynasty's start, but not yet, can be drawn: here
    it is the only unslashed one, so it takes every seat.
    """
    current_epoch = spec.get_current_epoch(state)
    start_epoch = current_epoch + spec.MIN_SEED_LOOKAHEAD + 1
    entrant = spec.ValidatorIndex(5)
    for index, validator in enumerate(state.validators):
        validator.slashed = index != entrant
    state.validators[entrant].activation_epoch = start_epoch
    state.dynasty_seats[0] = spec.DynastySeats()
    yield "pre", state

    seats = spec.compute_dynasty_seats(state, 0, start_epoch)

    yield "post", state
    assert set(seats) == {entrant}
