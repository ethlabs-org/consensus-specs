from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with

ADDRESS = b"\x22" * 20
ETH = 10**9


@with_phases([PQ])
@spec_state_test
def test_stored_cap_out_of_range_falls_back_to_default(spec, state):
    """
    A stored cap outside ``[MIN_ACTIVATION_BALANCE, MAX_EFFECTIVE_BALANCE_PQ]``
    reads as ``MAX_EFFECTIVE_BALANCE_ELECTRA`` (2,048 ETH).
    """
    for index, raw_cap in ((0, 16), (1, 9000)):
        validator = state.validators[index]
        validator.withdrawal_credentials = spec.Bytes32(
            spec.COMPOUNDING_WITHDRAWAL_PREFIX
            + raw_cap.to_bytes(2, "little")
            + b"\x00" * 9
            + ADDRESS
        )
        validator.effective_balance = 2048 * ETH
        state.balances[index] = 2048 * ETH + 1500 * 10**6

    yield from run_epoch_processing_with(spec, state, "process_effective_balance_updates")

    for index in (0, 1):
        assert spec.get_max_effective_balance(state.validators[index]) == 2048 * ETH
        assert state.validators[index].effective_balance == 2048 * ETH


@with_phases([PQ])
@spec_state_test
def test_stored_cap_within_range_low_and_high(spec, state):
    """
    Valid caps in ``[MIN_ACTIVATION_BALANCE, MAX_EFFECTIVE_BALANCE_PQ]`` apply
    both below and above ``MAX_EFFECTIVE_BALANCE_ELECTRA``.
    """
    low_validator = state.validators[0]
    low_validator.withdrawal_credentials = spec.Bytes32(
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + (64).to_bytes(2, "little") + b"\x00" * 9 + ADDRESS
    )
    low_validator.effective_balance = 63 * ETH
    state.balances[0] = 70 * ETH

    high_validator = state.validators[1]
    high_validator.withdrawal_credentials = spec.Bytes32(
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + (4096).to_bytes(2, "little") + b"\x00" * 9 + ADDRESS
    )
    high_validator.effective_balance = 2048 * ETH
    state.balances[1] = 4096 * ETH

    yield from run_epoch_processing_with(spec, state, "process_effective_balance_updates")

    assert spec.get_max_effective_balance(state.validators[0]) == 64 * ETH
    assert state.validators[0].effective_balance == 64 * ETH
    assert spec.get_max_effective_balance(state.validators[1]) == 4096 * ETH
    assert state.validators[1].effective_balance == 4096 * ETH
