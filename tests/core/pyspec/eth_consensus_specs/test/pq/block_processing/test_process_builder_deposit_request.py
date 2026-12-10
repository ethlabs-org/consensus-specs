from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys

ADDRESS = b"\x44" * 20


def prepare_xmss_builder_deposit_request(spec, pubkey):
    return spec.BuilderDepositRequest(
        pubkey=spec.XMSS_DEPOSIT_PREFIX + pubkey,
        withdrawal_credentials=spec.BUILDER_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS,
        amount=spec.MIN_DEPOSIT_AMOUNT,
        signature=spec.BLSSignature(),
    )


def run_builder_deposit_request(spec, state, request):
    yield "pre", state
    yield "builder_deposit_request", request
    spec.process_builder_deposit_request(state, request)
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_new_builder_gets_the_key_its_deposit_names(spec, state):
    pubkey = xmss_pubkeys[len(state.validators) + len(state.builders)]
    assert not spec.is_registered_xmss_pubkey(state, pubkey)
    request = prepare_xmss_builder_deposit_request(spec, pubkey)

    yield from run_builder_deposit_request(spec, state, request)

    builder_index = [builder.pubkey for builder in state.builders].index(request.pubkey)
    assert spec.get_builder_xmss_pubkey(state, builder_index) == pubkey
    assert state.builders[builder_index].withdrawable_epoch == spec.FAR_FUTURE_EPOCH


@with_phases([PQ])
@spec_state_test
def test_new_builder_with_a_validator_key_is_exited(spec, state):
    pubkey = spec.get_validator_xmss_pubkey(state, 0)
    assert pubkey != spec.XMSSPubkey()
    request = prepare_xmss_builder_deposit_request(spec, pubkey)
    pre_registrations = list(state.builder_pq_registrations)

    yield from run_builder_deposit_request(spec, state, request)

    builder_index = [builder.pubkey for builder in state.builders].index(request.pubkey)
    assert spec.get_builder_xmss_pubkey(state, builder_index) == spec.XMSSPubkey()
    assert state.builders[builder_index].withdrawable_epoch < spec.FAR_FUTURE_EPOCH
    assert list(state.builder_pq_registrations) == pre_registrations


@with_phases([PQ])
@spec_state_test
def test_new_validator_with_a_builder_key_is_exited(spec, state):
    pubkey = spec.get_builder_xmss_pubkey(state, 0)
    assert pubkey != spec.XMSSPubkey()
    assert not any(
        registration.pq_data[:32] == pubkey for registration in state.validator_pq_registrations
    )
    deposit = spec.PendingDeposit(
        pubkey=spec.XMSS_DEPOSIT_PREFIX + pubkey,
        withdrawal_credentials=spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS,
        amount=spec.MIN_ACTIVATION_BALANCE,
        signature=b"\x00" * 96,
        slot=state.slot,
    )
    index = spec.get_index_for_new_validator(state)

    yield "pre", state
    spec.apply_pending_deposit(state, deposit)
    yield "post", state

    assert spec.get_validator_xmss_pubkey(state, index) == spec.XMSSPubkey()
    assert state.validators[index].exit_epoch < spec.FAR_FUTURE_EPOCH


def preregister_and_deposit_validator(spec, state, key_index):
    pubkey = xmss_pubkeys[key_index]
    credentials = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x22" * 20
    spec.process_validator_preregistration_request(
        state,
        spec.ValidatorPreregistrationRequest(
            pubkey=pubkey, withdrawal_credentials=credentials, vrf_root=get_vrf_root(key_index)
        ),
    )
    spec.process_deposit_request(
        state,
        spec.DepositRequest(
            pubkey=spec.XMSS_DEPOSIT_PREFIX + pubkey,
            withdrawal_credentials=credentials,
            amount=spec.MIN_ACTIVATION_BALANCE,
            signature=bytes(get_vrf_root(key_index)) + b"\x00" * 64,
            index=0,
        ),
    )
    # The matching deposit consumed the binding and waits in the queue
    assert spec.get_validator_preregistration(state, pubkey) is None
    return pubkey


