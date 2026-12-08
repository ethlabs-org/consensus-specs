from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.deposits import prepare_pending_deposit
from eth_consensus_specs.test.helpers.pq.reserve import (
    add_entrant,
    finalize_entry,
    move_to_reserve,
    set_fork_in_past,
)
from eth_consensus_specs.test.helpers.withdrawals import (
    set_compounding_withdrawal_credential_with_balance,
)

# Minimal genesis has 64 validators; the cap leaves room for the reserve
CAP = 60


def eth(spec, amount):
    return amount * spec.EFFECTIVE_BALANCE_INCREMENT


def set_compounding(spec, state, index, eth_amount):
    set_compounding_withdrawal_credential_with_balance(
        spec,
        state,
        index,
        effective_balance=eth(spec, eth_amount),
        balance=eth(spec, eth_amount),
    )


def add_pending_consolidation(spec, state, source_index, target_index):
    """
    A pending consolidation of ``source_index``, withdrawable now, into
    ``target_index``.
    """
    source = state.validators[source_index]
    source.exit_epoch = spec.get_current_epoch(state)
    source.withdrawable_epoch = spec.get_current_epoch(state)
    state.pending_consolidations.append(
        spec.PendingConsolidation(source_index=source_index, target_index=target_index)
    )


def top_up(spec, state, index, eth_amount):
    spec.apply_pending_deposit(state, prepare_pending_deposit(spec, index, eth(spec, eth_amount)))


@with_phases([PQ])
@spec_state_test
def test_consolidation_crosses_to_pq_cap(spec, state):
    set_compounding(spec, state, 0, 2048)
    assert spec.get_max_effective_balance(state.validators[0]) == spec.MAX_EFFECTIVE_BALANCE_ELECTRA
    add_pending_consolidation(spec, state, 1, 0)

    spec.process_pending_consolidations(state)

    target = state.validators[0]
    assert state.balances[0] == eth(spec, 2080)
    assert target.effective_balance == eth(spec, 2080)
    assert spec.get_max_effective_balance(target) == spec.MAX_EFFECTIVE_BALANCE_PQ
    spec.process_effective_balance_updates(state)
    assert state.validators[0].effective_balance == eth(spec, 2080)
    assert not spec.is_partially_withdrawable_validator(state.validators[0], state.balances[0])


@with_phases([PQ])
@spec_state_test
def test_consolidation_below_cap_does_not_cross(spec, state):
    set_compounding(spec, state, 0, 2000)
    add_pending_consolidation(spec, state, 1, 0)

    spec.process_pending_consolidations(state)

    target = state.validators[0]
    assert state.balances[0] == eth(spec, 2032)
    assert target.effective_balance == eth(spec, 2000)
    assert spec.get_max_effective_balance(target) == spec.MAX_EFFECTIVE_BALANCE_ELECTRA


@with_phases([PQ])
@spec_state_test
def test_large_compounding_deposit_starts_above_cap(spec, state):
    index = add_entrant(spec, state, 4096)
    assert state.validators[index].effective_balance == eth(spec, 4096)
    # A deposit above the PQ cap starts at the PQ cap
    index = add_entrant(spec, state, 10000)
    assert state.validators[index].effective_balance == spec.MAX_EFFECTIVE_BALANCE_PQ
    # Without compounding credentials, the cap stays the activation balance
    index = add_entrant(spec, state, 4096, compounding=False)
    assert state.validators[index].effective_balance == spec.MIN_ACTIVATION_BALANCE


@with_phases([PQ])
@spec_state_test
def test_top_up_crosses_to_pq_cap(spec, state):
    set_compounding(spec, state, 0, 2048)

    top_up(spec, state, 0, 1024)

    validator = state.validators[0]
    assert validator.effective_balance == eth(spec, 3072)
    assert spec.get_max_effective_balance(validator) == spec.MAX_EFFECTIVE_BALANCE_PQ
    # Further top-ups grow it up to the PQ cap only
    top_up(spec, state, 0, 8192)
    assert state.validators[0].effective_balance == spec.MAX_EFFECTIVE_BALANCE_PQ
    assert spec.is_partially_withdrawable_validator(state.validators[0], state.balances[0])


@with_phases([PQ])
@spec_state_test
def test_minimum_top_up_crosses_to_pq_cap(spec, state):
    """
    Any top-up that takes the balance above ``MAX_EFFECTIVE_BALANCE_ELECTRA``
    crosses, so a validator at the cap opts in with a small deposit.
    """
    set_compounding(spec, state, 0, 2048)

    top_up(spec, state, 0, 1)

    assert state.validators[0].effective_balance == eth(spec, 2049)
    assert spec.get_max_effective_balance(state.validators[0]) == spec.MAX_EFFECTIVE_BALANCE_PQ


