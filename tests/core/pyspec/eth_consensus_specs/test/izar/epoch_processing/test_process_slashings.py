from eth_consensus_specs.test.context import spec_state_test, with_izar_and_later
from eth_consensus_specs.test.helpers.epoch_processing import (
    run_epoch_processing_step,
    run_epoch_processing_to,
)
from eth_consensus_specs.test.helpers.izar.attesting_set import (
    get_core,
    move_half_of_core_to_orbit,
)
from eth_consensus_specs.test.helpers.state import next_epoch


@with_izar_and_later
@spec_state_test
def test_correlation_penalty_is_relative_to_core_stake(spec, state):
    """
    Slashed validators with a sixth of the stake of the current epoch's core
    lose half of their balance. The cores of the previous and next epochs, or
    the whole attesting set, would give another penalty.
    """
    next_epoch(spec, state)
    core_stake = move_half_of_core_to_orbit(spec, state)
    epoch = spec.get_current_epoch(state)
    slashed = state.validators[0]
    slashed.slashed = True
    slashed.withdrawable_epoch = epoch + spec.EPOCHS_PER_SLASHINGS_VECTOR // 2
    # The slashed validator and others that are no longer in the state's core
    state.slashings[1] = core_stake // 6 + 1

    # The rewards and penalties of the same epoch come first
    run_epoch_processing_to(spec, state, "process_slashings")
    pre_balance = state.balances[0]
    yield from run_epoch_processing_step(spec, state, "process_slashings")

    assert state.balances[0] == pre_balance - slashed.effective_balance // 2


@with_izar_and_later
@spec_state_test
def test_correlation_penalty_counts_slashings_outside_core(spec, state):
    """
    One validator of the core and validators of the orbit are slashed, together
    with an eighth of the stake of the core. Each loses three eighths of its
    32 ETH.
    """
    next_epoch(spec, state)
    move_half_of_core_to_orbit(spec, state)
    epoch = spec.get_current_epoch(state)
    core = get_core(spec, state, epoch)
    assert len(core) % 8 == 0
    outsiders = list(spec.get_attesting_set(state, epoch).orbit)[: len(core) // 8 - 1]
    assert len(outsiders) > 0
    slashed = [core[0], *outsiders]
    for index in slashed:
        spec.slash_validator(state, index)
        state.validators[index].withdrawable_epoch = epoch + spec.EPOCHS_PER_SLASHINGS_VECTOR // 2

    # The rewards and penalties of the same epoch come first
    run_epoch_processing_to(spec, state, "process_slashings")
    pre_balances = [state.balances[index] for index in slashed]
    yield from run_epoch_processing_step(spec, state, "process_slashings")

    for index, pre_balance in zip(slashed, pre_balances, strict=True):
        assert state.balances[index] == pre_balance - 12 * spec.EFFECTIVE_BALANCE_INCREMENT
