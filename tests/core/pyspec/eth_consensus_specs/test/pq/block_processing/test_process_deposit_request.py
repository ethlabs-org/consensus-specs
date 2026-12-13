from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.deposit_requests import (
    assert_process_deposit_request,
    run_deposit_request_processing,
)
from eth_consensus_specs.test.helpers.deposits import prepare_deposit_request
from eth_consensus_specs.test.helpers.keys import get_vrf_root, pubkeys, xmss_pubkeys

WITHDRAWAL_CREDENTIALS = b"\x02" + b"\x00" * 11 + b"\x22" * 20
OTHER_WITHDRAWAL_CREDENTIALS = b"\x02" + b"\x00" * 11 + b"\x33" * 20


def prepare_xmss_deposit_request(spec, key_index, withdrawal_credentials=None, vrf_root=None):
    """
    A deposit request for a new validator named by ``XMSS_DEPOSIT_PREFIX`` and
    the XMSS public key at ``key_index``, with its VRF root in the first 32
    bytes of the signature field.
    """
    if withdrawal_credentials is None:
        withdrawal_credentials = WITHDRAWAL_CREDENTIALS
    if vrf_root is None:
        vrf_root = get_vrf_root(key_index)
    return spec.DepositRequest(
        pubkey=spec.XMSS_DEPOSIT_PREFIX + xmss_pubkeys[key_index],
        withdrawal_credentials=withdrawal_credentials,
        amount=spec.MIN_ACTIVATION_BALANCE,
        signature=vrf_root + b"\x00" * 60,
        index=0,
    )


def preregister(spec, state, pubkey, vrf_root):
    state.validator_preregistrations.append(
        spec.ValidatorPreregistration(
            pubkey=pubkey,
            withdrawal_credentials=WITHDRAWAL_CREDENTIALS,
            vrf_root=vrf_root,
            expiry_epoch=spec.get_current_epoch(state) + spec.PREREGISTRATION_EXPIRY_EPOCHS,
        )
    )


@with_phases([PQ])
@spec_state_test
def test_xmss_deposit_request_without_preregistration(spec, state):
    deposit_request = prepare_xmss_deposit_request(spec, len(state.validators))

    pre_state = state.copy()
    yield from run_deposit_request_processing(spec, state, deposit_request)
    assert_process_deposit_request(spec, state, pre_state, deposit_request=deposit_request)


@with_phases([PQ])
@spec_state_test
def test_xmss_deposit_request_matching_preregistration(spec, state):
    """
    A deposit that matches the preregistration of its key is queued and
    consumes the preregistration.
    """
    key_index = len(state.validators)
    preregister(spec, state, xmss_pubkeys[key_index], get_vrf_root(key_index))
    preregister(spec, state, xmss_pubkeys[key_index + 1], get_vrf_root(key_index + 1))
    other_preregistration = state.validator_preregistrations[1]
    deposit_request = prepare_xmss_deposit_request(spec, key_index)

    pre_state = state.copy()
    yield from run_deposit_request_processing(spec, state, deposit_request)
    assert_process_deposit_request(spec, state, pre_state, deposit_request=deposit_request)

    assert list(state.validator_preregistrations) == [other_preregistration]


@with_phases([PQ])
@spec_state_test
def test_xmss_deposit_request_mismatched_withdrawal_credentials(spec, state):
    key_index = len(state.validators)
    preregister(spec, state, xmss_pubkeys[key_index], get_vrf_root(key_index))
    deposit_request = prepare_xmss_deposit_request(
        spec, key_index, withdrawal_credentials=OTHER_WITHDRAWAL_CREDENTIALS
    )

    pre_state = state.copy()
    yield from run_deposit_request_processing(spec, state, deposit_request)
    assert_process_deposit_request(spec, state, pre_state, state_unchanged=True)


@with_phases([PQ])
@spec_state_test
def test_xmss_deposit_request_mismatched_vrf_root(spec, state):
    key_index = len(state.validators)
    preregister(spec, state, xmss_pubkeys[key_index], get_vrf_root(key_index))
    deposit_request = prepare_xmss_deposit_request(spec, key_index, vrf_root=b"\x44" * 36)

    pre_state = state.copy()
    yield from run_deposit_request_processing(spec, state, deposit_request)
    assert_process_deposit_request(spec, state, pre_state, state_unchanged=True)


@with_phases([PQ])
@spec_state_test
def test_bls_deposit_request_ignores_preregistration(spec, state):
    """
    A deposit named by a BLS public key is not checked against a
    preregistration, even one of the last 32 bytes of its public key.
    """
    validator_index = len(state.validators)
    deposit_request = prepare_deposit_request(
        spec,
        validator_index,
        spec.MIN_ACTIVATION_BALANCE,
        withdrawal_credentials=OTHER_WITHDRAWAL_CREDENTIALS,
    )
    deposit_request.pubkey = pubkeys[validator_index]
    preregister(spec, state, spec.XMSSPubkey(deposit_request.pubkey[12:]), b"\x44" * 36)

    pre_state = state.copy()
    yield from run_deposit_request_processing(spec, state, deposit_request)
    assert_process_deposit_request(spec, state, pre_state, deposit_request=deposit_request)

    assert state.validator_preregistrations == pre_state.validator_preregistrations


ZERO_WITHDRAWAL_CREDENTIALS = b"\x00" * 32
ETH1_WITHDRAWAL_CREDENTIALS = b"\x01" + b"\x00" * 11 + b"\x59" * 20


