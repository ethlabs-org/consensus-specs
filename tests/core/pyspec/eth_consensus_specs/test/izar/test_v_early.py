"""
V-early (minimal Izar): a minority of registered validators crosses the Izar
upgrade with XMSS keys, every other validator is frozen, and the chain
justifies and finalizes on XMSS votes alone.
"""

from eth_consensus_specs.test.context import (
    get_copy_of_spec,
    spec_test,
    spec_with_config_overrides,
    with_custom_state,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import (
    get_valid_attestation,
    next_epoch_with_attestations,
    sign_indexed_attestation,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR, MINIMAL
from eth_consensus_specs.test.helpers.keys import get_vrf_root, pubkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.registrations import (
    get_registration_pq_data,
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.state import (
    next_slot,
    state_transition_and_sign_block,
)

FORK_EPOCH = 2


def v_early_balances(spec):
    """
    32 validators: the even ones hold 32 ETH and register, the odd ones hold
    1,024 ETH and do not, so the registered stake is 512 / 16,896 = 3.03%.
    """
    return [
        spec.MIN_ACTIVATION_BALANCE if i % 2 == 0 else 32 * spec.MIN_ACTIVATION_BALANCE
        for i in range(2 * spec.SLOTS_PER_EPOCH * 2)
    ]


def activation_threshold(spec):
    return spec.MIN_ACTIVATION_BALANCE


def get_izar_spec(phases, **overrides):
    config = {"IZAR_FORK_EPOCH": FORK_EPOCH, **overrides}
    izar_spec, _ = spec_with_config_overrides(get_copy_of_spec(phases[IZAR]), config)
    return izar_spec


def upgrade(spec, izar_spec, state):
    """
    Move ``state`` to the first slot of ``FORK_EPOCH`` under Heze and upgrade it.
    """
    spec.process_slots(state, spec.compute_start_slot_at_epoch(FORK_EPOCH))
    return izar_spec.upgrade_to_izar(state)


def assert_duties_live(izar_spec, state, live):
    """
    Check that the committees, proposers and payload timeliness committees of
    the current and next epochs draw only on live validators.
    """
    epoch = izar_spec.get_current_epoch(state)
    for duty_epoch in (epoch, epoch + 1):
        assert set(izar_spec.get_active_validator_indices(state, duty_epoch)) <= live
    assert set(state.proposer_lookahead) <= live
    for offset in range(izar_spec.SLOTS_PER_EPOCH, len(state.ptc_window)):
        assert set(state.ptc_window[offset]) <= live


def run_epoch(izar_spec, state, proposers):
    """
    Advance one epoch with a full block and full XMSS attestations in every
    slot, recording the proposers. Votes of the epoch before the upgrade are
    not included, as its committees hold frozen validators.
    """
    fill_prev_epoch = izar_spec.get_previous_epoch(state) >= FORK_EPOCH
    _, signed_blocks, state = next_epoch_with_attestations(
        izar_spec, state, fill_cur_epoch=True, fill_prev_epoch=fill_prev_epoch
    )
    proposers.update(signed_block.message.proposer_index for signed_block in signed_blocks)
    return state


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=v_early_balances, threshold_fn=activation_threshold)
@spec_test
def test_minority_crosses_and_finalizes(spec, phases, state):
    izar_spec = get_izar_spec(phases)
    registered = range(0, len(state.validators), 2)
    register_xmss_pubkeys(spec, state, registered)
    total = sum(v.effective_balance for v in state.validators)
    live_stake = sum(state.validators[i].effective_balance for i in registered)
    assert live_stake * 100 // total == 3

    state = upgrade(spec, izar_spec, state)
    upgraded_balances = list(state.balances)
    live = set(registered)
    frozen = set(range(len(state.validators))) - live
    for index in frozen:
        validator = state.validators[index]
        assert izar_spec.is_frozen_validator(validator)
        assert validator.exit_epoch == FORK_EPOCH
        assert validator.withdrawable_epoch == izar_spec.FAR_FUTURE_EPOCH
    for index in live:
        assert not izar_spec.is_frozen_validator(state.validators[index])
    assert_duties_live(izar_spec, state, live)

    proposers = set()
    # Epoch F
    state = run_epoch(izar_spec, state, proposers)
    assert_duties_live(izar_spec, state, live)
    assert state.current_justified_checkpoint.epoch == FORK_EPOCH
    # Epoch F + 1: F and F + 1 are justified and F is finalized
    state = run_epoch(izar_spec, state, proposers)
    assert_duties_live(izar_spec, state, live)
    assert state.current_justified_checkpoint.epoch == FORK_EPOCH + 1
    assert state.finalized_checkpoint.epoch == FORK_EPOCH
    # Epoch F + 2
    state = run_epoch(izar_spec, state, proposers)
    assert state.finalized_checkpoint.epoch == FORK_EPOCH + 1
    assert proposers <= live
    for index in frozen:
        assert state.balances[index] == upgraded_balances[index]
        assert state.inactivity_scores[index] == 0


def ranked_balances(spec):
    """
    64 validators of 32 to 512 ETH, in an order that does not follow the index.
    """
    increments = [1 + (i * 37) % 16 for i in range(2 * spec.SLOTS_PER_EPOCH * 4)]
    return [spec.MIN_ACTIVATION_BALANCE * inc for inc in increments]


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=ranked_balances, threshold_fn=activation_threshold)
@spec_test
def test_first_core_keeps_largest(spec, phases, state):
    """
    Every registrant is live; the first core is the largest of them, drawn
    without entry churn, and the orbit is drawn from the rest. Only the core's
    votes justify.
    """
    core_size, orbit_size = 24, 8
    izar_spec = get_izar_spec(phases, CORE_SIZE=core_size, ORBIT_SIZE=orbit_size)
    registered = list(range(48))
    register_xmss_pubkeys(spec, state, registered)
    # Ties exist, so the per-epoch hash breaks some of them
    balances = [state.validators[i].effective_balance for i in registered]
    assert len(set(balances)) < len(balances)

    state = upgrade(spec, izar_spec, state)
    live = set(registered)
    for index in range(len(state.validators)):
        assert izar_spec.is_frozen_validator(state.validators[index]) == (index not in live)
    attesting_set = izar_spec.get_attesting_set(state, FORK_EPOCH)
    core = list(attesting_set.core)
    expected = sorted(
        registered,
        key=lambda i: izar_spec.get_core_rank(
            state, izar_spec.Epoch(FORK_EPOCH), izar_spec.ValidatorIndex(i)
        ),
    )[:core_size]
    assert core == expected
    assert min(state.validators[i].effective_balance for i in core) >= max(
        state.validators[i].effective_balance for i in live - set(core)
    )
    orbit = set(attesting_set.orbit)
    assert len(orbit) == orbit_size
    assert orbit <= live - set(core)
    assert attesting_set.orbit_candidate_count == len(live) - core_size
    assert_duties_live(izar_spec, state, live)

    proposers = set()
    state = run_epoch(izar_spec, state, proposers)
    state = run_epoch(izar_spec, state, proposers)
    assert state.finalized_checkpoint.epoch == FORK_EPOCH
    assert proposers <= live


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=v_early_balances, threshold_fn=activation_threshold)
@spec_test
def test_cutoff_freezes_late_overwrite(spec, phases, state):
    izar_spec = get_izar_spec(phases, LIVE_SET_CUTOFF_EPOCH=1)
    registered = list(range(0, len(state.validators), 2))
    register_xmss_pubkeys(spec, state, registered)
    spec.process_slots(state, spec.compute_start_slot_at_epoch(FORK_EPOCH))
    # Finality reached epoch 2, so registrations up to its start slot are final
    state.finalized_checkpoint = spec.Checkpoint(
        epoch=FORK_EPOCH, root=state.finalized_checkpoint.root
    )
    late = registered[0]
    on_cutoff = registered[1]
    # A late overwrite: finalized, but written after the cutoff
    state.validator_pq_registrations[0].slot = spec.compute_start_slot_at_epoch(1) + 1
    # A write at the cutoff slot still counts
    state.validator_pq_registrations[1].slot = spec.compute_start_slot_at_epoch(1)
    registrations = list(state.validator_pq_registrations)

    state = izar_spec.upgrade_to_izar(state)
    assert izar_spec.is_frozen_validator(state.validators[late])
    # A frozen validator keeps its BLS public key
    assert state.validators[late].pubkey == pubkeys[late]
    assert not izar_spec.is_frozen_validator(state.validators[on_cutoff])
    # The late write stays recorded, for process_pq_registrations once finalized
    assert list(state.validator_pq_registrations) == registrations


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=v_early_balances, threshold_fn=activation_threshold)
@spec_test
def test_bad_and_frozen_signatures_rejected(spec, phases, state):
    izar_spec = get_izar_spec(phases)
    registered = list(range(0, len(state.validators), 2))
    register_xmss_pubkeys(spec, state, registered)
    state = upgrade(spec, izar_spec, state)
    next_slot(izar_spec, state)

    # A live attester's corrupted signature makes the block invalid
    attestation = get_valid_attestation(izar_spec, state, signed=True)
    signature = bytearray(attestation.signature[0])
    signature[-1] ^= 1
    attestation.signature[0] = izar_spec.XMSSSignature(bytes(signature))
    block = build_empty_block_for_next_slot(izar_spec, state)
    block.body.attestations.append(attestation)
    pre = state.copy()
    state_transition_and_sign_block(izar_spec, pre, block, expect_fail=True)

    # A frozen validator's vote, signed with the XMSS key it holds off chain,
    # does not verify against its derived key
    frozen = 1
    data = attestation.data
    indexed = izar_spec.IndexedAttestation(
        attesting_indices=[frozen], data=data, signature=izar_spec.XMSSSignatures()
    )
    sign_indexed_attestation(izar_spec, state, indexed)
    assert not izar_spec.is_valid_indexed_attestation(state, indexed)
    # The same check accepts a live validator's correct vote
    live_indexed = izar_spec.IndexedAttestation(
        attesting_indices=[0], data=data, signature=izar_spec.XMSSSignatures()
    )
    sign_indexed_attestation(izar_spec, state, live_indexed)
    assert izar_spec.is_valid_indexed_attestation(state, live_indexed)
    # A frozen validator sits on no committee
    for slot_offset in range(izar_spec.SLOTS_PER_EPOCH):
        slot = izar_spec.compute_start_slot_at_epoch(FORK_EPOCH) + slot_offset
        for index in range(izar_spec.get_committee_count_per_slot(state, FORK_EPOCH)):
            assert frozen not in izar_spec.get_beacon_committee(state, slot, index)
    # Only a frozen validator can bring an upgraded attester slashing into
    # effect, and it is not slashable
    assert not izar_spec.is_slashable_validator(state.validators[frozen], FORK_EPOCH)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=v_early_balances, threshold_fn=activation_threshold)
@spec_test
def test_registration_after_fork_is_deferred(spec, phases, state):
    izar_spec = get_izar_spec(phases)
    registered = list(range(0, len(state.validators), 2))
    register_xmss_pubkeys(spec, state, registered)
    state = upgrade(spec, izar_spec, state)
    count = len(state.validator_pq_registrations)

    def request(index, source=None):
        validator = state.validators[index]
        return izar_spec.ValidatorPQRegistrationRequest(
            source_address=source or izar_spec.get_validator_execution_address(validator),
            validator_pubkey=pubkeys[index],
            pq_data=get_registration_pq_data(xmss_pubkeys[index], get_vrf_root(index)),
            sweep_threshold=0,
        )

    frozen, live = 1, 0
    live_validator = state.validators[live].copy()
    frozen_validator = state.validators[frozen].copy()
    # A live validator's request changes nothing
    izar_spec.process_validator_pq_registration_request(state, request(live))
    assert len(state.validator_pq_registrations) == count
    assert state.validators[live] == live_validator
    # A request from another address is ignored
    izar_spec.process_validator_pq_registration_request(
        state, request(frozen, source=izar_spec.ExecutionAddress(b"\x01" * 20))
    )
    assert len(state.validator_pq_registrations) == count
    # A frozen validator's request is recorded, and its key does not change until
    # it is finalized, see process_pq_registrations
    izar_spec.process_validator_pq_registration_request(state, request(frozen))
    assert len(state.validator_pq_registrations) == count + 1
    recorded = state.validator_pq_registrations[count]
    assert recorded.validator_index == frozen
    assert recorded.slot == state.slot
    assert state.validators[frozen] == frozen_validator


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=v_early_balances, threshold_fn=activation_threshold)
@spec_test
def test_frozen_0x00_credentials_survive(spec, phases, state):
    izar_spec = get_izar_spec(phases)
    # The 32 ETH validators have 0x00 credentials; only half of them register
    registered = list(range(0, len(state.validators), 4))
    register_xmss_pubkeys(spec, state, registered)
    spec.process_slots(state, spec.compute_start_slot_at_epoch(FORK_EPOCH))
    expected = [
        (index, bytes(validator.withdrawal_credentials))
        for index, validator in enumerate(state.validators)
        if validator.withdrawal_credentials[:1] == spec.BLS_WITHDRAWAL_PREFIX
    ]
    frozen_0x00 = [index for index, _ in expected if index not in registered]
    assert len(frozen_0x00) > 0

    state = izar_spec.upgrade_to_izar(state)
    kept = [
        (index, bytes(validator.withdrawal_credentials))
        for index, validator in enumerate(state.validators)
        if validator.withdrawal_credentials[:1] == spec.BLS_WITHDRAWAL_PREFIX
    ]
    assert kept == expected
    for index in frozen_0x00:
        assert izar_spec.is_frozen_validator(state.validators[index])
        assert izar_spec.get_validator_execution_address(state.validators[index]) == (
            izar_spec.ExecutionAddress()
        )


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=v_early_balances, threshold_fn=activation_threshold)
@spec_test
def test_pre_fork_slashing_charged_against_heze_total(spec, phases, state):
    izar_spec = get_izar_spec(phases)
    registered = list(range(0, len(state.validators), 2))
    register_xmss_pubkeys(spec, state, registered)
    spec.process_slots(state, spec.compute_start_slot_at_epoch(FORK_EPOCH - 1))
    # An unregistered validator is slashed the epoch before the upgrade. On the
    # minimal preset its withdrawable epoch comes from the exit queue.
    slashed = 1
    spec.slash_validator(state, slashed)
    spec.process_slots(state, spec.compute_start_slot_at_epoch(FORK_EPOCH))
    heze_total = spec.get_total_active_balance(state)
    state = izar_spec.upgrade_to_izar(state)
    assert state.upgrade_total_active_balance == heze_total
    validator = state.validators[slashed]
    assert validator.exit_epoch <= FORK_EPOCH
    assert validator.withdrawable_epoch >= FORK_EPOCH + izar_spec.EPOCHS_PER_SLASHINGS_VECTOR

    # Move to the epoch of its midpoint penalty and apply it
    midpoint_epoch = validator.withdrawable_epoch - izar_spec.EPOCHS_PER_SLASHINGS_VECTOR // 2
    state.slot = izar_spec.compute_start_slot_at_epoch(midpoint_epoch)
    # Carry the attesting set over to that epoch, skipped without processing
    attesting_set = izar_spec.get_attesting_set(state, FORK_EPOCH).copy()
    attesting_set.epoch = midpoint_epoch
    state.attesting_sets[midpoint_epoch % izar_spec.ATTESTING_SET_EPOCHS] = attesting_set
    balance = state.balances[slashed]
    izar_spec.process_slashings(state)
    penalty = balance - state.balances[slashed]

    # The penalty is the Heze rule over the Heze total active balance at the
    # upgrade, which still counts the slashed validator
    increment = izar_spec.EFFECTIVE_BALANCE_INCREMENT
    total = heze_total
    adjusted = min(
        sum(state.slashings) * izar_spec.PROPORTIONAL_SLASHING_MULTIPLIER_BELLATRIX, total
    )
    expected = adjusted // (total // increment) * (validator.effective_balance // increment)
    assert penalty == expected
    # Charged against the live stake alone, the penalty would be the whole balance
    assert 0 < penalty < validator.effective_balance // 2


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=v_early_balances, threshold_fn=activation_threshold)
@spec_test
def test_frozen_deposits_name_derived_key(spec, phases, state):
    izar_spec = get_izar_spec(phases)
    registered = list(range(0, len(state.validators), 2))
    register_xmss_pubkeys(spec, state, registered)
    spec.process_slots(state, spec.compute_start_slot_at_epoch(FORK_EPOCH))
    frozen = 1
    credentials = state.validators[frozen].withdrawal_credentials
    # A BLS-named top-up pending at the upgrade
    state.pending_deposits.append(
        spec.PendingDeposit(
            pubkey=pubkeys[frozen],
            withdrawal_credentials=credentials,
            amount=spec.EFFECTIVE_BALANCE_INCREMENT,
            signature=spec.BLSSignature(),
            slot=state.slot,
        )
    )
    state = izar_spec.upgrade_to_izar(state)
    derived = izar_spec.Bytes48(
        izar_spec.XMSS_DEPOSIT_PREFIX
        + izar_spec.get_validator_xmss_pubkey(state.validators[frozen])
    )
    assert state.validators[frozen].pubkey == pubkeys[frozen]
    assert state.pending_deposits[-1].pubkey == derived
    # A BLS-named top-up after the upgrade
    izar_spec.process_deposit_request(
        state,
        izar_spec.DepositRequest(
            pubkey=pubkeys[frozen],
            withdrawal_credentials=credentials,
            amount=spec.EFFECTIVE_BALANCE_INCREMENT,
            signature=izar_spec.Bytes96(),
            index=0,
        ),
    )
    assert state.pending_deposits[-1].pubkey == derived
    # Both resolve to the frozen validator's key
    for deposit in state.pending_deposits[-2:]:
        assert izar_spec.compute_deposit_pubkey(
            deposit.pubkey, deposit.withdrawal_credentials
        ) == izar_spec.get_validator_xmss_pubkey(state.validators[frozen])


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=v_early_balances, threshold_fn=activation_threshold)
@spec_test
def test_withdrawal_requests_name_live_xmss_and_frozen_bls(spec, phases, state):
    izar_spec = get_izar_spec(phases, SHARD_COMMITTEE_PERIOD=0)
    live, live_partial, frozen, frozen_0x00 = 0, 2, 1, 6
    # The 32 ETH validators have 0x00 credentials; index 6 does not register
    registered = [index for index in range(0, len(state.validators), 2) if index != frozen_0x00]
    register_xmss_pubkeys(spec, state, registered)
    assert state.validators[frozen_0x00].withdrawal_credentials[:1] == spec.BLS_WITHDRAWAL_PREFIX
    for index in (live, live_partial, frozen):
        state.validators[index].withdrawal_credentials = (
            spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + bytes([index + 1]) * 20
        )
    state = upgrade(spec, izar_spec, state)
    assert izar_spec.is_frozen_validator(state.validators[frozen])
    assert izar_spec.is_frozen_validator(state.validators[frozen_0x00])

    def request(index, amount, source=None, pubkey=None):
        return izar_spec.WithdrawalRequest(
            source_address=(
                source
                if source is not None
                else izar_spec.get_validator_execution_address(state.validators[index])
            ),
            validator_pubkey=pubkey if pubkey is not None else pubkeys[index],
            amount=amount,
        )

    full = izar_spec.FULL_EXIT_REQUEST_AMOUNT
    other = izar_spec.ExecutionAddress(b"\xee" * 20)
    zero = izar_spec.ExecutionAddress()
    before = state.copy()

    # Requests from another address, or from the zero address, change nothing
    for index in (live, frozen, frozen_0x00):
        name = state.validators[index].pubkey
        izar_spec.process_withdrawal_request(state, request(index, full, other, name))
        izar_spec.process_withdrawal_request(state, request(index, full, zero, name))
    assert state.hash_tree_root() == before.hash_tree_root()

    # A live validator's old BLS key names nothing
    izar_spec.process_withdrawal_request(state, request(live, full))
    assert state.hash_tree_root() == before.hash_tree_root()
    # Named by its XMSS name it exits through the exit queue
    izar_spec.process_withdrawal_request(
        state, request(live, full, pubkey=state.validators[live].pubkey)
    )
    assert state.validators[live].exit_epoch != izar_spec.FAR_FUTURE_EPOCH
    # and a partial withdrawal of another's excess is queued
    state.balances[live_partial] += izar_spec.EFFECTIVE_BALANCE_INCREMENT
    izar_spec.process_withdrawal_request(
        state,
        request(
            live_partial,
            izar_spec.EFFECTIVE_BALANCE_INCREMENT,
            pubkey=state.validators[live_partial].pubkey,
        ),
    )
    assert [w.validator_index for w in state.pending_partial_withdrawals] == [live_partial]

    # A frozen validator ignores partial requests and leaves for good on a full exit
    frozen_record = state.validators[frozen].copy()
    izar_spec.process_withdrawal_request(state, request(frozen, izar_spec.Gwei(10**9)))
    assert state.validators[frozen] == frozen_record
    izar_spec.process_withdrawal_request(state, request(frozen, full))
    exited = state.validators[frozen].copy()
    epoch = izar_spec.get_current_epoch(state)
    assert exited.exit_epoch == frozen_record.exit_epoch
    assert exited.withdrawable_epoch == epoch + izar_spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    assert not izar_spec.is_frozen_validator(exited)
    balance = state.balances[frozen]
    assert not izar_spec.is_fully_withdrawable_validator(exited, balance, epoch)
    assert izar_spec.is_fully_withdrawable_validator(exited, balance, exited.withdrawable_epoch)
    # A second request does not move it
    izar_spec.process_withdrawal_request(state, request(frozen, full))
    assert state.validators[frozen] == exited

    # A frozen validator without an execution address cannot be named into an exit
    frozen_0x00_record = state.validators[frozen_0x00].copy()
    izar_spec.process_withdrawal_request(state, request(frozen_0x00, full))
    assert state.validators[frozen_0x00] == frozen_0x00_record


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=v_early_balances, threshold_fn=activation_threshold)
@spec_test
def test_consolidation_registrations_are_recorded(spec, phases, state):
    izar_spec = get_izar_spec(phases)
    live, live_exiting = 0, 2
    source, other_source, third_source = 1, 3, 5
    frozen_target, unregistered_target, exited_target, pre_fork_source = 7, 9, 11, 13
    for index in range(1, 15, 2):
        state.validators[index].withdrawal_credentials = (
            spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + bytes([index + 1]) * 20
        )
    register_xmss_pubkeys(spec, state, range(0, len(state.validators), 2))
    # A consolidation registered in Heze, into a validator that becomes live
    state.validator_pq_registrations.append(
        spec.ValidatorPQRegistration(
            validator_index=pre_fork_source, pq_data=spec.Bytes80(), target_index=live
        )
    )
    heze_registrations = state.validator_pq_registrations.encode_bytes()
    state = upgrade(spec, izar_spec, state)

    # Registrations cross the upgrade as written
    assert state.validator_pq_registrations.encode_bytes() == heze_registrations
    assert izar_spec.is_frozen_validator(state.validators[pre_fork_source])
    live_name = state.validators[live].pubkey
    assert live_name != pubkeys[live]

    balances = list(state.balances)
    signing_keys = [izar_spec.get_validator_xmss_pubkey(v) for v in state.validators]
    pending_consolidations = state.pending_consolidations.hash_tree_root()

    def request(index, pq_data, sweep_threshold=0, source_address=None):
        validator = state.validators[index]
        return izar_spec.ValidatorPQRegistrationRequest(
            source_address=source_address or izar_spec.get_validator_execution_address(validator),
            validator_pubkey=pubkeys[index],
            pq_data=pq_data,
            sweep_threshold=sweep_threshold,
        )

    def into(target_name):
        return izar_spec.Bytes80(bytes(32) + bytes(target_name))

    def own_key(index):
        return get_registration_pq_data(xmss_pubkeys[index], get_vrf_root(index))

    def record_of(index):
        return [r for r in state.validator_pq_registrations if r.validator_index == index]

    def recorded(index, target_index):
        (record,) = record_of(index)
        return record.target_index == target_index and record.pq_data == izar_spec.Bytes80()

    # A live target is named by its XMSS name, not its old BLS key
    izar_spec.process_validator_pq_registration_request(state, request(source, into(pubkeys[live])))
    assert record_of(source) == []
    izar_spec.process_validator_pq_registration_request(state, request(source, into(live_name)))
    assert recorded(source, live)

    # A frozen target must have registered for itself
    target_name = into(pubkeys[unregistered_target])
    izar_spec.process_validator_pq_registration_request(state, request(other_source, target_name))
    assert record_of(other_source) == []
    izar_spec.process_validator_pq_registration_request(
        state, request(frozen_target, own_key(frozen_target))
    )
    target_name = into(pubkeys[frozen_target])
    izar_spec.process_validator_pq_registration_request(state, request(other_source, target_name))
    assert recorded(other_source, frozen_target)

    # A genuinely exited or an exiting target is not taken
    izar_spec.process_validator_pq_registration_request(
        state, request(exited_target, own_key(exited_target))
    )
    izar_spec.process_withdrawal_request(
        state,
        izar_spec.WithdrawalRequest(
            source_address=izar_spec.get_validator_execution_address(
                state.validators[exited_target]
            ),
            validator_pubkey=pubkeys[exited_target],
            amount=izar_spec.FULL_EXIT_REQUEST_AMOUNT,
        ),
    )
    assert not izar_spec.is_frozen_validator(state.validators[exited_target])
    izar_spec.initiate_validator_exit(state, live_exiting)
    for target in (exited_target, live_exiting):
        name = state.validators[target].pubkey
        izar_spec.process_validator_pq_registration_request(
            state, request(third_source, into(name))
        )
    # nor the source itself, a nonzero sweep threshold or another address
    izar_spec.process_validator_pq_registration_request(
        state, request(third_source, into(pubkeys[third_source]))
    )
    izar_spec.process_validator_pq_registration_request(
        state, request(third_source, into(live_name), sweep_threshold=1)
    )
    other = izar_spec.ExecutionAddress(b"\xee" * 20)
    izar_spec.process_validator_pq_registration_request(
        state, request(third_source, into(live_name), source_address=other)
    )
    assert record_of(third_source) == []

    # A later request replaces the earlier one either way
    izar_spec.process_validator_pq_registration_request(state, request(source, own_key(source)))
    (record,) = record_of(source)
    assert record.target_index == source
    assert record.pq_data == own_key(source)
    izar_spec.process_validator_pq_registration_request(
        state, request(source, into(pubkeys[frozen_target]))
    )
    assert recorded(source, frozen_target)

    # The Heze record still targets the live validator by index
    assert recorded(pre_fork_source, live)
    # Recording moves no balance and changes no key
    assert list(state.balances) == balances
    assert [izar_spec.get_validator_xmss_pubkey(v) for v in state.validators] == signing_keys
    assert state.pending_consolidations.hash_tree_root() == pending_consolidations
