from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.keys import get_vrf_root, privkeys, pubkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.preregistrations import (
    build_pq_validator_preregistration,
)
from eth_consensus_specs.test.helpers.seats import get_unseated_indices
from eth_consensus_specs.test.helpers.state import next_epoch

ADDRESS = b"\x22" * 20
# A key no validator in the test states holds
FRESH_INDEX = len(privkeys) - 1


def advance_past_fork_lookahead(spec, state):
    """
    Advance to the first epoch whose proposers and PTC were not computed
    before the fork, at which a rejoin is first allowed.
    """
    while spec.get_current_epoch(state) <= spec.config.PQ_FORK_EPOCH + spec.MIN_SEED_LOOKAHEAD:
        next_epoch(spec, state)


def get_unseated_index(spec, state):
    """
    A validator without a seat, as a validator that did not register at the
    fork is never drawn for one.
    """
    return get_unseated_indices(spec, state, spec.get_current_epoch(state))[0]


def exit_as_unregistered(spec, state, index, address=ADDRESS):
    """
    Make the validator at ``index`` look as it does after the fork exited it
    for not registering: keys derived from its BLS public key, exited at the
    fork epoch and withdrawable at the end of the unregistered delay. Return
    its BLS public key.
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


def prepare_rejoin(spec, state):
    """
    Advance past the fork's lookahead and exit an unseated validator as the
    fork would. Return its index and BLS public key.
    """
    advance_past_fork_lookahead(spec, state)
    index = get_unseated_index(spec, state)
    return index, exit_as_unregistered(spec, state, index)


def prepare_request(spec, bls_pubkey, key_index=FRESH_INDEX, source_address=ADDRESS, pubkey=None):
    if pubkey is None:
        pubkey = xmss_pubkeys[key_index]
    return spec.ValidatorPQRegistrationRequest(
        source_address=source_address,
        validator_pubkey=bls_pubkey,
        pq_data=pubkey + get_vrf_root(key_index),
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
    index, bls_pubkey = prepare_rejoin(spec, state)
    pre_balance = state.balances[index]
    pre_effective_balance = state.validators[index].effective_balance
    current_epoch = spec.get_current_epoch(state)
    assert current_epoch > spec.config.PQ_FORK_EPOCH

    yield from run_registration_processing(spec, state, prepare_request(spec, bls_pubkey))

    validator = state.validators[index]
    assert validator.pubkey == xmss_pubkeys[FRESH_INDEX]
    assert validator.vrf_root == get_vrf_root(FRESH_INDEX)
    # Pending activation, eligible from the next epoch
    assert validator.activation_eligibility_epoch == current_epoch + 1
    assert validator.activation_epoch == spec.FAR_FUTURE_EPOCH
    assert validator.exit_epoch == spec.FAR_FUTURE_EPOCH
    assert validator.withdrawable_epoch == spec.FAR_FUTURE_EPOCH
    assert state.balances[index] == pre_balance
    assert validator.effective_balance == pre_effective_balance
    assert not spec.is_active_validator(validator, current_epoch + 1 + spec.MAX_SEED_LOOKAHEAD)


@with_phases([PQ])
@spec_state_test
def test_rejoin_renames_pending_deposits(spec, state):
    index, bls_pubkey = prepare_rejoin(spec, state)
    legacy_pubkey = state.validators[index].pubkey
    amount = spec.Gwei(10 * 10**9)
    for deposit_pubkey in (spec.XMSS_DEPOSIT_PREFIX + legacy_pubkey, bls_pubkey):
        state.pending_deposits.append(
            spec.PendingDeposit(
                pubkey=deposit_pubkey,
                withdrawal_credentials=state.validators[index].withdrawal_credentials,
                amount=amount,
                signature=spec.Bytes96(),
                slot=state.slot,
            )
        )
    pre_validator_count = len(state.validators)

    yield from run_registration_processing(spec, state, prepare_request(spec, bls_pubkey))

    new_pubkey = spec.XMSS_DEPOSIT_PREFIX + xmss_pubkeys[FRESH_INDEX]
    assert [deposit.pubkey for deposit in state.pending_deposits[-2:]] == [new_pubkey] * 2
    # Each tops up the validator rather than creating another one
    balance = state.balances[index]
    for deposit in list(state.pending_deposits[-2:]):
        spec.apply_pending_deposit(state, deposit)
    assert len(state.validators) == pre_validator_count
    assert state.balances[index] == balance + 2 * amount


@with_phases([PQ])
@spec_state_test
def test_rejoin_last_epoch_before_withdrawable(spec, state):
    index, bls_pubkey = prepare_rejoin(spec, state)
    current_epoch = spec.get_current_epoch(state)
    withdrawable_epoch = state.validators[index].withdrawable_epoch
    state.slot = spec.compute_start_slot_at_epoch(withdrawable_epoch - 1)
    assert spec.get_current_epoch(state) == withdrawable_epoch - 1 > current_epoch

    yield from run_registration_processing(spec, state, prepare_request(spec, bls_pubkey))

    assert state.validators[index].exit_epoch == spec.FAR_FUTURE_EPOCH


@with_phases([PQ])
@spec_state_test
def test_rejoin_withdrawable_ignored(spec, state):
    index, bls_pubkey = prepare_rejoin(spec, state)
    state.slot = spec.compute_start_slot_at_epoch(state.validators[index].withdrawable_epoch)

    yield from run_registration_processing(
        spec, state, prepare_request(spec, bls_pubkey), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_rejoin_during_fork_lookahead_ignored(spec, state):
    # The proposer lookahead and PTC window computed before the fork still
    # cover the epoch
    while spec.get_current_epoch(state) < spec.config.PQ_FORK_EPOCH + spec.MIN_SEED_LOOKAHEAD:
        next_epoch(spec, state)
    index = get_unseated_index(spec, state)
    bls_pubkey = exit_as_unregistered(spec, state, index)

    yield from run_registration_processing(
        spec, state, prepare_request(spec, bls_pubkey), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_rejoin_wrong_source_address_ignored(spec, state):
    _, bls_pubkey = prepare_rejoin(spec, state)

    yield from run_registration_processing(
        spec, state, prepare_request(spec, bls_pubkey, source_address=b"\x33" * 20), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_rejoin_eth1_credentials_switched_to_compounding(spec, state):
    index, bls_pubkey = prepare_rejoin(spec, state)
    state.validators[index].withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    state.validators[index].effective_balance = spec.MIN_ACTIVATION_BALANCE
    excess = spec.Gwei(3 * 10**9)
    state.balances[index] = spec.MIN_ACTIVATION_BALANCE + excess
    pre_pending = len(state.pending_deposits)

    yield from run_registration_processing(spec, state, prepare_request(spec, bls_pubkey))

    validator = state.validators[index]
    assert validator.withdrawal_credentials == (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    assert validator.pubkey == xmss_pubkeys[FRESH_INDEX]
    assert validator.exit_epoch == spec.FAR_FUTURE_EPOCH
    # The excess over the minimum is queued as a deposit for the new key
    assert state.balances[index] == spec.MIN_ACTIVATION_BALANCE
    assert len(state.pending_deposits) == pre_pending + 1
    deposit = state.pending_deposits[-1]
    assert deposit.pubkey == spec.XMSS_DEPOSIT_PREFIX + xmss_pubkeys[FRESH_INDEX]
    assert deposit.amount == excess


@with_phases([PQ])
@spec_state_test
def test_rejoin_bls_credentials_ignored(spec, state):
    index, bls_pubkey = prepare_rejoin(spec, state)
    state.validators[index].withdrawal_credentials = (
        spec.BLS_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )

    yield from run_registration_processing(
        spec, state, prepare_request(spec, bls_pubkey), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_rejoin_slashed_ignored(spec, state):
    index, bls_pubkey = prepare_rejoin(spec, state)
    state.validators[index].slashed = True

    yield from run_registration_processing(
        spec, state, prepare_request(spec, bls_pubkey), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_rejoin_exiting_before_fork_ignored(spec, state):
    # A validator that was already exiting at the fork, by a voluntary exit, an
    # EL exit, an ejection or as a consolidation source, becomes withdrawable
    # at least an epoch before the validators the fork exits
    index, bls_pubkey = prepare_rejoin(spec, state)
    state.validators[index].withdrawable_epoch -= 1

    yield from run_registration_processing(
        spec, state, prepare_request(spec, bls_pubkey), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_rejoin_pending_activation_at_fork_ignored(spec, state):
    # Due to be activated after the fork epoch, so not active at the fork
    index, bls_pubkey = prepare_rejoin(spec, state)
    state.validators[index].activation_epoch = spec.config.PQ_FORK_EPOCH + 1
    assert state.validators[index].activation_epoch <= spec.get_current_epoch(state)

    yield from run_registration_processing(
        spec, state, prepare_request(spec, bls_pubkey), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_rejoin_never_active_ignored(spec, state):
    # A legacy deposit's validator is exited at once and was never active
    index, bls_pubkey = prepare_rejoin(spec, state)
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
    advance_past_fork_lookahead(spec, state)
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
    index, bls_pubkey = prepare_rejoin(spec, state)
    spec.process_validator_pq_registration_request(state, prepare_request(spec, bls_pubkey))
    assert state.validators[index].pubkey == xmss_pubkeys[FRESH_INDEX]

    yield from run_registration_processing(
        spec, state, prepare_request(spec, bls_pubkey, key_index=FRESH_INDEX - 1), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_rejoin_key_of_validator_ignored(spec, state):
    _, bls_pubkey = prepare_rejoin(spec, state)

    yield from run_registration_processing(
        spec, state, prepare_request(spec, bls_pubkey, key_index=0), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_rejoin_key_of_exited_validator_ignored(spec, state):
    index, bls_pubkey = prepare_rejoin(spec, state)
    other = next(i for i in range(len(state.validators)) if i != index)
    state.validators[other].exit_epoch = spec.get_current_epoch(state)
    state.validators[other].withdrawable_epoch = spec.get_current_epoch(state)

    yield from run_registration_processing(
        spec, state, prepare_request(spec, bls_pubkey, key_index=other), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_rejoin_preregistered_key_ignored(spec, state):
    _, bls_pubkey = prepare_rejoin(spec, state)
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
    index, bls_pubkey = prepare_rejoin(spec, state)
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
def test_rejoin_key_of_pending_legacy_deposit_ignored(spec, state):
    # A legacy deposit names a BLS public key; its validator would take the key
    # derived from it
    index, bls_pubkey = prepare_rejoin(spec, state)
    deposit_bls_pubkey = pubkeys[FRESH_INDEX]
    state.pending_deposits.append(
        spec.PendingDeposit(
            pubkey=deposit_bls_pubkey,
            withdrawal_credentials=state.validators[index].withdrawal_credentials,
            amount=spec.MIN_ACTIVATION_BALANCE,
            signature=spec.Bytes96(),
            slot=state.slot,
        )
    )
    request = prepare_request(
        spec, bls_pubkey, pubkey=spec.compute_legacy_xmss_pubkey(deposit_bls_pubkey)
    )

    yield from run_registration_processing(spec, state, request, valid=False)
