from eth_consensus_specs.test.context import (
    spec_state_test,
    with_all_phases_from_except,
)
from eth_consensus_specs.test.electra.block_processing.test_process_consolidation_request import (
    run_consolidation_processing,
    run_switch_to_compounding_processing,
)
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.withdrawals import set_eth1_withdrawal_credential_with_balance
from eth_consensus_specs.test.heze.block_processing.test_process_validator_pq_registration_request import (
    get_validator_pq_registrations,
    prepare_validator_pq_registration_request,
    run_validator_pq_registration_request_processing,
    set_compounding_withdrawal_address,
)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_consolidation_request__switch_to_compounding_with_pq_consolidation(spec, state):
    """
    A switch to compounding credentials is not a consolidation into another
    validator: it is applied to a validator that has registered a PQ
    consolidation, and the registration is kept.
    """
    address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, 0, address=address)
    set_eth1_withdrawal_credential_with_balance(spec, state, 1, address=address)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x33" * 72)
    )
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_registration_request(spec, state, 0, b"\x00" * 72, target_index=1),
    )
    pubkey = state.validators[0].pubkey
    consolidation = spec.ConsolidationRequest(
        source_address=address,
        source_pubkey=pubkey,
        target_pubkey=pubkey,
    )

    yield from run_switch_to_compounding_processing(spec, state, consolidation)

    assert get_validator_pq_registrations(state) == [
        (1, 1, b"\x33" * 72, 32),
        (0, 1, b"\x00" * 72, 0),
    ]


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_after_target_update(spec, state):
    """A target can rotate its key between two incoming consolidations."""
    for validator_index in (0, 1, 2):
        set_compounding_withdrawal_address(spec, state, validator_index, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 2, b"\x22" * 72)
    )
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_registration_request(spec, state, 0, b"\x00" * 72, target_index=2),
    )
    state.slot += 1
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 2, b"\x33" * 72)
    )
    request = prepare_validator_pq_registration_request(
        spec, state, 1, b"\x00" * 72, target_index=2
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [
        (2, 2, b"\x33" * 72, 32),
        (0, 2, b"\x00" * 72, 0),
        (1, 2, b"\x00" * 72, 0),
    ]
    assert state.validator_pq_registrations[0].slot == state.slot
    assert state.validator_pq_registrations[1].slot == state.slot - 1
    assert state.validator_pq_registrations[2].slot == state.slot


def prepare_consolidation_churn(spec, state):
    """
    Let the sources of the test consolidate on either preset: move past
    SHARD_COMMITTEE_PERIOD and give the last validator enough effective
    balance for a consolidation churn above MIN_ACTIVATION_BALANCE.
    """
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    while spec.get_consolidation_churn_limit(state) <= 2 * spec.MIN_ACTIVATION_BALANCE:
        state.validators[len(state.validators) - 1].effective_balance += (
            spec.config.CONSOLIDATION_CHURN_LIMIT_QUOTIENT * spec.MIN_ACTIVATION_BALANCE
        )


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_consolidation_request__target_pq_consolidation_any_preset(spec, state):
    """
    A consolidation request into a validator that has registered a PQ
    consolidation into another validator is applied, on both presets. The
    source, registered for itself, loses its registration.
    """
    prepare_consolidation_churn(spec, state)
    source_index, target_index, pq_target_index = 0, 1, 2
    address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=address)
    set_compounding_withdrawal_address(spec, state, target_index, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, pq_target_index, b"\x11" * 20)
    for index, pq_data in ((source_index, b"\x44" * 72), (pq_target_index, b"\x33" * 72)):
        spec.process_validator_pq_registration_request(
            state, prepare_validator_pq_registration_request(spec, state, index, pq_data)
        )
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_registration_request(
            spec, state, target_index, b"\x00" * 72, target_index=pq_target_index
        ),
    )
    consolidation = spec.ConsolidationRequest(
        source_address=address,
        source_pubkey=state.validators[source_index].pubkey,
        target_pubkey=state.validators[target_index].pubkey,
    )

    yield from run_consolidation_processing(spec, state, consolidation)

    # Registration removal swaps entries, so compare sorted
    assert sorted(get_validator_pq_registrations(state)) == [
        (target_index, pq_target_index, b"\x00" * 72, 0),
        (pq_target_index, pq_target_index, b"\x33" * 72, 32),
    ]


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_consolidation_request__target_with_pq_consolidations_into_it(spec, state):
    """
    A consolidation request into a validator that is registered for itself,
    and that other validators have registered PQ consolidations into, is
    applied, on both presets.
    """
    prepare_consolidation_churn(spec, state)
    source_index, target_index, pq_source_index = 0, 1, 2
    address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=address)
    set_compounding_withdrawal_address(spec, state, target_index, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, pq_source_index, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, target_index, b"\x33" * 72)
    )
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_registration_request(
            spec, state, pq_source_index, b"\x00" * 72, target_index=target_index
        ),
    )
    consolidation = spec.ConsolidationRequest(
        source_address=address,
        source_pubkey=state.validators[source_index].pubkey,
        target_pubkey=state.validators[target_index].pubkey,
    )

    yield from run_consolidation_processing(spec, state, consolidation)

    assert get_validator_pq_registrations(state) == [
        (target_index, target_index, b"\x33" * 72, 32),
        (pq_source_index, target_index, b"\x00" * 72, 0),
    ]
