from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ

ADDRESS = b"\x22" * 20
ETH = 10**9


def compounding_credentials(spec, cap_eth=0):
    return spec.Bytes32(
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + cap_eth.to_bytes(2, "little") + b"\x00" * 9 + ADDRESS
    )


def switch_request(spec, state, index):
    pubkey = spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey
    return spec.ConsolidationRequest(
        source_address=ADDRESS, source_pubkey=pubkey, target_pubkey=pubkey
    )


@with_phases([PQ])
@spec_state_test
def test_max_effective_balance_from_sweep_threshold(spec, state):
    validator = state.validators[0]
    for padding in (0, 32, 4096, 8193):
        validator.withdrawal_credentials = compounding_credentials(spec, padding)
        for cap_eth in (32, 2047, 2048, 4096, 8192):
            validator.sweep_threshold = cap_eth * ETH
            # The field is the cap; bytes 1-2 of the credentials are ignored
            assert spec.get_max_effective_balance(validator) == cap_eth * ETH
    validator.withdrawal_credentials = spec.Bytes32(
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + (8192).to_bytes(2, "little") + b"\x00" * 9 + ADDRESS
    )
    validator.sweep_threshold = 8192 * ETH
    # A 0x01 validator's field is dormant
    assert spec.get_max_effective_balance(validator) == spec.MIN_ACTIVATION_BALANCE


@with_phases([PQ])
@spec_state_test
def test_switch_request_from_compounding_ignored(spec, state):
    index = 0
    state.validators[index].withdrawal_credentials = compounding_credentials(spec)
    state.balances[index] = 3000 * ETH
    request = switch_request(spec, state, index)
    assert not spec.is_valid_switch_to_compounding_request(state, request)
    pre_state = state.copy()

    spec.process_consolidation_request(state, request)

    # The credentials and the cap are unchanged
    assert state == pre_state
    assert spec.get_max_effective_balance(state.validators[index]) == 2048 * ETH


@with_phases([PQ])
@spec_state_test
def test_switch_request_from_eth1_credentials_keeps_default_cap(spec, state):
    index = 0
    state.validators[index].withdrawal_credentials = spec.Bytes32(
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    spec.process_consolidation_request(state, switch_request(spec, state, index))

    validator = state.validators[index]
    assert spec.has_compounding_withdrawal_credential(validator)
    assert spec.get_max_effective_balance(validator) == 2048 * ETH


@with_phases([PQ])
@spec_state_test
def test_deposit_gets_default_cap(spec, state):
    # Bytes 1-2 no longer choose a cap: every new validator gets the default
    for padding in (0, 4096):
        credentials = compounding_credentials(spec, padding)
        validator = spec.get_validator_from_deposit(
            state.validators[0].pubkey,
            state.validators[0].vrf_root,
            credentials,
            5000 * ETH,
        )
        assert validator.withdrawal_credentials == credentials
        assert validator.sweep_threshold == spec.MAX_EFFECTIVE_BALANCE_ELECTRA
        assert validator.effective_balance == 2048 * ETH
