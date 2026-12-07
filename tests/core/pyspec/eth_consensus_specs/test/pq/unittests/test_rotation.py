from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.pq.unittests.test_inactive_set import (
    ADDRESS,
    after_fork_with_inactive_set,
    expected_consolidation_epochs,
    withdrawal_request,
)

INACTIVE = [1, 2, 3, 4]


def go_to_epoch(spec, state, epoch, finalized=None):
    """
    Move the state to the start of ``epoch`` without processing the epochs in
    between, and finalize ``finalized``, by default the epoch before, the latest
    that epoch processing can have finalized.
    """
    state.slot = spec.compute_start_slot_at_epoch(epoch)
    state.finalized_checkpoint.epoch = epoch - 1 if finalized is None else finalized


def start(spec, state):
    """
    The inactive set of ``INACTIVE`` waits since the fork, the other validators
    are active since the fork, and three epochs after the fork are finalized.
    """
    after_fork_with_inactive_set(spec, state, INACTIVE)
    go_to_epoch(spec, state, state.fork.epoch + 4)


def active_count(spec, state, epoch):
    return len(spec.get_active_validator_indices(state, epoch))


def set_balance(spec, state, index, eth):
    state.validators[index].effective_balance = eth * spec.EFFECTIVE_BALANCE_INCREMENT
    state.balances[index] = eth * spec.EFFECTIVE_BALANCE_INCREMENT


def serving_since(spec, state, epoch, indices):
    """
    Make the validators of ``indices`` active since ``epoch``.
    """
    for index in indices:
        state.validators[index].activation_epoch = epoch


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60})
def test_longest_serving_swap_with_waiting_while_churn_spare(spec, state):
    start(spec, state)
    # 0 and 5-9 have the lowest indices but served less, so 10 and 11 leave
    serving_since(spec, state, state.fork.epoch + 1, [0, 5, 6, 7, 8, 9])
    current_epoch = spec.get_current_epoch(state)
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    # The churn takes one 32-ETH swap and part of a second, then has a backlog
    epochs = expected_consolidation_epochs(spec, state, [32 * increment, 32 * increment])
    assert epochs[1] == epochs[0] + 1

    spec.process_registry_updates(state)

    for leaving, entering, epoch in ((10, 1, epochs[0]), (11, 2, epochs[1])):
        leaver = state.validators[leaving]
        assert leaver.exit_epoch == epoch
        assert leaver.withdrawable_epoch == epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
        assert leaver.activation_eligibility_epoch == state.finalized_checkpoint.epoch
        assert state.validators[entering].activation_epoch == epoch
    for index in (0, 5, 12):
        assert state.validators[index].exit_epoch == spec.FAR_FUTURE_EPOCH
    for index in (3, 4):
        assert state.validators[index].activation_epoch == spec.FAR_FUTURE_EPOCH
    # Each pair swaps in the same epoch, so the active set keeps its size
    for epoch in range(current_epoch, epochs[1] + 2):
        assert active_count(spec, state, epoch) == 60
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60})
def test_swap_charges_larger_balance(spec, state):
    start(spec, state)
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    # 1 waits first and holds 64 ETH, more than the 60-ETH churn of an epoch
    set_balance(spec, state, 1, 64)
    epochs = expected_consolidation_epochs(spec, state, [64 * increment])
    assert epochs[0] == spec.compute_activation_exit_epoch(spec.get_current_epoch(state)) + 1

    spec.process_registry_updates(state)

    assert state.validators[0].exit_epoch == epochs[0]
    assert state.validators[1].activation_epoch == epochs[0]
    # Charging only the 32 ETH that leave would leave room for a second swap
    assert state.validators[5].exit_epoch == spec.FAR_FUTURE_EPOCH
    assert state.validators[2].activation_epoch == spec.FAR_FUTURE_EPOCH
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60})
def test_no_rotation_with_consolidation_backlog(spec, state):
    start(spec, state)
    current_epoch = spec.get_current_epoch(state)
    state.earliest_consolidation_epoch = spec.compute_activation_exit_epoch(current_epoch) + 1

    spec.process_registry_updates(state)

    for index in INACTIVE:
        assert state.validators[index].activation_epoch == spec.FAR_FUTURE_EPOCH
    assert state.validators[0].exit_epoch == spec.FAR_FUTURE_EPOCH
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60})
def test_no_rotation_in_inactivity_leak(spec, state):
    after_fork_with_inactive_set(spec, state, INACTIVE)
    fork_epoch = state.fork.epoch
    go_to_epoch(spec, state, fork_epoch + 8, finalized=fork_epoch + 1)
    assert spec.is_in_inactivity_leak(state)

    spec.process_registry_updates(state)
    for index in INACTIVE:
        assert state.validators[index].activation_epoch == spec.FAR_FUTURE_EPOCH

    # Once finality is back the same state rotates
    state.finalized_checkpoint.epoch = fork_epoch + 7
    spec.process_registry_updates(state)
    assert state.validators[1].activation_epoch < spec.FAR_FUTURE_EPOCH
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60})
def test_only_finalized_activations_rotate_out(spec, state):
    start(spec, state)
    current_epoch = spec.get_current_epoch(state)
    # Only 40's activation is before the finalized epoch
    active = spec.get_active_validator_indices(state, current_epoch)
    serving_since(spec, state, state.finalized_checkpoint.epoch, active)
    serving_since(spec, state, state.fork.epoch, [40])

    spec.process_registry_updates(state)

    # Churn has room for a second swap, but no other activation is finalized
    assert state.validators[40].exit_epoch < spec.FAR_FUTURE_EPOCH
    assert state.validators[1].activation_epoch < spec.FAR_FUTURE_EPOCH
    assert state.validators[2].activation_epoch == spec.FAR_FUTURE_EPOCH
    assert active_count(spec, state, current_epoch) == 60
    yield "post", state


