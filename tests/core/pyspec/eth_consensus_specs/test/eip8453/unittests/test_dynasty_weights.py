"""Dynasty weights, the dual quorum and the departure queue."""

from importlib import import_module
from random import Random

import pytest

from eth_consensus_specs.test import context
from eth_consensus_specs.test.helpers.genesis import create_genesis_state
from eth_consensus_specs.test.helpers.withdrawals import (
    set_compounding_withdrawal_credential_with_balance,
)

pytestmark = pytest.mark.usefixtures("fake_xmss")

ADDRESS = b"\x22" * 20
# A short snapshot cycle, so departures are released after a few dynasties
CYCLE_LENGTH = 4


@pytest.fixture
def spec(preset, monkeypatch):
    spec = import_module(f"eth_consensus_specs.eip8453.{context.DEFAULT_TEST_PRESET}")
    monkeypatch.setattr(spec, "AC_SNAPSHOT_CYCLE_LENGTH", spec.Uint64(CYCLE_LENGTH))
    return spec


@pytest.fixture
def state(spec):
    """
    A state after the upgrade in which every validator may request an exit, a
    partial withdrawal or a consolidation.
    """
    pq = import_module(f"eth_consensus_specs.pq.{context.DEFAULT_TEST_PRESET}")
    pre = create_genesis_state(pq, [pq.MAX_EFFECTIVE_BALANCE] * 64, pq.MAX_EFFECTIVE_BALANCE)
    for index in range(len(pre.validators)):
        set_compounding_withdrawal_credential_with_balance(
            pq,
            pre,
            index,
            effective_balance=pq.MIN_ACTIVATION_BALANCE * 2,
            balance=pq.MIN_ACTIVATION_BALANCE * 2,
            address=ADDRESS,
        )
    state = spec.upgrade_to_eip8453(pre)
    epoch = spec.Epoch(spec.config.SHARD_COMMITTEE_PERIOD)
    state.slot = spec.compute_start_slot_at_epoch(epoch)
    return state


def withdrawal_request(spec, state, index, amount):
    return spec.WithdrawalRequest(
        source_address=ADDRESS,
        validator_pubkey=spec.Bytes48(spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey),
        amount=amount,
    )


def consolidation_request(spec, state, source_index, target_index):
    return spec.ConsolidationRequest(
        source_address=ADDRESS,
        source_pubkey=spec.Bytes48(
            spec.XMSS_DEPOSIT_PREFIX + state.validators[source_index].pubkey
        ),
        target_pubkey=spec.Bytes48(
            spec.XMSS_DEPOSIT_PREFIX + state.validators[target_index].pubkey
        ),
    )


def next_epoch(spec, state):
    state.slot = spec.compute_start_slot_at_epoch(spec.get_current_epoch(state) + 1)
    spec.process_registry_updates(state)


def next_dynasty(spec, state):
    state.slot += 1
    spec.advance_dynasty(state)


def counting_weights(spec, state):
    """
    The weights that count now: those of the previous and the current dynasty,
    and every AC snapshot that can still select.
    """
    weights = [state.previous_dynasty_weights, state.dynasty_weights]
    for snapshot_number in spec.get_selecting_ac_snapshot_numbers(state):
        weights.append(state.ac_snapshots[snapshot_number % len(state.ac_snapshots)].weights)
    return weights


def assert_counting_validators_are_accountable(spec, state):
    """
    Every validator with weight that counts is not released, so it stays active
    while it has weight, and is active and slashable, or already slashed. The
    one exception is an entrant of this dynasty, which is active from the next
    epoch and cannot vote before.
    """
    epoch = spec.get_current_epoch(state)
    for weights in counting_weights(spec, state):
        for index, weight in enumerate(weights):
            if weight == 0:
                continue
            validator = state.validators[index]
            assert validator.exit_epoch >= spec.EXIT_QUEUED_EPOCH
            if validator.activation_epoch == epoch + 1:
                continue
            assert spec.is_active_validator(validator, epoch)
            assert validator.slashed or spec.is_slashable_validator(validator, epoch)


