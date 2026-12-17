"""
Minimal Izar with the orbit: a frozen validator whose registration for itself
is finalized after the upgrade becomes live under its XMSS key, is drawn into
the orbit, votes, and enters the core within its entry churn. Every live
validator outside the core is paid through the orbit, and only the core's
votes justify.
"""

from eth_consensus_specs.test.context import (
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
    activation_threshold,
    FORK_EPOCH,
    get_izar_spec,
    upgrade,
    v_early_balances,
)

ADDRESS = b"\x5a" * 20


def vote(spec, state, index):
    """A vote of ``index`` signed with the XMSS key its owner registered."""
    attestation = get_valid_attestation(spec, state, signed=False)
    indexed = spec.IndexedAttestation(
        attesting_indices=[index], data=attestation.data, signature=spec.XMSSSignatures()
    )
    sign_indexed_attestation(spec, state, indexed)
    return indexed


def run_epoch(spec, state, participation_fn=None):
    fill_prev = spec.get_previous_epoch(state) >= FORK_EPOCH
    _, _, state = next_epoch_with_attestations(
        spec,
        state,
        fill_cur_epoch=True,
        fill_prev_epoch=fill_prev,
        participation_fn=participation_fn,
    )
    return state


def derived_name(spec, index):
    return spec.Bytes48(spec.XMSS_DEPOSIT_PREFIX + spec.compute_legacy_xmss_pubkey(pubkeys[index]))


def xmss_name(spec, xmss_pubkey):
    return spec.Bytes48(spec.XMSS_DEPOSIT_PREFIX + xmss_pubkey)


def record(spec, state, index, xmss_pubkey=None, slot=None, target_index=None):
    """Append a registration of ``index`` for itself, as the Heze record holds it."""
    state.validator_pq_registrations.append(
        spec.ValidatorPQRegistration(
            validator_index=index,
            pq_data=get_registration_pq_data(
                xmss_pubkey if xmss_pubkey is not None else xmss_pubkeys[index],
                get_vrf_root(index),
            ),
            target_index=index if target_index is None else target_index,
            slot=state.slot if slot is None else slot,
        )
    )


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=v_early_balances, threshold_fn=activation_threshold)
@spec_test
def test_late_registration_becomes_live_once_finalized(spec, phases, state):
    izar_spec = get_izar_spec(phases)
    register_xmss_pubkeys(spec, state, range(0, len(state.validators), 2))
    late = 1
    # A compounding validator of 128 ETH, so that it enters the core after two
    # epochs of entry churn
    state.validators[late].withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    state.validators[late].effective_balance = 4 * spec.MIN_ACTIVATION_BALANCE
    state.balances[late] = 4 * spec.MIN_ACTIVATION_BALANCE
    state = upgrade(spec, izar_spec, state)
    assert izar_spec.is_frozen_validator(state.validators[late])

    # Epoch F: it registers its XMSS key and tops up with its BLS key
    izar_spec.process_validator_pq_registration_request(
        state,
        izar_spec.ValidatorPQRegistrationRequest(
            source_address=ADDRESS,
            validator_pubkey=pubkeys[late],
            pq_data=get_registration_pq_data(xmss_pubkeys[late], get_vrf_root(late)),
            sweep_threshold=0,
        ),
    )
    record_slot = state.validator_pq_registrations[-1].slot
    top_up = izar_spec.EFFECTIVE_BALANCE_INCREMENT
    izar_spec.process_deposit_request(
        state,
        izar_spec.DepositRequest(
            pubkey=pubkeys[late],
            withdrawal_credentials=state.validators[late].withdrawal_credentials,
            amount=top_up,
            signature=izar_spec.Bytes96(),
            index=0,
        ),
    )
    assert state.pending_deposits[-1].pubkey == derived_name(izar_spec, late)
    assert not izar_spec.is_valid_indexed_attestation(state, vote(izar_spec, state, late))
    balance = state.balances[late]

    # It stays frozen until the epoch whose processing finalizes its record
    bind_epoch = None
    while bind_epoch is None:
        epoch = izar_spec.get_current_epoch(state)
        state = run_epoch(izar_spec, state)
        finalized = (
            izar_spec.compute_start_slot_at_epoch(state.finalized_checkpoint.epoch) >= record_slot
        )
        assert izar_spec.is_frozen_validator(state.validators[late]) == (not finalized)
        if finalized:
            bind_epoch = epoch
    assert bind_epoch == FORK_EPOCH + 1

    # It is bound to its registered key, and active after the usual delay
    validator = state.validators[late]
    activation_epoch = izar_spec.compute_activation_exit_epoch(bind_epoch)
    assert validator.pubkey == xmss_name(izar_spec, xmss_pubkeys[late])
    assert state.vrf_roots[late] == get_vrf_root(late)
    assert validator.activation_epoch == activation_epoch
    assert validator.exit_epoch == izar_spec.FAR_FUTURE_EPOCH
    assert validator.withdrawable_epoch == izar_spec.FAR_FUTURE_EPOCH
    # Its queued top-up now names its new key, and the paused queue credits nothing
    assert [deposit.pubkey for deposit in state.pending_deposits] == [validator.pubkey]
    assert state.balances[late] == balance
    # Its XMSS vote verifies
    assert izar_spec.is_valid_indexed_attestation(state, vote(izar_spec, state, late))

    # No duties before its activation epoch
    while izar_spec.get_current_epoch(state) < activation_epoch:
        epoch = izar_spec.get_current_epoch(state)
        assert late not in izar_spec.get_attesting_candidates(state, epoch)
        assert late not in state.proposer_lookahead
        state = run_epoch(izar_spec, state)

    # From then it is a candidate outside the core, drawn into the orbit, and votes
    epoch = izar_spec.get_current_epoch(state)
    attesting_set = izar_spec.get_attesting_set(state, epoch)
    assert late in attesting_set.orbit
    assert late not in attesting_set.core
    state = run_epoch(izar_spec, state)
    assert izar_spec.has_flag(
        state.previous_epoch_participation[late], izar_spec.TIMELY_TARGET_FLAG_INDEX
    )
    # Its first rewards come at the end of the next epoch
    assert state.balances[late] == balance
    state = run_epoch(izar_spec, state)
    assert state.balances[late] > balance

    # It enters the core once the carried entry budget covers its 128 ETH
    churn = izar_spec.get_core_entry_churn_limit(state)
    assert churn < validator.effective_balance
    for _ in range(validator.effective_balance // churn + 2):
        if late in izar_spec.get_attesting_set(state, izar_spec.get_current_epoch(state)).core:
            break
        state = run_epoch(izar_spec, state)
    assert late in izar_spec.get_attesting_set(state, izar_spec.get_current_epoch(state)).core
    finalized = state.finalized_checkpoint.epoch
    state = run_epoch(izar_spec, state)
    assert state.finalized_checkpoint.epoch == finalized + 1
    assert izar_spec.has_flag(
        state.previous_epoch_participation[late], izar_spec.TIMELY_TARGET_FLAG_INDEX
    )


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=v_early_balances, threshold_fn=activation_threshold)
@spec_test
def test_pq_registrations_skip_and_bound(spec, phases, state):
    izar_spec = get_izar_spec(phases)
    register_xmss_pubkeys(spec, state, range(0, len(state.validators), 2))
    state = upgrade(spec, izar_spec, state)
    finalized_slot = state.slot
    state.finalized_checkpoint = izar_spec.Checkpoint(
        epoch=FORK_EPOCH, root=state.finalized_checkpoint.root
    )
    bindable = [1, 3, 5, 7, 9, 11]
    for index in bindable:
        record(izar_spec, state, index)
    # Requested a full exit, so no longer frozen
    exited = 13
    record(izar_spec, state, exited)
    state.validators[exited].withdrawable_epoch = FORK_EPOCH + 4
    # The key of a live validator
    record(izar_spec, state, 15, xmss_pubkey=xmss_pubkeys[0])
    # A key derived from a validator's BLS public key, which its deposits name
    record(izar_spec, state, 17, xmss_pubkey=izar_spec.compute_legacy_xmss_pubkey(pubkeys[19]))
    # Not finalized
    record(izar_spec, state, 21, slot=finalized_slot + 1)
    # A consolidation registration
    record(izar_spec, state, 23, xmss_pubkey=b"\x00" * 40, target_index=0)
    # Below the activation balance
    low = 25
    record(izar_spec, state, low)
    state.validators[low].activation_eligibility_epoch = izar_spec.FAR_FUTURE_EPOCH
    skipped = [exited, 15, 17, 21, 23, low]
    # A deposit queued for the first bound validator, and one for a skipped one
    for index in (bindable[0], 15):
        state.pending_deposits.append(
            izar_spec.PendingDeposit(
                pubkey=derived_name(izar_spec, index),
                withdrawal_credentials=state.validators[index].withdrawal_credentials,
                amount=izar_spec.EFFECTIVE_BALANCE_INCREMENT,
                signature=izar_spec.BLSSignature(),
                slot=state.slot,
            )
        )
    registrations = list(state.validator_pq_registrations)

    def bound():
        return [
            i for i in bindable + skipped if not izar_spec.is_frozen_validator(state.validators[i])
        ]

    # Validators bind in record order while their stake fits in the re-entry
    # budget, 2,048 ETH per epoch, and the rest wait in order: the odd
    # validators hold 1,024 ETH, and the second one 2,048 ETH
    assert 2 * state.validators[1].effective_balance == izar_spec.config.REENTRY_CHURN_LIMIT
    big = bindable[1]
    state.validators[big].effective_balance = izar_spec.config.REENTRY_CHURN_LIMIT
    expected = [[bindable[0]], [big], bindable[2:4], bindable[4:6]]
    done = []
    for batch in expected:
        izar_spec.process_pq_registrations(state)
        done += batch
        assert bound() == sorted(done) + [exited]
    for index in bindable:
        assert state.validators[index].pubkey == xmss_name(izar_spec, xmss_pubkeys[index])
    for index in (15, 17, 21, 23, low):
        assert state.validators[index].pubkey == pubkeys[index]
    assert state.validators[exited].pubkey == pubkeys[exited]
    assert [deposit.pubkey for deposit in state.pending_deposits] == [
        xmss_name(izar_spec, xmss_pubkeys[bindable[0]]),
        derived_name(izar_spec, 15),
    ]
    # The records stay
    assert list(state.validator_pq_registrations) == registrations

    # Once finalized, the later record binds too
    state.finalized_checkpoint = izar_spec.Checkpoint(
        epoch=FORK_EPOCH + 1, root=state.finalized_checkpoint.root
    )
    izar_spec.process_pq_registrations(state)
    assert not izar_spec.is_frozen_validator(state.validators[21])


def orbit_balances(spec):
    """
    32 validators of 32 ETH: the even ones register, the odd ones do not.
    """
    return [spec.MIN_ACTIVATION_BALANCE] * (2 * spec.SLOTS_PER_EPOCH * 2)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=orbit_balances, threshold_fn=activation_threshold)
@spec_test
def test_orbit_paid_and_core_justifies(spec, phases, state):
    """
    16 live validators of equal stake, a core of 8 and an orbit of 4 drawn from
    the other 8: an orbit validator earns twice a core validator's flag rewards
    for the same votes, and only the core's votes justify.
    """
    core_size, orbit_size = 8, 4
    izar_spec = get_izar_spec(phases, CORE_SIZE=core_size, ORBIT_SIZE=orbit_size)
    live = list(range(0, len(state.validators), 2))
    register_xmss_pubkeys(spec, state, live)
    state = upgrade(spec, izar_spec, state)

    # Epoch F, then F + 1 with every attesting validator voting
    state = run_epoch(izar_spec, state)
    attesting_set = izar_spec.get_attesting_set(state, izar_spec.get_current_epoch(state))
    core, orbit = set(attesting_set.core), set(attesting_set.orbit)
    assert len(core) == core_size
    assert len(orbit) == orbit_size
    assert attesting_set.orbit_candidate_count == len(live) - core_size
    outside = set(live) - core - orbit
    state = run_epoch(izar_spec, state)
    previous = izar_spec.get_attesting_set(state, izar_spec.get_previous_epoch(state))
    core, orbit = set(previous.core), set(previous.orbit)
    for flag_index in range(len(izar_spec.PARTICIPATION_FLAG_WEIGHTS)):
        rewards, _ = izar_spec.get_flag_index_deltas(state, flag_index)
        core_reward = rewards[min(core)]
        assert core_reward > 0
        for index in orbit:
            assert rewards[index] == core_reward * previous.orbit_candidate_count // orbit_size
        for index in set(live) - core - orbit:
            assert rewards[index] == 0
    assert len(outside) > 0

    # Target votes of the orbit alone justify nothing; those of the core alone do
    izar_spec.process_slots(
        state, izar_spec.compute_start_slot_at_epoch(izar_spec.get_current_epoch(state) + 1) - 1
    )
    epoch = izar_spec.get_current_epoch(state)
    attesting_set = izar_spec.get_attesting_set(state, epoch)
    justified = state.current_justified_checkpoint.epoch
    assert justified < epoch
    target_flag = izar_spec.add_flag(
        izar_spec.ParticipationFlags(0), izar_spec.TIMELY_TARGET_FLAG_INDEX
    )
    for voters, justifies in ((attesting_set.orbit, False), (attesting_set.core, True)):
        voted = state.copy()
        for index in range(len(voted.validators)):
            voted.current_epoch_participation[index] = izar_spec.ParticipationFlags(0)
        for index in voters:
            voted.current_epoch_participation[index] = target_flag
        izar_spec.process_justification_and_finalization(voted)
        assert (voted.current_justified_checkpoint.epoch == epoch) == justifies
