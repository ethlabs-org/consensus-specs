from eth_consensus_specs.test.context import spec_state_test, with_heze_and_later
from eth_consensus_specs.test.helpers.withdrawals import set_compounding_withdrawal_credential


def _set_compounding_balance(spec, state, index, balance):
    set_compounding_withdrawal_credential(spec, state, index)
    state.balances[index] = balance


@with_heze_and_later
@spec_state_test
def test_compounding_effective_balance_rises_above_electra_cap(spec, state):
    index = 0
    balance = spec.MAX_EFFECTIVE_BALANCE_ELECTRA * 2 + spec.EFFECTIVE_BALANCE_INCREMENT // 2
    _set_compounding_balance(spec, state, index, balance)

    spec.process_effective_balance_updates(state)

    assert state.validators[index].effective_balance == spec.MAX_EFFECTIVE_BALANCE_ELECTRA * 2


@with_heze_and_later
@spec_state_test
def test_compounding_effective_balance_capped_at_heze_cap(spec, state):
    index = 0
    _set_compounding_balance(spec, state, index, spec.MAX_EFFECTIVE_BALANCE_HEZE * 2)

    spec.process_effective_balance_updates(state)

    assert state.validators[index].effective_balance == spec.MAX_EFFECTIVE_BALANCE_HEZE


@with_heze_and_later
@spec_state_test
def test_execution_effective_balance_still_capped_at_min_activation_balance(spec, state):
    index = 0
    validator = state.validators[index]
    validator.withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x11" * 20
    )
    state.balances[index] = spec.MAX_EFFECTIVE_BALANCE_ELECTRA

    spec.process_effective_balance_updates(state)

    assert state.validators[index].effective_balance == spec.MIN_ACTIVATION_BALANCE


@with_heze_and_later
@spec_state_test
def test_compounding_balance_between_caps_is_not_swept(spec, state):
    index = 0
    balance = spec.MAX_EFFECTIVE_BALANCE_ELECTRA + spec.EFFECTIVE_BALANCE_INCREMENT * 10
    _set_compounding_balance(spec, state, index, balance)
    spec.process_effective_balance_updates(state)
    validator = state.validators[index]

    assert not spec.is_partially_withdrawable_validator(validator, state.balances[index])


@with_heze_and_later
@spec_state_test
def test_compounding_balance_above_heze_cap_is_swept(spec, state):
    index = 0
    balance = spec.MAX_EFFECTIVE_BALANCE_HEZE + spec.EFFECTIVE_BALANCE_INCREMENT
    _set_compounding_balance(spec, state, index, balance)
    spec.process_effective_balance_updates(state)
    validator = state.validators[index]

    assert validator.effective_balance == spec.MAX_EFFECTIVE_BALANCE_HEZE
    assert spec.is_partially_withdrawable_validator(validator, state.balances[index])


@with_heze_and_later
@spec_state_test
def test_balance_weighted_selection_is_proportional_above_electra_cap(spec, state):
    # Alternate validators at the Heze cap and at the Electra cap. With the
    # acceptance ceiling at the Heze cap, the larger ones are drawn about four
    # times as often; with the old ceiling both would saturate and be drawn
    # equally often.
    indices = list(range(16))
    for index in indices:
        validator = state.validators[index]
        set_compounding_withdrawal_credential(spec, state, index)
        if index % 2 == 0:
            validator.effective_balance = spec.MAX_EFFECTIVE_BALANCE_HEZE
        else:
            validator.effective_balance = spec.MAX_EFFECTIVE_BALANCE_ELECTRA
    selected = spec.compute_balance_weighted_selection(
        state,
        [spec.ValidatorIndex(index) for index in indices],
        b"\x42" * 32,
        size=spec.Uint64(4000),
        shuffle_indices=False,
    )
    large = sum(1 for index in selected if index % 2 == 0)
    small = len(selected) - large

    assert 3 * small < large < 5 * small


@with_heze_and_later
@spec_state_test
def test_balance_weighted_selection_always_accepts_heze_cap(spec, state):
    indices = [spec.ValidatorIndex(index) for index in range(8)]
    for index in indices:
        state.validators[index].effective_balance = spec.MAX_EFFECTIVE_BALANCE_HEZE
    selected = spec.compute_balance_weighted_selection(
        state, indices, b"\x07" * 32, size=spec.Uint64(len(indices)), shuffle_indices=False
    )

    assert list(selected) == indices
