"""
V-early recovery (draft, local): a frozen validator registers after the Izar
upgrade, a later fork restores it under its XMSS key, its queued top-up is
credited once, and it votes with a real XMSS signature while the chain keeps
finalizing. The recovery fork is drafted here, in the test, as
``upgrade_to_recovery`` and a ``process_epoch`` with pending deposits back on;
it runs on the serialized state of the first fork.
"""

from eth_consensus_specs.test.context import (
    get_copy_of_spec,
    spec_test,
    with_custom_state,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import (
    get_valid_attestation,
    next_epoch_with_attestations,
    sign_indexed_attestation,
)
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR, MINIMAL
from eth_consensus_specs.test.helpers.keys import get_vrf_root, pubkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.registrations import (
    get_registration_pq_data,
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.izar.test_v_early import (
    FORK_EPOCH,
    activation_threshold,
    get_izar_spec,
    upgrade,
    v_early_balances,
)

RECOVERY_EPOCH = FORK_EPOCH + 6
RECOVERY_FORK_VERSION = bytes.fromhex("0a000000")


def get_recovery_spec(izar_spec):
    """
    The recovery fork's epoch processing: the first fork's, with pending
    deposits processed again.
    """
    spec = get_copy_of_spec(izar_spec)

    def process_epoch(state):
        spec.process_justification_and_finalization(state)
        spec.process_inactivity_updates(state)
        spec.process_rewards_and_penalties(state)
        spec.process_registry_updates(state)
        spec.process_slashings(state)
        # [New in recovery] deposits are processed again
        spec.process_pending_deposits(state)
        spec.process_pending_consolidations(state)
        spec.process_builder_pending_payments(state)
        spec.process_effective_balance_updates(state)
        spec.process_slashings_reset(state)
        spec.process_randao_mixes_reset(state)
        spec.process_historical_summaries_update(state)
        spec.process_participation_flag_updates(state)
        spec.process_proposer_lookahead(state)
        spec.process_ptc_window(state)
        spec.process_preregistration_expiry(state)

    spec.process_epoch = process_epoch
    return spec


def upgrade_to_recovery(spec, state):
    """
    Restore every frozen validator with a finalized registration for itself
    under its XMSS key, active from this epoch; make every other frozen
    validator withdrawable; rekey deposits queued under a restored validator's
    derived key.
    """
    epoch = spec.get_current_epoch(state)
    finalized_slot = spec.compute_start_slot_at_epoch(state.finalized_checkpoint.epoch)
    prefix = bytes(spec.XMSS_DEPOSIT_PREFIX)
    restored = []
    rekey = {}
    for registration in state.validator_pq_registrations:
        index = registration.validator_index
        validator = state.validators[index]
        if (
            registration.slot > finalized_slot
            or registration.target_index != index
            or not spec.is_frozen_validator(validator)
        ):
            continue
        old = prefix + bytes(xmss_pubkey(spec, validator))
        if is_phase0_layout(spec):
            validator.pubkey = spec.Bytes48(prefix + bytes(registration.pq_data[:40]))
            state.vrf_roots[index] = spec.VRFRoot(registration.pq_data[40:])
        else:
            validator.pubkey = spec.XMSSPubkey(registration.pq_data[:40])
            validator.vrf_root = spec.VRFRoot(registration.pq_data[40:])
        validator.exit_epoch = spec.FAR_FUTURE_EPOCH
        if validator.activation_epoch <= state.fork.epoch:
            validator.activation_epoch = epoch
        else:
            validator.activation_epoch = spec.FAR_FUTURE_EPOCH
        rekey[old] = prefix + bytes(registration.pq_data[:40])
        restored.append(index)
    for validator in state.validators:
        if spec.is_frozen_validator(validator):
            validator.withdrawable_epoch = epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    for deposit in state.pending_deposits:
        if bytes(deposit.pubkey) in rekey:
            deposit.pubkey = spec.Bytes48(rekey[bytes(deposit.pubkey)])
    state.fork = spec.Fork(
        previous_version=state.fork.current_version,
        current_version=spec.Version(RECOVERY_FORK_VERSION),
        epoch=epoch,
    )
    lookahead = []
    for i in range(spec.MIN_SEED_LOOKAHEAD + 1):
        lookahead.extend(spec.get_beacon_proposer_indices(state, spec.Epoch(epoch + i)))
    state.proposer_lookahead = spec.ProposerLookahead(data=lookahead)
    for offset in range(spec.SLOTS_PER_EPOCH, len(state.ptc_window)):
        slot = spec.Slot(spec.compute_start_slot_at_epoch(epoch) + offset - spec.SLOTS_PER_EPOCH)
        state.ptc_window[offset] = spec.compute_ptc(state, slot)
    return restored


def is_phase0_layout(spec):
    """True for the phase0-validator option, which keeps the Heze ``Validator``."""
    return "withdrawal_credentials" in spec.Validator.__annotations__


def xmss_pubkey(spec, validator):
    if is_phase0_layout(spec):
        return spec.get_validator_xmss_pubkey(validator)
    return validator.pubkey


def frozen_vote(spec, state, index):
    """A vote of ``index`` signed with the XMSS key its owner registered."""
    attestation = get_valid_attestation(spec, state, signed=False)
    indexed = spec.IndexedAttestation(
        attesting_indices=[index], data=attestation.data, signature=spec.XMSSSignatures()
    )
    sign_indexed_attestation(spec, state, indexed)
    return indexed


def run_epochs(spec, state, count):
    for _ in range(count):
        fill_prev = spec.get_previous_epoch(state) >= FORK_EPOCH
        _, _, state = next_epoch_with_attestations(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=fill_prev
        )
    return state


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=v_early_balances, threshold_fn=activation_threshold)
@spec_test
def test_frozen_validator_returns_and_votes(spec, phases, state):
    izar_spec = get_izar_spec(phases)
    registered = list(range(0, len(state.validators), 2))
    register_xmss_pubkeys(spec, state, registered)
    late = 1
    address = b"\x5a" * 20
    credentials = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + address
    state.validators[late].withdrawal_credentials = credentials
    state = upgrade(spec, izar_spec, state)
    assert izar_spec.is_frozen_validator(state.validators[late])

    # Epoch F: the frozen validator registers its XMSS key and tops up with its BLS key
    izar_spec.process_validator_pq_registration_request(
        state,
        izar_spec.ValidatorPQRegistrationRequest(
            source_address=address,
            validator_pubkey=pubkeys[late],
            pq_data=get_registration_pq_data(xmss_pubkeys[late], get_vrf_root(late)),
            sweep_threshold=0,
        ),
    )
    assert state.validator_pq_registrations[-1].validator_index == late
    top_up = izar_spec.EFFECTIVE_BALANCE_INCREMENT
    izar_spec.process_deposit_request(
        state,
        izar_spec.DepositRequest(
            pubkey=pubkeys[late],
            withdrawal_credentials=credentials,
            amount=top_up,
            signature=izar_spec.Bytes96(),
            index=0,
        ),
    )
    # Under the first fork the registered key is recorded only: its vote does not verify
    assert not izar_spec.is_valid_indexed_attestation(state, frozen_vote(izar_spec, state, late))

    # The first fork finalizes on its live set; nothing is credited while frozen
    balance_frozen = state.balances[late]
    state = run_epochs(izar_spec, state, RECOVERY_EPOCH - FORK_EPOCH)
    assert izar_spec.get_current_epoch(state) == RECOVERY_EPOCH
    assert state.finalized_checkpoint.epoch >= FORK_EPOCH + 1
    assert state.balances[late] == balance_frozen
    assert len(state.pending_deposits) == 1

    # The recovery fork, from the serialized state of the first fork
    data = izar_spec.BeaconState.encode_bytes(state)
    recovery_spec = get_recovery_spec(izar_spec)
    state = recovery_spec.BeaconState.decode_bytes(data)
    restored = upgrade_to_recovery(recovery_spec, state)
    assert restored == [late]
    assert xmss_pubkey(recovery_spec, state.validators[late]) == xmss_pubkeys[late]
    assert late in recovery_spec.get_active_validator_indices(state, RECOVERY_EPOCH)

    # A vote signed with its XMSS key verifies
    finalized_before = state.finalized_checkpoint.epoch
    indexed = frozen_vote(recovery_spec, state, late)
    assert recovery_spec.is_valid_indexed_attestation(state, indexed)
    # and a corrupted one does not, so the check is a real XMSS verification
    corrupted = bytearray(indexed.signature[0])
    corrupted[-1] ^= 1
    indexed.signature[0] = recovery_spec.XMSSSignature(bytes(corrupted))
    assert not recovery_spec.is_valid_indexed_attestation(state, indexed)

    # Signed blocks with full XMSS votes, the restored validator among the attesters.
    # The queued top-up is finalized, so the first epoch transition credits it.
    balance_restored = state.balances[late]
    validator_count = len(state.validators)
    state = run_epochs(recovery_spec, state, 1)
    flags = state.previous_epoch_participation[late]
    assert recovery_spec.has_flag(flags, recovery_spec.TIMELY_TARGET_FLAG_INDEX)
    assert len(state.pending_deposits) == 0
    credited = state.balances[late] - balance_restored
    # Credited once to the restored validator; a vote's rewards are far below an increment
    assert top_up <= credited < top_up + top_up // 2
    assert len(state.validators) == validator_count
    balance_credited = state.balances[late]
    state = run_epochs(recovery_spec, state, 3)

    # Only rewards after that: no second credit, and it keeps voting
    assert 0 < state.balances[late] - balance_credited < top_up // 2
    assert recovery_spec.has_flag(
        state.previous_epoch_participation[late], recovery_spec.TIMELY_TARGET_FLAG_INDEX
    )
    # The chain keeps finalizing past the recovery epoch
    assert state.finalized_checkpoint.epoch > max(finalized_before, RECOVERY_EPOCH)