@with_phases([PQ])
@spec_state_test
def test_builder_deposit_cannot_take_the_key_of_a_pending_validator(spec, state):
    """
    A builder deposit that copies the key of a validator whose deposit waits in
    the queue is exited, and the validator still gets its key.
    """
    pubkey = preregister_and_deposit_validator(
        spec, state, len(state.validators) + len(state.builders)
    )
    request = prepare_xmss_builder_deposit_request(spec, pubkey)

    yield from run_builder_deposit_request(spec, state, request)

    builder_index = [builder.pubkey for builder in state.builders].index(request.pubkey)
    assert spec.get_builder_xmss_pubkey(state, builder_index) == spec.XMSSPubkey()
    assert state.builders[builder_index].withdrawable_epoch < spec.FAR_FUTURE_EPOCH
    index = spec.get_index_for_new_validator(state)
    spec.apply_pending_deposit(state, state.pending_deposits[-1])
    assert spec.get_validator_xmss_pubkey(state, index) == pubkey
    assert state.validators[index].exit_epoch == spec.FAR_FUTURE_EPOCH


@with_phases([PQ])
@spec_state_test
def test_builder_deposit_cannot_take_a_preregistered_key(spec, state):
    key_index = len(state.validators) + len(state.builders)
    pubkey = xmss_pubkeys[key_index]
    spec.process_validator_preregistration_request(
        state,
        spec.ValidatorPreregistrationRequest(
            pubkey=pubkey,
            withdrawal_credentials=spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS,
            vrf_root=get_vrf_root(key_index),
        ),
    )
    request = prepare_xmss_builder_deposit_request(spec, pubkey)

    yield from run_builder_deposit_request(spec, state, request)

    builder_index = [builder.pubkey for builder in state.builders].index(request.pubkey)
    assert spec.get_builder_xmss_pubkey(state, builder_index) == spec.XMSSPubkey()
    assert spec.get_validator_preregistration(state, pubkey) is not None


@with_phases([PQ])
@spec_state_test
def test_preregistration_refuses_a_builder_key(spec, state):
    pubkey = spec.get_builder_xmss_pubkey(state, 0)
    assert pubkey != spec.XMSSPubkey()
    spec.process_validator_preregistration_request(
        state,
        spec.ValidatorPreregistrationRequest(
            pubkey=pubkey,
            withdrawal_credentials=spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS,
            vrf_root=spec.Root(),
        ),
    )
    assert spec.get_validator_preregistration(state, pubkey) is None
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_returning_builder_keeps_its_key_after_index_reuse(spec, state):
    key = xmss_pubkeys[len(state.validators) + len(state.builders)]
    other = xmss_pubkeys[len(state.validators) + len(state.builders) + 1]
    request = prepare_xmss_builder_deposit_request(spec, key)
    spec.process_builder_deposit_request(state, request)
    first = [builder.pubkey for builder in state.builders].index(request.pubkey)
    # The builder exits and is swept, and its index goes to another builder
    spec.initiate_builder_exit(state, first)
    state.builders[first].balance = 0
    state.builders[first].withdrawable_epoch = spec.get_current_epoch(state)
    spec.process_builder_deposit_request(state, prepare_xmss_builder_deposit_request(spec, other))
    assert state.builders[first].pubkey == spec.XMSS_DEPOSIT_PREFIX + other

    # The owner of the key deposits again
    yield from run_builder_deposit_request(spec, state, request)

    again = [builder.pubkey for builder in state.builders].index(request.pubkey)
    assert again != first
    assert spec.get_builder_xmss_pubkey(state, again) == key
    assert state.builders[again].withdrawable_epoch == spec.FAR_FUTURE_EPOCH
