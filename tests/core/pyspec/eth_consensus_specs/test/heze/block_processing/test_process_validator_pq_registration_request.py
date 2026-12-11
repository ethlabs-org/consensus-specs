from eth_consensus_specs.test.context import (
    spec_state_test,
    with_all_phases_from_except,
)
from eth_consensus_specs.test.helpers.constants import (
    HEZE,
    PQ,
)
from eth_consensus_specs.test.helpers.keys import pubkeys


def set_compounding_withdrawal_address(spec, state, validator_index, address):
    state.validators[validator_index].withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + address
    )


def prepare_validator_pq_registration_request(
    spec,
    state,
    validator_index,
    pq_data,
    source_address=None,
    target_index=None,
    sweep_threshold=32,
):
    validator = state.validators[validator_index]
    if source_address is None:
        source_address = validator.withdrawal_credentials[12:]
    if target_index is None:
        target_index = validator_index
    return spec.ValidatorPQRegistrationRequest(
        source_address=source_address,
        source_pubkey=validator.pubkey,
        target_pubkey=state.validators[target_index].pubkey,
        pq_data=pq_data,
        sweep_threshold=sweep_threshold,
    )


def get_validator_pq_registrations(state):
    return [
        (
            registration.validator_index,
            registration.target_index,
            registration.pq_data,
            registration.sweep_threshold,
        )
        for registration in state.validator_pq_registrations
    ]


def register_pq_public_key(spec, state, validator_index, sweep_threshold=32):
    set_compounding_withdrawal_address(spec, state, validator_index, b"\x55" * 20)
    pq_data = bytes([validator_index + 1]) * 72
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_registration_request(
            spec, state, validator_index, pq_data, sweep_threshold=sweep_threshold
        ),
    )
    return pq_data