@with_phases([PQ])
@spec_state_test
def test_top_up_raises_by_at_most_its_amount(spec, state):
    """
    Balance left above the cap from earlier, which the sweep has not yet
    withdrawn, does not enter with a small top-up.
    """
    set_compounding(spec, state, 0, 2048)
    state.balances[0] = eth(spec, 2148)

    top_up(spec, state, 0, 1)

    assert state.balances[0] == eth(spec, 2149)
    assert state.validators[0].effective_balance == eth(spec, 2049)
    assert spec.get_max_effective_balance(state.validators[0]) == spec.MAX_EFFECTIVE_BALANCE_PQ


@with_phases([PQ])
@spec_state_test
def test_top_up_never_lowers_effective_balance(spec, state):
    """
    A validator above the Electra cap whose balance dipped just below its
    effective balance keeps it on a small top-up, as hysteresis would.
    """
    set_compounding(spec, state, 0, 4000)
    state.balances[0] = eth(spec, 4000) - spec.EFFECTIVE_BALANCE_INCREMENT // 10

    spec.apply_pending_deposit(
        state, prepare_pending_deposit(spec, 0, spec.EFFECTIVE_BALANCE_INCREMENT // 20)
    )

    assert state.validators[0].effective_balance == eth(spec, 4000)


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_reserve_validator_does_not_cross(spec, state):
    """
    A validator of the reserve that is not a refill candidate keeps its
    effective balance through a top-up and a consolidation requested before
    the fork, so the sweep withdraws the excess.
    """
    set_fork_in_past(spec, state)
    move_to_reserve(spec, state, 1, registered=False)
    set_compounding(spec, state, 1, 2048)
    assert spec.is_unscheduled_reserve_validator(state.validators[1])
    assert not spec.is_refill_candidate(state, state.validators[1])

    top_up(spec, state, 1, 1024)
    add_pending_consolidation(spec, state, 2, 1)
    spec.process_pending_consolidations(state)
    spec.process_effective_balance_updates(state)

    validator = state.validators[1]
    assert state.balances[1] > eth(spec, 2048 + 1024 + 31)
    assert validator.effective_balance == eth(spec, 2048)
    assert spec.get_max_effective_balance(validator) == eth(spec, 2048)
    assert spec.is_partially_withdrawable_validator(validator, state.balances[1])


@with_phases([PQ])
@spec_state_test
def test_replaced_validator_does_not_cross(spec, state):
    """
    A validator being replaced is still active, so it can be the target of a
    consolidation, but its effective balance does not grow.
    """
    set_compounding(spec, state, 1, 2048)
    validator = state.validators[1]
    validator.activation_eligibility_epoch = spec.get_current_epoch(state) + 1
    assert spec.is_replaced_validator(validator)
    assert spec.is_active_validator(validator, spec.get_current_epoch(state))

    top_up(spec, state, 1, 1024)
    add_pending_consolidation(spec, state, 2, 1)
    spec.process_pending_consolidations(state)
    spec.process_effective_balance_updates(state)

    validator = state.validators[1]
    assert state.balances[1] == eth(spec, 2048 + 1024 + 32)
    assert validator.effective_balance == eth(spec, 2048)
    assert spec.get_max_effective_balance(validator) == eth(spec, 2048)
    assert spec.is_partially_withdrawable_validator(validator, state.balances[1])


@with_phases([PQ])
@spec_state_test
def test_sweep_threshold_follows_cap(spec, state):
    # Above 2048 ETH, the excess is withdrawable only at the PQ cap
    set_compounding(spec, state, 0, 4096)
    assert not spec.is_partially_withdrawable_validator(
        state.validators[0], state.balances[0] + eth(spec, 1)
    )
    set_compounding(spec, state, 0, 8192)
    assert spec.is_partially_withdrawable_validator(
        state.validators[0], state.balances[0] + eth(spec, 1)
    )
    # At 2048 ETH, the excess is still withdrawable above it
    set_compounding(spec, state, 1, 2048)
    assert spec.is_partially_withdrawable_validator(
        state.validators[1], state.balances[1] + eth(spec, 1)
    )
    # Rewards alone do not cross: the effective balance stays at 2048 ETH
    state.balances[1] += eth(spec, 2)
    spec.process_effective_balance_updates(state)
    assert state.validators[1].effective_balance == eth(spec, 2048)


@with_phases([PQ])
@spec_state_test
def test_falling_to_cap_loses_pq_cap(spec, state):
    set_compounding(spec, state, 0, 4096)
    state.balances[0] = eth(spec, 2040)
    spec.process_effective_balance_updates(state)
    assert state.validators[0].effective_balance == eth(spec, 2040)
    assert spec.get_max_effective_balance(state.validators[0]) == spec.MAX_EFFECTIVE_BALANCE_ELECTRA
    # Its balance growing back above 2048 ETH by rewards does not cross again
    state.balances[0] = eth(spec, 2100)
    spec.process_effective_balance_updates(state)
    assert state.validators[0].effective_balance == eth(spec, 2048)
    assert spec.is_partially_withdrawable_validator(state.validators[0], state.balances[0])


@with_phases([PQ])
@spec_state_test
def test_balance_weighted_selection_proportional_above_2048(spec, state):
    """
    A validator at the PQ cap is accepted at every draw, one at half of it at
    about half of its draws, and one at 2048 ETH at about a quarter.
    """
    set_compounding(spec, state, 0, 8192)
    set_compounding(spec, state, 1, 4096)
    set_compounding(spec, state, 2, 2048)
    indices = [spec.ValidatorIndex(index) for index in (0, 1, 2)]
    size = 1400
    selected = spec.compute_balance_weighted_selection(
        state, indices, spec.Bytes32(b"\x42" * 32), size=size, shuffle_indices=False
    )
    counts = [selected.count(index) for index in indices]
    assert 1.6 < counts[0] / counts[1] < 2.5
    assert 3.2 < counts[0] / counts[2] < 5.0


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_seat_ranking_above_2048(spec, state):
    """
    Seat candidates above 2048 ETH rank first, without underflow, and an
    entrant above 2048 ETH replaces the smallest active validator.
    """
    set_fork_in_past(spec, state)
    for index in (1, 2, 3, 4):
        move_to_reserve(spec, state, index)
    set_compounding(spec, state, 5, 8192)
    entrant = add_entrant(spec, state, 4096)
    finalize_entry(spec, state, entrant)

    top = spec.get_top_seat_candidates(state)
    assert list(top[:2]) == [5, entrant]

    spec.process_registry_updates(state)

    validator = state.validators[entrant]
    assert spec.get_current_epoch(state) < validator.activation_epoch < spec.FAR_FUTURE_EPOCH
    assert state.validators[63].activation_eligibility_epoch == validator.activation_epoch
    # Once scheduled, its effective balance keeps the PQ cap
    assert spec.get_max_effective_balance(validator) == spec.MAX_EFFECTIVE_BALANCE_PQ


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_refill_top_up_bid_keeps_stored_cap(spec, state):
    """
    A top-up to a refill candidate at 2048 ETH bids at most 2048 ETH: its
    effective balance does not grow, so it does not cross, and once it is
    activated its cap is 2048 ETH, so the sweep withdraws the excess.
    """
    set_fork_in_past(spec, state)
    move_to_reserve(spec, state, 1)
    set_compounding(spec, state, 1, 2048)
    assert spec.is_refill_candidate(state, state.validators[1])

    top_up(spec, state, 1, 4096)

    validator = state.validators[1]
    assert spec.get_current_epoch(state) < validator.activation_epoch < spec.FAR_FUTURE_EPOCH
    assert validator.effective_balance == eth(spec, 2048)
    spec.process_effective_balance_updates(state)
    assert state.validators[1].effective_balance == eth(spec, 2048)
    assert spec.is_partially_withdrawable_validator(state.validators[1], state.balances[1])


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_refill_top_up_bid_above_2048(spec, state):
    """
    A replaced validator that left the active set above 2048 ETH keeps the PQ
    cap in its bid, and once activated its effective balance grows to it.
    """
    set_fork_in_past(spec, state)
    set_compounding(spec, state, 20, 4096)
    state.validators[20].activation_eligibility_epoch = spec.get_current_epoch(state) - 1
    assert spec.is_refill_candidate(state, state.validators[20])

    top_up(spec, state, 20, 8192)

    validator = state.validators[20]
    assert spec.get_current_epoch(state) < validator.activation_epoch < spec.FAR_FUTURE_EPOCH
    assert not spec.is_replaced_validator(validator)
    assert validator.effective_balance == eth(spec, 4096)
    spec.process_effective_balance_updates(state)
    assert state.validators[20].effective_balance == spec.MAX_EFFECTIVE_BALANCE_PQ
