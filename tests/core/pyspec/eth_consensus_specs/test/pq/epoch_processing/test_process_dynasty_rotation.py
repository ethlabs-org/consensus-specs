from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.epoch_processing import (
    run_epoch_processing_to,
    run_epoch_processing_with,
)
from eth_consensus_specs.test.helpers.seats import (
    advance_past_dynasty_start,
    get_dynasty_seats,
    get_seats_per_step,
    make_dynasty_ready,
)
from eth_consensus_specs.test.helpers.state import next_epoch

SLOW_MAINNET = "seat draws are slow with the mainnet seat count"


def get_replaced_positions(spec, state, dynasty):
    seat_count = len(state.dynasty_seats[0])
    step = get_seats_per_step(spec, state)
    first = dynasty * step % seat_count
    return {(first + offset) % seat_count for offset in range(step)}


def assert_one_step(spec, state, old_dynasty, old_seats):
    new_seats = get_dynasty_seats(spec, state, old_dynasty + 1)
    replaced = get_replaced_positions(spec, state, old_dynasty)
    for position in range(len(old_seats)):
        if position not in replaced:
            assert new_seats[position] == old_seats[position]
    # The list of the dynasty before is kept for votes that are still includable
    assert get_dynasty_seats(spec, state, old_dynasty) == old_seats
    return [new_seats[position] for position in sorted(replaced)]


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_rotation_replaces_next_seats(spec, state):
    """
    At genesis the genesis checkpoint is finalized and the first dynasty is in
    effect, so the first epoch transition enters the next dynasty. It replaces
    exactly ``SEAT_COUNT // SEAT_ROTATION_QUOTIENT`` seats, the first ones in
    round-robin order, and starts at ``compute_activation_exit_epoch``.
    """
    assert spec.is_dynasty_ready_to_advance(state)
    old_dynasty = state.dynasty
    old_seats = get_dynasty_seats(spec, state, old_dynasty)

    yield from run_epoch_processing_with(spec, state, "process_dynasty_rotation")

    assert state.dynasty == old_dynasty + 1
    current_epoch = spec.get_current_epoch(state)
    assert state.dynasty_start_epoch == current_epoch + 1 + spec.MAX_SEED_LOOKAHEAD
    entrants = assert_one_step(spec, state, old_dynasty, old_seats)
    assert len(entrants) == get_seats_per_step(spec, state)
    active = set(spec.get_active_validator_indices(state, state.dynasty_start_epoch))
    assert all(entrant in active for entrant in entrants)


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_no_rotation_without_finality_in_dynasty(spec, state):
    """
    Once a dynasty is entered, the next one waits for a finalized checkpoint at
    or after its start, however many epochs pass.
    """
    next_epoch(spec, state)
    assert state.dynasty == 1
    start_epoch = state.dynasty_start_epoch
    for _ in range(int(start_epoch) + 2):
        next_epoch(spec, state)
    assert spec.get_current_epoch(state) > start_epoch
    assert state.finalized_checkpoint.epoch < start_epoch
    assert not spec.is_dynasty_ready_to_advance(state)

    yield from run_epoch_processing_with(spec, state, "process_dynasty_rotation")

    assert state.dynasty == 1
    assert state.dynasty_start_epoch == start_epoch


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_rotation_gate_boundary(spec, state):
    """
    A finalized checkpoint one epoch before the dynasty's start does not open
    the gate; one at its start does.
    """
    next_epoch(spec, state)
    advance_past_dynasty_start(spec, state)
    start_epoch = state.dynasty_start_epoch

    state.finalized_checkpoint = spec.Checkpoint(epoch=start_epoch - 1)
    assert not spec.is_dynasty_ready_to_advance(state)
    state.finalized_checkpoint = spec.Checkpoint(epoch=start_epoch)
    assert spec.is_dynasty_ready_to_advance(state)

    old_seats = get_dynasty_seats(spec, state, state.dynasty)
    yield from run_epoch_processing_with(spec, state, "process_dynasty_rotation")

    assert state.dynasty == 2
    assert_one_step(spec, state, 1, old_seats)


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_at_most_one_dynasty_waits(spec, state):
    """
    Entering a dynasty moves its start past the finalized checkpoint, so a
    second call in the same transition does nothing.
    """
    yield from run_epoch_processing_with(spec, state, "process_dynasty_rotation")
    assert state.dynasty == 1
    assert state.dynasty_start_epoch > state.finalized_checkpoint.epoch

    spec.process_dynasty_rotation(state)

    assert state.dynasty == 1


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_committees_fixed_before_start_unchanged(spec, state):
    """
    Entering a dynasty changes no epoch before its start, so committees that
    are already fixed by their shuffling stay the same, and the new seats count
    from the start epoch.
    """
    next_epoch(spec, state)
    advance_past_dynasty_start(spec, state)
    make_dynasty_ready(spec, state)
    run_epoch_processing_to(spec, state, "process_dynasty_rotation")

    current_epoch = spec.get_current_epoch(state)
    start_epoch = spec.compute_activation_exit_epoch(current_epoch)
    epochs = range(current_epoch - 1, start_epoch + 1)
    signers_before = {epoch: spec.get_signer_indices(state, epoch) for epoch in epochs}
    committees_before = {
        slot: spec.get_beacon_committee(state, slot, spec.CommitteeIndex(0))
        for slot in range(
            spec.compute_start_slot_at_epoch(current_epoch),
            spec.compute_start_slot_at_epoch(current_epoch + 2),
        )
    }
    old_dynasty = state.dynasty
    old_seats = get_dynasty_seats(spec, state, old_dynasty)

    yield "pre", state
    spec.process_dynasty_rotation(state)
    yield "post", state

    assert state.dynasty == old_dynasty + 1
    assert state.dynasty_start_epoch == start_epoch
    for epoch in epochs:
        if epoch < start_epoch:
            assert spec.get_signer_indices(state, epoch) == signers_before[epoch]
    for slot, committee in committees_before.items():
        assert spec.get_beacon_committee(state, slot, spec.CommitteeIndex(0)) == committee

    new_seats = get_dynasty_seats(spec, state, state.dynasty)
    expected = sorted(
        {
            index
            for index in new_seats
            if spec.is_active_validator(state.validators[index], start_epoch)
        }
    )
    assert spec.get_signer_indices(state, start_epoch) == expected
    assert old_seats != new_seats


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_entrants_are_active_and_unslashed_at_start(spec, state):
    """
    Entrants are drawn only from validators that are unslashed, still active at
    the dynasty's start, and not exiting.
    """
    current_epoch = spec.get_current_epoch(state)
    start_epoch = spec.compute_activation_exit_epoch(current_epoch)
    for index in range(8, len(state.validators)):
        state.validators[index].slashed = True
    for index in range(4, 8):
        state.validators[index].exit_epoch = start_epoch
        state.validators[index].withdrawable_epoch = (
            start_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
        )
    old_seats = get_dynasty_seats(spec, state, state.dynasty)

    yield from run_epoch_processing_with(spec, state, "process_dynasty_rotation")

    entrants = assert_one_step(spec, state, 0, old_seats)
    assert set(entrants) <= {0, 1, 2, 3}


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_configured_state_test({"SEAT_COUNT": 60})
def test_rotation_cursor_wraps(spec, state):
    """
    With 60 seats and 7 seats per step, the ninth dynasty replaces seats 56 to
    59 and then 0 to 2.
    """
    assert len(state.dynasty_seats[0]) == 60
    assert get_seats_per_step(spec, state) == 7
    state.dynasty = 8
    old_seats = get_dynasty_seats(spec, state, 8)
    # Fill the ring so that dynasty 8's list is the one in effect
    for dynasty in range(spec.DYNASTY_SEATS_LENGTH):
        state.dynasty_seats[dynasty] = spec.Seats(data=old_seats)

    yield from run_epoch_processing_with(spec, state, "process_dynasty_rotation")

    assert state.dynasty == 9
    assert get_replaced_positions(spec, state, 8) == {56, 57, 58, 59, 0, 1, 2}
    assert_one_step(spec, state, 8, old_seats)


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_branches_differ_by_one_step(spec, state):
    """
    Two branches see the same finalized checkpoint but different RANDAO, as
    when one proposes a block that the other skips, and a third enters the
    dynasty an epoch later. They draw different entrants but replace the same
    seats, so any two of their seat lists differ in at most one step. None of
    them enters a further dynasty without finalizing a checkpoint of its own.
    """
    next_epoch(spec, state)
    advance_past_dynasty_start(spec, state)
    make_dynasty_ready(spec, state)
    run_epoch_processing_to(spec, state, "process_dynasty_rotation")
    dynasty = state.dynasty
    seats = get_dynasty_seats(spec, state, dynasty)
    replaced = get_replaced_positions(spec, state, dynasty)

    branch_a = state.copy()
    branch_b = state.copy()
    epoch = spec.get_current_epoch(state)
    mix_index = epoch % spec.EPOCHS_PER_HISTORICAL_VECTOR
    branch_b.randao_mixes[mix_index] = spec.Bytes32(b"\x01" * 32)
    yield "pre", branch_a
    spec.process_dynasty_rotation(branch_a)
    spec.process_dynasty_rotation(branch_b)
    yield "post", branch_a
    # Branch C finalizes the same checkpoint but processes it an epoch later
    branch_c = state.copy()
    spec.process_slots(branch_c, branch_c.slot + 1)
    assert branch_c.dynasty == dynasty + 1
    assert branch_c.dynasty_start_epoch == branch_a.dynasty_start_epoch

    lists = [
        get_dynasty_seats(spec, branch, dynasty + 1) for branch in (branch_a, branch_b, branch_c)
    ]
    for new_seats in lists:
        for position in range(len(seats)):
            if position not in replaced:
                assert new_seats[position] == seats[position]
    assert lists[0] != lists[1]
    for first, second in ((0, 1), (0, 2), (1, 2)):
        differing = {
            position
            for position in range(len(seats))
            if lists[first][position] != lists[second][position]
        }
        assert differing <= replaced

    for branch in (branch_a, branch_b, branch_c):
        for _ in range(int(spec.MAX_SEED_LOOKAHEAD) + 4):
            next_epoch(spec, branch)
        assert branch.dynasty == dynasty + 1