def test_quorum_needs_both_dynasty_weights(spec):
    state = spec.BeaconState()
    for _ in range(4):
        state.validators.append(
            spec.Validator(
                effective_balance=spec.MAX_EFFECTIVE_BALANCE, exit_epoch=spec.FAR_FUTURE_EPOCH
            )
        )
        state.inactivity_scores.append(0)
    # Validator 0 leaves and validator 3 enters
    state.previous_dynasty_weights = spec.DynastyWeights(data=[1, 1, 1, 0])
    state.dynasty_weights = spec.DynastyWeights(data=[0, 1, 1, 1])

    def participation(*indices):
        return spec.HeightParticipation(data=[spec.Boolean(value=i in indices) for i in range(4)])

    # Two thirds of both
    assert spec.has_quorum(state, participation(1, 2))
    # Two thirds of the previous weights only
    assert not spec.has_quorum(state, participation(0, 1))
    # Two thirds of the current weights only
    assert not spec.has_quorum(state, participation(1, 3))
    # A slashed participant does not count toward either quorum
    state.validators[2].slashed = True
    assert not spec.has_quorum(state, participation(1, 2))
    state.validators[2].slashed = False
    # Weight outside both dynasties does not help
    state.dynasty_weights = spec.DynastyWeights(data=[0, 1, 1, 4])
    assert not spec.has_quorum(state, participation(0, 1, 2))