def give_address(spec, state, index):
    state.validators[index].withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60})
def test_rotated_out_returns_after_withdrawability_delay(spec, state):
    start(spec, state)
    give_address(spec, state, 0)
    give_address(spec, state, 20)
    # 20 exits as any validator does in the epoch 0 is rotated out
    spec.initiate_validator_exit(state, 20)
    spec.process_registry_updates(state)
    leaver = state.validators[0]
    exit_epoch = leaver.exit_epoch
    withdrawable_epoch = leaver.withdrawable_epoch
    assert state.validators[20].withdrawable_epoch == withdrawable_epoch
    eligibility = leaver.activation_eligibility_epoch

    # Exited and slashable until withdrawable; a full exit request is ignored
    go_to_epoch(spec, state, withdrawable_epoch - 2)
    epoch = spec.get_current_epoch(state)
    assert not spec.is_active_validator(leaver, epoch)
    assert not spec.is_in_inactive_set(leaver, epoch)
    assert spec.is_slashable_validator(leaver, epoch)
    spec.process_withdrawal_request(
        state, withdrawal_request(spec, state, 0, spec.FULL_EXIT_REQUEST_AMOUNT)
    )
    spec.process_registry_updates(state)
    assert leaver.exit_epoch == exit_epoch
    assert leaver.withdrawable_epoch == withdrawable_epoch

    # In the epoch before it would become withdrawable, it returns; the
    # consolidation backlog keeps it from being rotated straight back in
    go_to_epoch(spec, state, withdrawable_epoch - 1)
    state.earliest_consolidation_epoch = withdrawable_epoch + spec.MAX_SEED_LOOKAHEAD + 1
    spec.process_registry_updates(state)
    assert leaver.activation_epoch == spec.FAR_FUTURE_EPOCH
    assert leaver.exit_epoch == spec.FAR_FUTURE_EPOCH
    assert leaver.withdrawable_epoch == spec.FAR_FUTURE_EPOCH
    assert leaver.activation_eligibility_epoch == eligibility
    assert spec.is_in_inactive_set(leaver, withdrawable_epoch)
    # So the sweep never takes it
    assert not spec.is_fully_withdrawable_validator(leaver, state.balances[0], withdrawable_epoch)
    # A validator that exited on its own request is withdrawn as before
    assert state.validators[20].withdrawable_epoch == withdrawable_epoch
    assert spec.is_fully_withdrawable_validator(
        state.validators[20], state.balances[20], withdrawable_epoch
    )

    # Back in the inactive set, a full exit makes it withdrawable at once
    spec.process_withdrawal_request(
        state, withdrawal_request(spec, state, 0, spec.FULL_EXIT_REQUEST_AMOUNT)
    )
    assert leaver.withdrawable_epoch == spec.get_current_epoch(state)
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60})
def test_slashed_rotated_out_does_not_return(spec, state):
    start(spec, state)
    spec.process_registry_updates(state)
    exit_epoch = state.validators[0].exit_epoch
    go_to_epoch(spec, state, exit_epoch + 1)
    spec.slash_validator(state, 0)
    withdrawable_epoch = state.validators[0].withdrawable_epoch
    # On minimal, slashing does not move a rotated-out validator's withdrawable epoch
    assert withdrawable_epoch == exit_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY

    go_to_epoch(spec, state, withdrawable_epoch - 1)
    spec.process_registry_updates(state)

    assert state.validators[0].exit_epoch == exit_epoch
    assert state.validators[0].withdrawable_epoch == withdrawable_epoch
    assert not spec.is_in_inactive_set(state.validators[0], withdrawable_epoch)
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60})
def test_returned_validator_waits_behind_earlier_ones(spec, state):
    start(spec, state)
    # Two swaps: 0 for 1, then 5 for 2 an epoch later
    spec.process_registry_updates(state)
    first_return = state.validators[0].withdrawable_epoch - 1
    assert state.validators[5].withdrawable_epoch - 1 == first_return + 1
    # 0 holds the largest balance when it returns
    set_balance(spec, state, 0, 64)

    go_to_epoch(spec, state, first_return)
    spec.process_registry_updates(state)
    # 3 and 4 have waited since the fork, so they go first
    assert spec.is_in_inactive_set(state.validators[0], first_return + 1)
    for index in (3, 4):
        assert state.validators[index].activation_epoch < spec.FAR_FUTURE_EPOCH
    assert state.validators[0].activation_epoch == spec.FAR_FUTURE_EPOCH

    # 5 returns an epoch later; 0 and 5 left together, and 0 is larger
    go_to_epoch(spec, state, first_return + 1)
    spec.process_registry_updates(state)
    assert spec.is_in_inactive_set(state.validators[5], first_return + 2)
    activation_epoch = state.validators[0].activation_epoch
    assert activation_epoch < spec.FAR_FUTURE_EPOCH
    assert spec.is_active_validator(state.validators[0], activation_epoch)
    assert state.validators[5].activation_epoch == spec.FAR_FUTURE_EPOCH
    yield "post", state