def record_legacy_pubkeys(spec, state, indices):
    """
    Record ``pubkeys[i]`` as the BLS public key of validator ``i``, as if it
    had registered its current key at the upgrade.
    """
    entries = list(state.legacy_pubkey_entries) + [
        spec.LegacyPubkeyEntry(
            pubkey=spec.compute_legacy_xmss_pubkey(pubkeys[index]),
            validator_index=index,
        )
        for index in indices
    ]
    state.legacy_pubkey_entries = spec.LegacyPubkeyEntries(
        data=sorted(entries, key=lambda entry: bytes(entry.pubkey))
    )


def prepare_bls_named_deposit_request(spec, key_index, withdrawal_credentials, amount=None):
    return spec.DepositRequest(
        pubkey=pubkeys[key_index],
        withdrawal_credentials=withdrawal_credentials,
        amount=spec.EFFECTIVE_BALANCE_INCREMENT if amount is None else amount,
        signature=b"\x00" * 96,
        index=0,
    )


def run_bls_named_top_up(spec, state, key_index, withdrawal_credentials):
    deposit_request = prepare_bls_named_deposit_request(spec, key_index, withdrawal_credentials)
    yield from run_deposit_request_processing(spec, state, deposit_request)
    deposit = state.pending_deposits[-1]
    assert deposit.withdrawal_credentials == withdrawal_credentials
    assert deposit.amount == deposit_request.amount
    return deposit


@with_phases([PQ])
@spec_state_test
def test_bls_named_top_up_of_registered_validator_zero_credentials(spec, state):
    """
    A top-up that names a registered validator by its BLS public key, with
    all-zero withdrawal credentials, is queued under the validator's current
    key, so it tops up that validator.
    """
    record_legacy_pubkeys(spec, state, range(len(state.validators)))
    index = 3

    deposit = yield from run_bls_named_top_up(spec, state, index, ZERO_WITHDRAWAL_CREDENTIALS)

    assert deposit.pubkey == spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey


@with_phases([PQ])
@spec_state_test
def test_bls_named_top_up_of_registered_validator_eth1_credentials(spec, state):
    """
    With execution credentials the top-up is also queued under the validator's
    current key, instead of creating an exited validator under the derived key.
    """
    record_legacy_pubkeys(spec, state, range(len(state.validators)))
    index = 5

    deposit = yield from run_bls_named_top_up(spec, state, index, ETH1_WITHDRAWAL_CREDENTIALS)

    assert deposit.pubkey == spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey


@with_phases([PQ])
@spec_state_test
def test_bls_named_top_up_of_unregistered_validator(spec, state):
    """
    A validator that kept its derived key has no entry, so a top-up naming it
    by its BLS public key is queued under that public key, as before.
    """
    index = 2
    record_legacy_pubkeys(spec, state, [i for i in range(len(state.validators)) if i != index])
    state.validators[index].pubkey = spec.compute_legacy_xmss_pubkey(pubkeys[index])

    deposit = yield from run_bls_named_top_up(spec, state, index, ZERO_WITHDRAWAL_CREDENTIALS)

    assert deposit.pubkey == pubkeys[index]


@with_phases([PQ])
@spec_state_test
def test_bls_named_deposit_for_unknown_key(spec, state):
    """
    A deposit naming a BLS public key that no validator registered from is
    queued under that public key, as before.
    """
    record_legacy_pubkeys(spec, state, range(len(state.validators)))
    key_index = len(state.validators)

    deposit = yield from run_bls_named_top_up(spec, state, key_index, ETH1_WITHDRAWAL_CREDENTIALS)

    assert deposit.pubkey == pubkeys[key_index]


@with_phases([PQ])
@spec_state_test
def test_bls_named_top_up_ignores_preregistration_of_derived_key(spec, state):
    """
    A preregistration of a registered validator's derived key does not stop a
    top-up that names the validator by its BLS public key, and is not consumed.
    """
    record_legacy_pubkeys(spec, state, range(len(state.validators)))
    index = 4
    preregistration = spec.ValidatorPreregistration(
        pubkey=spec.compute_legacy_xmss_pubkey(pubkeys[index]),
        withdrawal_credentials=OTHER_WITHDRAWAL_CREDENTIALS,
        vrf_root=b"\x44" * 36,
        expiry_epoch=spec.get_current_epoch(state) + spec.PREREGISTRATION_EXPIRY_EPOCHS,
    )
    state.validator_preregistrations.append(preregistration)

    deposit = yield from run_bls_named_top_up(spec, state, index, ETH1_WITHDRAWAL_CREDENTIALS)

    assert deposit.pubkey == spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey
    assert list(state.validator_preregistrations) == [preregistration]


@with_phases([PQ])
@spec_state_test
def test_bls_named_top_up_passes_validator_under_derived_key(spec, state):
    """
    A validator created under a registered validator's derived key does not
    receive top-ups that name the registered validator by its BLS public key.
    """
    record_legacy_pubkeys(spec, state, range(len(state.validators)))
    index = 6
    derived = spec.compute_legacy_xmss_pubkey(pubkeys[index])
    spec.process_deposit_request(
        state,
        spec.DepositRequest(
            pubkey=spec.XMSS_DEPOSIT_PREFIX + derived,
            withdrawal_credentials=ETH1_WITHDRAWAL_CREDENTIALS,
            amount=spec.MIN_ACTIVATION_BALANCE,
            signature=b"\x00" * 96,
            index=0,
        ),
    )
    spec.apply_pending_deposit(state, state.pending_deposits[0])
    state.pending_deposits = spec.PendingDeposits()
    assert state.validators[len(state.validators) - 1].pubkey == derived

    deposit = yield from run_bls_named_top_up(spec, state, index, ZERO_WITHDRAWAL_CREDENTIALS)

    assert deposit.pubkey == spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey
