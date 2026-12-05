from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.keys import get_vrf_root, privkeys, pubkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.preregistrations import (
    build_pq_validator_preregistration,
)
from eth_consensus_specs.test.helpers.seats import get_unseated_indices

ADDRESS = b"\x22" * 20
# A key no validator in the test states holds
FRESH_INDEX = len(privkeys) - 1


def exit_as_unregistered(spec, state, index, address=ADDRESS):
    """
    Make the validator at ``index`` look as it does after the fork when it did
    not register: keys derived from its BLS public key, exited at the fork
    epoch and withdrawable after the unregistered delay. Return its BLS public
    key.
    """
    bls_pubkey = pubkeys[index]
    validator = state.validators[index]
    validator.pubkey = spec.compute_legacy_xmss_pubkey(bls_pubkey)
    validator.vrf_root = spec.compute_legacy_vrf_root(bls_pubkey)
    validator.withdrawal_credentials = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + address
    validator.exit_epoch = spec.config.PQ_FORK_EPOCH
    validator.withdrawable_epoch = (
        spec.config.PQ_FORK_EPOCH + spec.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    return bls_pubkey


def get_unseated_index(spec, state):
    """
    A validator without a seat, as a validator that did not register at the
    fork is never drawn for one.
    """
    return get_unseated_indices(spec, state, spec.get_current_epoch(state))[0]


def prepare_request(spec, bls_pubkey, key_index=FRESH_INDEX, source_address=ADDRESS):
    return spec.ValidatorPQRegistrationRequest(
        source_address=source_address,
        validator_pubkey=bls_pubkey,
        pq_data=xmss_pubkeys[key_index] + get_vrf_root(key_index),
    )


def run_registration_processing(spec, state, request, valid=True):
    """
    Run ``process_validator_pq_registration_request``, yielding:
      - pre-state ('pre')
      - validator_pq_registration_request ('validator_pq_registration_request')
      - post-state ('post').

    If ``valid`` is False, expect the request to be ignored without changing
    the state.
    """
    pre_state = state.copy()

    yield "pre", state
    yield "validator_pq_registration_request", request

    spec.process_validator_pq_registration_request(state, request)

    yield "post", state

    if not valid:
        assert state == pre_state


@with_phases([PQ])
@spec_state_test
def test_rejoin(spec, state):
    index = get_unseated_index(spec, state)
    bls_pubkey = exit_as_unregistered(spec, state, index)
    pre_balance = state.balances[index]
    pre_effective_balance = state.validators[index].effective_balance
    current_epoch = spec.get_current_epoch(state)
    activation_epoch = spec.compute_activation_exit_epoch(current_epoch)
    pre_seat_weight = spec.get_total_seat_weight(state, activation_epoch)

    yield from run_registration_processing(spec, state, prepare_request(spec, bls_pubkey))

    validator = state.validators[index]
    assert validator.pubkey == xmss_pubkeys[FRESH_INDEX]
    assert validator.vrf_root == get_vrf_root(FRESH_INDEX)
    assert validator.activation_epoch == activation_epoch
    assert validator.exit_epoch == spec.FAR_FUTURE_EPOCH
    assert validator.withdrawable_epoch == spec.FAR_FUTURE_EPOCH
    assert state.balances[index] == pre_balance
    assert validator.effective_balance == pre_effective_balance
    # Active from the epoch at which an activation would take effect, not before
    assert not spec.is_active_validator(validator, spec.Epoch(activation_epoch - 1))
    assert spec.is_active_validator(validator, activation_epoch)
    # It holds no seat, so no quorum weight changes
    assert spec.get_total_seat_weight(state, activation_epoch) == pre_seat_weight


@with_phases([PQ])
@spec_state_test
def test_rejoin_last_epoch_before_withdrawable(spec, state):
    index = get_unseated_index(spec, state)
    bls_pubkey = exit_as_unregistered(spec, state, index)
    state.validators[index].withdrawable_epoch = spec.get_current_epoch(state) + 1

    yield from run_registration_processing(spec, state, prepare_request(spec, bls_pubkey))

    assert state.validators[index].exit_epoch == spec.FAR_FUTURE_EPOCH


@with_phases([PQ])
@spec_state_test
def test_rejoin_withdrawable_ignored(spec, state):
    index = get_unseated_index(spec, state)
    bls_pubkey = exit_as_unregistered(spec, state, index)
    state.validators[index].withdrawable_epoch = spec.get_current_epoch(state)

    yield from run_registration_processing(
        spec, state, prepare_request(spec, bls_pubkey), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_rejoin_wrong_source_address_ignored(spec, state):
    index = get_unseated_index(spec, state)
    bls_pubkey = exit_as_unregistered(spec, state, index)

    yield from run_registration_processing(
        spec, state, prepare_request(spec, bls_pubkey, source_address=b"\x33" * 20), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_rejoin_eth1_credentials_ignored(spec, state):
    index = get_unseated_index(spec, state)
    bls_pubkey = exit_as_unregistered(spec, state, index)
    state.validators[index].withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )

    yield from run_registration_processing(
        spec, state, prepare_request(spec, bls_pubkey), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_rejoin_slashed_ignored(spec, state):
    index = get_unseated_index(spec, state)
    bls_pubkey = exit_as_unregistered(spec, state, index)
    state.validators[index].slashed = True

    yield from run_registration_processing(
        spec, state, prepare_request(spec, bls_pubkey), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_rejoin_exited_after_fork_ignored(spec, state):
    # A validator that did not register but exited at a later epoch, such as
    # one created by a legacy deposit after the fork, cannot rejoin
    index = get_unseated_index(spec, state)
    bls_pubkey = exit_as_unregistered(spec, state, index)
    state.validators[index].exit_epoch = spec.config.PQ_FORK_EPOCH + 1

    yield from run_registration_processing(
        spec, state, prepare_request(spec, bls_pubkey), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_rejoin_never_active_ignored(spec, state):
    # A legacy deposit's validator is exited at once and was never active
    index = get_unseated_index(spec, state)
    bls_pubkey = exit_as_unregistered(spec, state, index)
    state.validators[index].activation_eligibility_epoch = spec.FAR_FUTURE_EPOCH
    state.validators[index].activation_epoch = spec.FAR_FUTURE_EPOCH

    yield from run_registration_processing(
        spec, state, prepare_request(spec, bls_pubkey), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_registered_validator_ignored(spec, state):
    # The request names the BLS public key of a validator that registered
    # before the fork, whose XMSS key is not derived from it
    index = get_unseated_index(spec, state)
    state.validators[index].withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )

    yield from run_registration_processing(
        spec, state, prepare_request(spec, pubkeys[index]), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_rejoin_twice_ignored(spec, state):
    index = get_unseated_index(spec, state)
    bls_pubkey = exit_as_unregistered(spec, state, index)
    spec.process_validator_pq_registration_request(state, prepare_request(spec, bls_pubkey))
    assert state.validators[index].pubkey == xmss_pubkeys[FRESH_INDEX]

    yield from run_registration_processing(
        spec, state, prepare_request(spec, bls_pubkey, key_index=FRESH_INDEX - 1), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_rejoin_key_of_validator_ignored(spec, state):
    index = get_unseated_index(spec, state)
    bls_pubkey = exit_as_unregistered(spec, state, index)

    yield from run_registration_processing(
        spec, state, prepare_request(spec, bls_pubkey, key_index=0), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_rejoin_preregistered_key_ignored(spec, state):
    index = get_unseated_index(spec, state)
    bls_pubkey = exit_as_unregistered(spec, state, index)
    state.validator_preregistrations.append(
        build_pq_validator_preregistration(
            spec, FRESH_INDEX, spec.get_current_epoch(state) + spec.PREREGISTRATION_EXPIRY_EPOCHS
        )
    )

    yield from run_registration_processing(
        spec, state, prepare_request(spec, bls_pubkey), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_rejoin_key_of_pending_deposit_ignored(spec, state):
    index = get_unseated_index(spec, state)
    bls_pubkey = exit_as_unregistered(spec, state, index)
    state.pending_deposits.append(
        spec.PendingDeposit(
            pubkey=spec.XMSS_DEPOSIT_PREFIX + xmss_pubkeys[FRESH_INDEX],
            withdrawal_credentials=state.validators[index].withdrawal_credentials,
            amount=spec.MIN_ACTIVATION_BALANCE,
            signature=get_vrf_root(FRESH_INDEX) + b"\x00" * 64,
            slot=state.slot,
        )
    )

    yield from run_registration_processing(
        spec, state, prepare_request(spec, bls_pubkey), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_rejoin_pending_consolidation_source_ignored(spec, state):
    index = get_unseated_index(spec, state)
    bls_pubkey = exit_as_unregistered(spec, state, index)
    state.pending_consolidations.append(
        spec.PendingConsolidation(source_index=index, target_index=0)
    )

    yield from run_registration_processing(
        spec, state, prepare_request(spec, bls_pubkey), valid=False
    )
