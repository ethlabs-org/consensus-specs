from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with

ADDRESS = b"\x22" * 20
ETH = 10**9


@with_phases([PQ])
@spec_state_test
def test_stored_cap_below_effective_balance(spec, state):
    """
    A validator at 2,048 ETH whose sweep threshold is 64 ETH, as a registration
    can set at the upgrade, once its balance has risen past the upward
    hysteresis threshold.
    """
    index = 0
    validator = state.validators[index]
    validator.withdrawal_credentials = spec.Bytes32(
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    validator.sweep_threshold = 64 * ETH
    validator.effective_balance = 2048 * ETH
    state.balances[index] = 2048 * ETH + 1500 * 10**6

    yield from run_epoch_processing_with(spec, state, "process_effective_balance_updates")

    # The stored cap applies, so the effective balance falls to it and the
    # sweep withdraws the rest
    assert spec.get_max_effective_balance(state.validators[index]) == 64 * ETH
    assert state.validators[index].effective_balance == 64 * ETH