def run_validator_pq_registration_request_processing(spec, state, request, valid=True):
    """
    Run ``process_validator_pq_registration_request``, yielding:
      - pre-state ('pre')
      - validator_pq_registration_request ('validator_pq_registration_request')
      - post-state ('post').

    The function never raises. If ``valid`` is False, expect the request to be
    ignored without changing the state.
    """
    pre_state = state.copy()

    yield "pre", state
    yield "validator_pq_registration_request", request

    spec.process_validator_pq_registration_request(state, request)

    yield "post", state

    if not valid:
        assert state == pre_state


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__success(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert len(state.validator_pq_registrations) == 1
    assert state.validator_pq_registrations[0].validator_index == 0
    assert state.validator_pq_registrations[0].pq_data == b"\x22" * 72


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__overwrites_registration(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)
    )
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert len(state.validator_pq_registrations) == 1
    assert state.validator_pq_registrations[0].pq_data == b"\x33" * 72


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__registrations_for_two_validators(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 72)
    )
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert [registration.validator_index for registration in state.validator_pq_registrations] == [
        1,
        0,
    ]


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__exited_validator(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.initiate_validator_exit(state, 0)
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__slashed_validator(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.slash_validator(state, 0)
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__unknown_pubkey(spec, state):
    unknown_pubkey = pubkeys[len(state.validators)]
    request = spec.ValidatorPQRegistrationRequest(
        source_address=b"\x11" * 20,
        source_pubkey=unknown_pubkey,
        target_pubkey=unknown_pubkey,
        pq_data=b"\x22" * 72,
        sweep_threshold=32,
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__bls_withdrawal_credentials(spec, state):
    state.validators[0].withdrawal_credentials = (
        spec.BLS_WITHDRAWAL_PREFIX + spec.sha256(state.validators[0].pubkey)[1:]
    )
    request = prepare_validator_pq_registration_request(
        spec, state, 0, b"\x22" * 72, source_address=b"\x11" * 20
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__bls_credentials_matching_source_address(
    spec, state
):
    # The source address matches, so only the credential prefix check applies
    state.validators[0].withdrawal_credentials = (
        spec.BLS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x11" * 20
    )
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)
    assert request.source_address == b"\x11" * 20

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__eth1_withdrawal_credentials(spec, state):
    state.validators[0].withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x11" * 20
    )
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert len(state.validator_pq_registrations) == 1
    assert state.validator_pq_registrations[0].validator_index == 0
    assert state.validator_pq_registrations[0].pq_data == b"\x22" * 72


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__wrong_source_address(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    request = prepare_validator_pq_registration_request(
        spec, state, 0, b"\x22" * 72, source_address=b"\x44" * 20
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__pq_data_already_registered(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x44" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)
    )
    request = prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__resubmitted_registration(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)
    )
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__overwritten_pq_data_can_be_registered(
    spec, state
):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x44" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)
    )
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 72)
    )
    request = prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert [
        (registration.validator_index, registration.pq_data)
        for registration in state.validator_pq_registrations
    ] == [
        (0, b"\x33" * 72),
        (1, b"\x22" * 72),
    ]


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__first_part_already_registered(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x44" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)
    )
    # Same first part, different second part
    request = prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 36 + b"\x33" * 36)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__overwrites_second_part(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)
    )
    # Same first part, different second part
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 36 + b"\x33" * 36)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert len(state.validator_pq_registrations) == 1
    assert state.validator_pq_registrations[0].pq_data == b"\x22" * 36 + b"\x33" * 36


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__second_part_already_registered(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x44" * 20)
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 36 + b"\x55" * 36),
    )
    # Different first part, same second part
    request = prepare_validator_pq_registration_request(spec, state, 1, b"\x33" * 36 + b"\x55" * 36)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert [
        (registration.validator_index, registration.pq_data)
        for registration in state.validator_pq_registrations
    ] == [
        (0, b"\x22" * 36 + b"\x55" * 36),
        (1, b"\x33" * 36 + b"\x55" * 36),
    ]


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__consolidation(spec, state):
    target_pq_data = register_pq_public_key(spec, state, 1)
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    request = prepare_validator_pq_registration_request(
        spec, state, 0, target_pq_data, target_index=1
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [
        (1, 1, target_pq_data, 32),
        (0, 1, target_pq_data, 32),
    ]


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_shared_target(spec, state):
    target_pq_data = register_pq_public_key(spec, state, 2)
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_registration_request(spec, state, 0, target_pq_data, target_index=2),
    )
    request = prepare_validator_pq_registration_request(
        spec, state, 1, target_pq_data, target_index=2
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert [registration.validator_index for registration in state.validator_pq_registrations] == [
        2,
        0,
        1,
    ]


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_different_addresses(spec, state):
    target_pq_data = register_pq_public_key(spec, state, 2)
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x44" * 20)
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_registration_request(spec, state, 0, target_pq_data, target_index=2),
    )
    request = prepare_validator_pq_registration_request(
        spec, state, 1, target_pq_data, target_index=2
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert [registration.validator_index for registration in state.validator_pq_registrations] == [
        2,
        0,
        1,
    ]


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_unknown_target(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    request = spec.ValidatorPQRegistrationRequest(
        source_address=b"\x11" * 20,
        source_pubkey=state.validators[0].pubkey,
        target_pubkey=pubkeys[len(state.validators)],
        pq_data=b"\x22" * 72,
        sweep_threshold=32,
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_unregistered_target(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    request = prepare_validator_pq_registration_request(
        spec, state, 0, b"\x22" * 72, target_index=1
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_consolidating_target(spec, state):
    target_pq_data = register_pq_public_key(spec, state, 2)
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_registration_request(spec, state, 1, target_pq_data, target_index=2),
    )
    request = prepare_validator_pq_registration_request(
        spec, state, 0, target_pq_data, target_index=1
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_exited_target(spec, state):
    target_pq_data = register_pq_public_key(spec, state, 1)
    spec.initiate_validator_exit(state, 1)
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    request = prepare_validator_pq_registration_request(
        spec, state, 0, target_pq_data, target_index=1
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_eth1_target_rejected(spec, state):
    state.validators[1].withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x55" * 20
    )
    target_pq_data = b"\x22" * 72
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, target_pq_data)
    )
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    request = prepare_validator_pq_registration_request(
        spec, state, 0, target_pq_data, target_index=1
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_inactive_target_rejected(
    spec, state
):
    target_pq_data = register_pq_public_key(spec, state, 1)
    state.validators[1].activation_epoch = spec.FAR_FUTURE_EPOCH
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    request = prepare_validator_pq_registration_request(
        spec, state, 0, target_pq_data, target_index=1
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_source_pending_withdrawal_rejected(
    spec, state
):
    target_pq_data = register_pq_public_key(spec, state, 1)
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    state.pending_partial_withdrawals.append(
        spec.PendingPartialWithdrawal(
            validator_index=0, amount=spec.EFFECTIVE_BALANCE_INCREMENT, withdrawable_epoch=10
        )
    )
    request = prepare_validator_pq_registration_request(
        spec, state, 0, target_pq_data, target_index=1
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_different_threshold_allowed(
    spec, state
):
    target_pq_data = register_pq_public_key(spec, state, 1, sweep_threshold=2048)
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    request = prepare_validator_pq_registration_request(
        spec, state, 0, target_pq_data, target_index=1, sweep_threshold=8192
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [
        (1, 1, target_pq_data, 2048),
        (0, 1, target_pq_data, 8192),
    ]


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__noop_resubmission_keeps_epoch(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72, sweep_threshold=64),
    )
    assert state.validator_pq_registrations[0].epoch == 0
    state.slot += spec.SLOTS_PER_EPOCH * 2
    request = prepare_validator_pq_registration_request(
        spec, state, 0, b"\x22" * 72, sweep_threshold=64
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)

    assert state.validator_pq_registrations[0].epoch == 0


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__overwrites_key_with_consolidation(spec, state):
    target_pq_data = register_pq_public_key(spec, state, 1)
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)
    )
    request = prepare_validator_pq_registration_request(
        spec, state, 0, target_pq_data, target_index=1
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state)[1] == (0, 1, target_pq_data, 32)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__overwrites_consolidation_with_key(spec, state):
    target_pq_data = register_pq_public_key(spec, state, 1)
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_registration_request(spec, state, 0, target_pq_data, target_index=1),
    )
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state)[1] == (0, 0, b"\x22" * 72, 32)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__builder_pubkey(spec, state):
    builder = state.builders[0]
    assert builder.pubkey not in [validator.pubkey for validator in state.validators]
    request = spec.ValidatorPQRegistrationRequest(
        source_address=builder.execution_address,
        source_pubkey=builder.pubkey,
        target_pubkey=builder.pubkey,
        pq_data=b"\x22" * 72,
        sweep_threshold=32,
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__pq_data_registered_by_builder(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    state.builder_pq_registrations.append(
        spec.BuilderPQRegistration(builder_pubkey=state.builders[0].pubkey, pq_data=b"\x22" * 36)
    )
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 36 + b"\x33" * 36)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert len(state.validator_pq_registrations) == 1
