from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.deposits import prepare_pending_deposit
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.keys import get_vrf_root, pubkeys, xmss_pubkeys


def run_process_pending_deposits(spec, state):
    yield from run_epoch_processing_with(spec, state, "process_pending_deposits")


@with_phases([PQ])
@spec_state_test
def test_new_validator_deposit_exited_at_once(spec, state):
    """
    A pending deposit that creates a validator named by a BLS public key after
    the fork creates one that is exited at once, so the validator sweep refunds
    it. It has no XMSS key.
    """
    index = len(state.validators)
    amount = spec.MIN_ACTIVATION_BALANCE
    deposit = prepare_pending_deposit(spec, index, amount, signed=True)
    state.pending_deposits.append(deposit)

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 1
    validator = state.validators[index]
    assert validator.pubkey == pubkeys[index]
    assert validator.withdrawal_credentials == deposit.withdrawal_credentials
    # It has no XMSS key, so it is exited at once and the validator sweep
    # refunds it, and it consumes no exit churn
    current_epoch = spec.get_current_epoch(state)
    assert validator.activation_epoch == spec.FAR_FUTURE_EPOCH
    assert validator.exit_epoch == current_epoch
    assert validator.withdrawable_epoch == (
        current_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    assert spec.get_validator_xmss_pubkey(state, index) == spec.XMSSPubkey()
    assert state.balances[index] == amount
    assert len(state.pending_deposits) == 0


@with_phases([PQ])
@spec_state_test
def test_new_validator_deposit_consumes_churn(spec, state):
    """
    A deposit for a new validator is still charged to the deposit churn, so one
    above it waits.
    """
    pre_validator_count = len(state.validators)
    churn = spec.get_activation_churn_limit(state)
    deposit = prepare_pending_deposit(
        spec, pre_validator_count, churn + spec.EFFECTIVE_BALANCE_INCREMENT, signed=True
    )
    state.pending_deposits.append(deposit)
    state.deposit_balance_to_consume = 0

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == pre_validator_count
    assert len(state.pending_deposits) == 1
    assert state.pending_deposits[0] == deposit
    assert state.deposit_balance_to_consume == churn


@with_phases([PQ])
@spec_state_test
def test_top_up_deposit_names_bls_pubkey(spec, state):
    validator_index = 0
    pre_validator_count = len(state.validators)
    pre_balance = state.balances[validator_index]
    amount = spec.EFFECTIVE_BALANCE_INCREMENT
    deposit = prepare_pending_deposit(spec, validator_index, amount)
    assert deposit.pubkey == state.validators[validator_index].pubkey
    state.pending_deposits.append(deposit)

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == pre_validator_count
    assert state.balances[validator_index] == pre_balance + amount
    assert len(state.pending_deposits) == 0


@with_phases([PQ])
@spec_state_test
def test_top_up_exited_validator_postponed(spec, state):
    """
    A top-up for a validator that the fork exited is postponed until the
    validator is withdrawable.
    """
    validator_index = 0
    validator = state.validators[validator_index]
    validator.exit_epoch = spec.get_current_epoch(state)
    validator.withdrawable_epoch = (
        spec.get_current_epoch(state) + spec.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    pre_balance = state.balances[validator_index]
    deposit = prepare_pending_deposit(spec, validator_index, spec.EFFECTIVE_BALANCE_INCREMENT)
    state.pending_deposits.append(deposit)

    yield from run_process_pending_deposits(spec, state)

    assert state.balances[validator_index] == pre_balance
    assert len(state.pending_deposits) == 1
    assert state.pending_deposits[0] == deposit


@with_phases([PQ])
@spec_state_test
def test_top_up_withdrawable_validator_applied_without_churn(spec, state):
    """
    Once the exited validator is withdrawable, its top-up is applied without
    consuming churn, so the validator sweep withdraws it.
    """
    validator_index = 0
    validator = state.validators[validator_index]
    validator.exit_epoch = spec.get_current_epoch(state)
    validator.withdrawable_epoch = spec.get_current_epoch(state)
    pre_balance = state.balances[validator_index]
    churn = spec.get_activation_churn_limit(state)
    amount = churn + spec.EFFECTIVE_BALANCE_INCREMENT
    state.pending_deposits.append(prepare_pending_deposit(spec, validator_index, amount))
    state.deposit_balance_to_consume = 0

    yield from run_process_pending_deposits(spec, state)

    assert state.balances[validator_index] == pre_balance + amount
    assert len(state.pending_deposits) == 0
    assert state.deposit_balance_to_consume == 0


# Deposits for new validators named by XMSS public keys

ADDRESS = b"\x22" * 20


def prepare_xmss_deposit(spec, state, key_index, eth, compounding=True):
    """
    A pending deposit for a new validator named by ``XMSS_DEPOSIT_PREFIX`` and
    the XMSS public key at ``key_index``, with its VRF root in the first 32
    bytes of the signature field.
    """
    prefix = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX if compounding else spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX
    )
    return spec.PendingDeposit(
        pubkey=spec.BLSPubkey(spec.XMSS_DEPOSIT_PREFIX + xmss_pubkeys[key_index]),
        withdrawal_credentials=prefix + b"\x00" * 11 + ADDRESS,
        amount=eth * spec.EFFECTIVE_BALANCE_INCREMENT,
        signature=spec.BLSSignature(get_vrf_root(key_index) + b"\x00" * 64),
        slot=spec.GENESIS_SLOT,
    )


@with_phases([PQ])
@spec_state_test
def test_xmss_deposit_registers_key_and_is_activated(spec, state):
    """
    A deposit for a new validator named by an XMSS public key that is not
    registered creates a validator that registers the key and VRF root, is not
    exited, and is then activated by the activation queue once its eligibility
    epoch is finalized, as before the upgrade.
    """
    index = len(state.validators)
    state.pending_deposits.append(prepare_xmss_deposit(spec, state, index, 32))
    pre_registrations = len(state.validator_pq_registrations)

    yield from run_process_pending_deposits(spec, state)

    validator = state.validators[index]
    assert validator.exit_epoch == spec.FAR_FUTURE_EPOCH
    assert validator.activation_epoch == spec.FAR_FUTURE_EPOCH
    assert len(state.validator_pq_registrations) == pre_registrations + 1
    assert spec.get_validator_xmss_pubkey(state, index) == xmss_pubkeys[index]
    assert spec.get_validator_vrf_root(state, index) == get_vrf_root(index)

    # The activation queue marks it eligible, and activates it once that epoch
    # is finalized
    spec.process_effective_balance_updates(state)
    spec.process_registry_updates(state)
    eligibility_epoch = validator.activation_eligibility_epoch
    assert eligibility_epoch == spec.get_current_epoch(state) + 1
    state.finalized_checkpoint.epoch = eligibility_epoch
    spec.process_registry_updates(state)
    assert validator.activation_epoch == spec.compute_activation_exit_epoch(
        spec.get_current_epoch(state)
    )


@with_phases([PQ])
@spec_state_test
def test_xmss_deposit_registered_key_exited(spec, state):
    """
    A deposit naming an XMSS public key that a validator already registered
    creates a validator with no key, which is exited at once.
    """
    index = len(state.validators)
    # The XMSS public key that validator 0 registered
    state.pending_deposits.append(prepare_xmss_deposit(spec, state, 0, 32))
    pre_registrations = len(state.validator_pq_registrations)

    yield from run_process_pending_deposits(spec, state)

    assert state.validators[index].exit_epoch == spec.get_current_epoch(state)
    assert len(state.validator_pq_registrations) == pre_registrations
    assert spec.get_validator_xmss_pubkey(state, index) == spec.XMSSPubkey()


@with_phases([PQ])
@spec_state_test
def test_xmss_deposit_top_up(spec, state):
    """
    A second deposit for the same XMSS public key tops up the validator the
    first created, which keeps its registration.
    """
    index = len(state.validators)
    state.pending_deposits.append(prepare_xmss_deposit(spec, state, index, 32))
    state.pending_deposits.append(prepare_xmss_deposit(spec, state, index, 1))

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 1
    assert state.balances[index] == 33 * spec.EFFECTIVE_BALANCE_INCREMENT
    assert state.validators[index].exit_epoch == spec.FAR_FUTURE_EPOCH
    assert spec.get_validator_xmss_pubkey(state, index) == xmss_pubkeys[index]
