from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.keys import xmss_pubkeys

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