def test_dynasty_switch_captures_entrants_before_activation(spec, state):
    pubkey = spec.XMSSPubkey(b"\x01" * len(state.validators[0].pubkey))
    spec.add_validator_to_registry(
        state, pubkey, spec.Root(), state.validators[0].withdrawal_credentials, spec.Gwei(0)
    )
    entrant = len(state.validators) - 1
    state.validators[entrant].effective_balance = spec.MIN_ACTIVATION_BALANCE
    state.balances[entrant] = spec.MIN_ACTIVATION_BALANCE
    # Its place in the activation queue is finalized
    state.validators[entrant].activation_eligibility_epoch = spec.compute_epoch_at_slot(
        state.finalized_slot
    )
    increments = int(spec.MIN_ACTIVATION_BALANCE // spec.EFFECTIVE_BALANCE_INCREMENT)

    current = state.dynasty_weights.copy()
    upcoming = state.next_dynasty_weights.copy()
    next_dynasty(spec, state)
    assert state.previous_dynasty_weights == current
    assert state.dynasty_weights == upcoming
    assert state.next_dynasty_weights[entrant] == increments
    assert state.validators[entrant].activation_epoch == spec.FAR_FUTURE_EPOCH

    next_dynasty(spec, state)
    epoch = spec.get_current_epoch(state)
    assert state.dynasty_weights[entrant] == increments
    assert state.validators[entrant].activation_epoch == epoch + 1
    # Captured while still eligible, so it keeps its weight in the next dynasty
    assert state.next_dynasty_weights[entrant] == increments
    assert_counting_validators_are_accountable(spec, state)


def test_exit_waits_for_every_selecting_snapshot(spec, state):
    index = 5
    spec.process_withdrawal_request(
        state, withdrawal_request(spec, state, index, spec.FULL_EXIT_REQUEST_AMOUNT)
    )
    validator = state.validators[index]
    assert validator.exit_epoch == spec.EXIT_QUEUED_EPOCH
    churn_epoch = state.pending_departures[0].churn_epoch
    while spec.get_current_epoch(state) < churn_epoch:
        next_epoch(spec, state)

    # Popped on entry to dynasty 1, so the capture on entry to it is the first
    # to leave it out. Snapshots captured at the fork select up to dynasty
    # 2 * CYCLE_LENGTH, the first dynasty of cycle 2, where snapshot 1 still
    # selects the seats of slots in the dynasty before.
    next_dynasty(spec, state)
    assert len(state.pending_departures) == 0
    assert state.popped_departures[0].capture_dynasty == 1
    assert state.next_dynasty_weights[index] == 0
    while state.dynasty < 2 * CYCLE_LENGTH:
        assert validator.exit_epoch == spec.EXIT_QUEUED_EPOCH
        assert spec.is_active_validator(validator, spec.get_current_epoch(state))
        assert_counting_validators_are_accountable(spec, state)
        next_dynasty(spec, state)
    assert validator.exit_epoch == spec.EXIT_QUEUED_EPOCH

    next_dynasty(spec, state)
    exit_epoch = spec.compute_activation_exit_epoch(spec.get_current_epoch(state))
    assert validator.exit_epoch == exit_epoch
    assert (
        validator.withdrawable_epoch == exit_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    assert len(state.popped_departures) == 0


def test_partial_withdrawal_paid_only_after_release(spec, state):
    index = 7
    # The whole balance above the minimum
    amount = spec.MIN_ACTIVATION_BALANCE
    spec.process_withdrawal_request(state, withdrawal_request(spec, state, index, amount))
    assert len(state.pending_partial_withdrawals) == 0
    assert state.validators[index].exit_epoch == spec.FAR_FUTURE_EPOCH
    assert spec.get_pending_balance_to_withdraw(state, index) == amount
    # A second request cannot withdraw the same excess again
    spec.process_withdrawal_request(state, withdrawal_request(spec, state, index, amount))
    assert len(state.pending_departures) == 1

    full = int(state.dynasty_weights[index])
    departing = int(amount // spec.EFFECTIVE_BALANCE_INCREMENT)
    while spec.get_current_epoch(state) < state.pending_departures[0].churn_epoch:
        next_epoch(spec, state)
    next_dynasty(spec, state)
    # The capture after the pop leaves the amount out; the weights in use keep it
    assert state.next_dynasty_weights[index] == full - departing
    assert state.dynasty_weights[index] == full
    assert spec.get_pending_balance_to_withdraw(state, index) == amount

    while len(state.popped_departures) > 0:
        assert len(state.pending_partial_withdrawals) == 0
        next_dynasty(spec, state)
    exit_epoch = spec.compute_activation_exit_epoch(spec.get_current_epoch(state))
    assert list(state.pending_partial_withdrawals) == [
        spec.PendingPartialWithdrawal(
            validator_index=index,
            amount=amount,
            withdrawable_epoch=exit_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY,
        )
    ]
    assert state.validators[index].exit_epoch == spec.FAR_FUTURE_EPOCH
    # Still deducted from captures until paid
    assert state.next_dynasty_weights[index] == full - departing


def test_slashed_validator_exits_outside_the_queue(spec, state):
    index = 9
    spec.initiate_validator_exit(state, index)
    spec.slash_validator(state, index)
    validator = state.validators[index]
    slashing_epoch = spec.get_current_epoch(state)
    withdrawable_epoch = slashing_epoch + spec.EPOCHS_PER_SLASHINGS_VECTOR
    assert validator.exit_epoch == spec.EXIT_QUEUED_EPOCH
    assert validator.withdrawable_epoch == withdrawable_epoch

    while spec.get_current_epoch(state) < state.pending_departures[0].churn_epoch:
        next_epoch(spec, state)
    next_dynasty(spec, state)
    # Dropped from the queue, and left out of the capture
    assert len(state.pending_departures) == 0
    assert len(state.popped_departures) == 0
    assert state.next_dynasty_weights[index] == 0

    while spec.is_selectable_validator(state, index):
        next_epoch(spec, state)
        assert_counting_validators_are_accountable(spec, state)
        next_dynasty(spec, state)
        assert_counting_validators_are_accountable(spec, state)
    # Past its withdrawable epoch, but not withdrawable before it exits
    epoch = spec.Epoch(withdrawable_epoch)
    assert not spec.is_fully_withdrawable_validator(validator, state.balances[index], epoch)

    next_epoch(spec, state)
    assert_counting_validators_are_accountable(spec, state)
    exit_epoch = spec.compute_activation_exit_epoch(spec.get_current_epoch(state))
    assert validator.exit_epoch == exit_epoch
    # The slashings vector sets the withdrawable epoch once
    assert validator.withdrawable_epoch == withdrawable_epoch


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_counting_validators_stay_accountable(spec, state, monkeypatch, seed):
    """
    Random requests, slashings, entrants, epochs and dynasty switches. After
    every step, every validator with weight that counts is active and slashable,
    and released consolidations and partial withdrawals stay ordered by
    withdrawable epoch.
    """
    # The minimal registry has no consolidation churn
    monkeypatch.setattr(
        spec, "get_consolidation_churn_limit", lambda state: spec.MAX_EFFECTIVE_BALANCE_ELECTRA
    )
    rng = Random(seed)
    original_count = len(state.validators)
    entrant_count = 0
    for _ in range(300):
        epoch = spec.get_current_epoch(state)
        candidates = [
            index
            for index in range(original_count)
            if state.validators[index].exit_epoch == spec.FAR_FUTURE_EPOCH
        ]
        action = rng.choice(["exit", "partial", "consolidate", "slash", "enter", "epoch"])
        if rng.random() < 0.5:
            action = "dynasty"
        if action == "exit" and candidates:
            index = rng.choice(candidates)
            spec.process_withdrawal_request(
                state, withdrawal_request(spec, state, index, spec.FULL_EXIT_REQUEST_AMOUNT)
            )
        elif action == "partial" and candidates:
            index = rng.choice(candidates)
            amount = spec.EFFECTIVE_BALANCE_INCREMENT * rng.randint(1, 8)
            spec.process_withdrawal_request(state, withdrawal_request(spec, state, index, amount))
        elif action == "consolidate" and len(candidates) >= 2:
            source_index, target_index = rng.sample(candidates, 2)
            spec.process_consolidation_request(
                state, consolidation_request(spec, state, source_index, target_index)
            )
        elif action == "slash":
            unslashed = [
                index
                for index in range(original_count)
                if spec.is_slashable_validator(state.validators[index], epoch)
            ]
            if unslashed:
                spec.slash_validator(state, rng.choice(unslashed))
        elif action == "enter":
            entrant_count += 1
            pubkey = spec.XMSSPubkey(
                entrant_count.to_bytes(4, "little") * (len(state.validators[0].pubkey) // 4)
            )
            spec.add_validator_to_registry(
                state, pubkey, spec.Root(), state.validators[0].withdrawal_credentials, 0
            )
            entrant = state.validators[len(state.validators) - 1]
            entrant.effective_balance = spec.MIN_ACTIVATION_BALANCE
            state.balances[len(state.validators) - 1] = spec.MIN_ACTIVATION_BALANCE
            entrant.activation_eligibility_epoch = spec.compute_epoch_at_slot(state.finalized_slot)
        elif action == "epoch":
            next_epoch(spec, state)
        elif action == "dynasty":
            next_dynasty(spec, state)

        assert_counting_validators_are_accountable(spec, state)
        # Consolidations of slashed sources are skipped, whatever their epoch
        source_epochs = [
            state.validators[consolidation.source_index].withdrawable_epoch
            for consolidation in state.pending_consolidations
            if not state.validators[consolidation.source_index].slashed
        ]
        assert source_epochs == sorted(source_epochs)
        withdrawal_epochs = [
            withdrawal.withdrawable_epoch for withdrawal in state.pending_partial_withdrawals
        ]
        assert withdrawal_epochs == sorted(withdrawal_epochs)

    # The run reached every path
    released = [
        validator
        for validator in state.validators
        if validator.exit_epoch < spec.EXIT_QUEUED_EPOCH and not validator.slashed
    ]
    slashed_exits = [
        validator
        for validator in state.validators
        if validator.exit_epoch < spec.EXIT_QUEUED_EPOCH and validator.slashed
    ]
    assert len(released) > 0
    assert len(slashed_exits) > 0
    assert len(state.pending_partial_withdrawals) > 0
    assert len(state.pending_consolidations) > 0
    entrants = state.validators[original_count:]
    assert any(validator.activation_epoch < spec.FAR_FUTURE_EPOCH for validator in entrants)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_lookahead_proposers_have_not_exited(spec, state, seed):
    """
    Random exits, epochs and dynasty switches. The proposer lookahead can name a
    validator that was released since, drawn from a snapshot that no longer
    selects. Every validator it names is still active in the epoch of its slot.
    """
    rng = Random(seed)
    epoch = spec.get_current_epoch(state)
    state.proposer_lookahead = spec.ProposerLookahead(
        data=list(spec.get_beacon_proposer_indices(state, epoch))
        + list(spec.get_beacon_proposer_indices(state, epoch + 1))
    )
    released_proposer_count = 0
    for _ in range(600):
        action = rng.choice(["exit", "epoch", "dynasty", "dynasty"])
        candidates = [
            index
            for index, validator in enumerate(state.validators)
            if validator.exit_epoch == spec.FAR_FUTURE_EPOCH
        ]
        if action == "exit" and len(candidates) > 8:
            index = rng.choice(candidates)
            spec.process_withdrawal_request(
                state, withdrawal_request(spec, state, index, spec.FULL_EXIT_REQUEST_AMOUNT)
            )
        elif action == "epoch":
            spec.process_proposer_lookahead(state)
            next_epoch(spec, state)
        elif action == "dynasty":
            spec.advance_dynasty(state)

        epoch = spec.get_current_epoch(state)
        for offset, index in enumerate(state.proposer_lookahead):
            validator = state.validators[index]
            slot_epoch = spec.Epoch(epoch + offset // int(spec.SLOTS_PER_EPOCH))
            assert spec.is_active_validator(validator, slot_epoch)
            if validator.exit_epoch < spec.EXIT_QUEUED_EPOCH:
                released_proposer_count += 1

    # The run reached lookaheads that name a released validator
    assert released_proposer_count > 0
