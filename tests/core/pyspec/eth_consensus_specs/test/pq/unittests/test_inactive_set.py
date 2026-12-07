from eth_consensus_specs.test.context import (
    spec_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import get_valid_attestation
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.keys import get_vrf_root, pubkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.seats import (
    get_unseated_indices,
    seated_participants_for_share,
    set_participation,
)
from eth_consensus_specs.test.helpers.state import next_epoch, next_slots
from eth_consensus_specs.test.pq.block_processing.test_process_attestation_seats import (
    get_expected_proposer_reward_and_payment_weight,
)

SLOW_MAINNET = "seat draws are slow with the mainnet seat count"
ADDRESS = b"\x22" * 20


def move_to_inactive_set(spec, state, index, prefix=None):
    """
    Make the validator at ``index`` look as the fork leaves a validator it
    moves to the inactive set: keys derived from its BLS public key, an
    execution withdrawal address, exited at the current epoch and with no
    withdrawable epoch. Record the inactive set's total as the fork does.
    """
    if prefix is None:
        prefix = spec.COMPOUNDING_WITHDRAWAL_PREFIX
    bls_pubkey = pubkeys[index]
    validator = state.validators[index]
    validator.pubkey = spec.compute_legacy_xmss_pubkey(bls_pubkey)
    validator.vrf_root = spec.compute_legacy_vrf_root(bls_pubkey)
    validator.withdrawal_credentials = prefix + b"\x00" * 11 + ADDRESS
    validator.exit_epoch = spec.get_current_epoch(state)
    validator.withdrawable_epoch = spec.FAR_FUTURE_EPOCH
    state.inactive_set_balance = spec.get_total_inactive_set_balance(
        state, spec.get_current_epoch(state)
    )


def move_unseated_to_inactive_set(spec, state, count=1):
    """
    Move ``count`` validators without a seat to the inactive set. Return their indices.
    """
    indices = get_unseated_indices(spec, state, spec.get_current_epoch(state))[:count]
    for index in indices:
        move_to_inactive_set(spec, state, index)
    return indices


def full_exit_request(spec, state, index, source_address=ADDRESS, amount=None):
    """
    A withdrawal request naming the key the validator at ``index`` has.
    """
    if amount is None:
        amount = spec.FULL_EXIT_REQUEST_AMOUNT
    return spec.WithdrawalRequest(
        source_address=source_address,
        validator_pubkey=spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey,
        amount=amount,
    )


def credit(spec, state, index, participating, total):
    """
    The reward of a validator that has every flag, on ``index``'s own
    balance, per flag: what an active validator without a seat earns.
    """
    base = int(spec.get_base_reward(state, index))
    if spec.is_in_inactivity_leak(state):
        return [0, 0, 0]
    denominator = int(spec.WEIGHT_DENOMINATOR)
    return [
        base * int(weight) // denominator * participating // total
        for weight in spec.PARTICIPATION_FLAG_WEIGHTS
    ]


def process_rewards(spec, state, participants):
    """
    Give ``participants`` every flag for the previous epoch, process rewards
    and return every validator's balance change and the participating and
    total seat weight.
    """
    previous_epoch = spec.get_previous_epoch(state)
    set_participation(spec, state, previous_epoch, participants)
    spec.process_inactivity_updates(state)
    weights = spec.get_seat_weights(state, previous_epoch)
    total = int(spec.get_total_seat_weight(state, previous_epoch))
    participating = sum(int(weights[index]) for index in participants)
    balances = [int(balance) for balance in state.balances]
    spec.process_rewards_and_penalties(state)
    deltas = [int(state.balances[i]) - balances[i] for i in range(len(state.validators))]
    return deltas, participating, total


def assert_inactive_set_share(spec, inactive_delta, unseated_delta):
    """
    A validator in the inactive set earns each of the three flag credits of an active
    validator without a seat of the same balance, less ``1 /
    INACTIVE_SET_REWARD_QUOTIENT`` of it rounded down, so strictly less overall.
    """
    quotient = int(spec.config.INACTIVE_SET_REWARD_QUOTIENT)
    assert inactive_delta < unseated_delta
    # Each flag gives up its credit // quotient, so 3 flags lose under 3 more
    assert -3 * quotient < quotient * (unseated_delta - inactive_delta) - unseated_delta <= 0


def unseated_active_like(spec, state, epoch, index):
    return [
        other
        for other in get_unseated_indices(spec, state, epoch)
        if state.validators[other].effective_balance == state.validators[index].effective_balance
    ]


def check_inactive_set_pay(spec, state, numerator, denominator):
    inactive = move_unseated_to_inactive_set(spec, state, 2)
    next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    for index in inactive:
        assert spec.is_in_inactive_set(state.validators[index], previous_epoch)
    unseated_active = unseated_active_like(spec, state, previous_epoch, inactive[0])
    assert len(unseated_active) > 0
    participants = seated_participants_for_share(
        spec, state, previous_epoch, numerator, denominator
    )

    deltas, participating, total = process_rewards(spec, state, participants)

    for index in inactive:
        expected = sum(
            amount - amount // int(spec.config.INACTIVE_SET_REWARD_QUOTIENT)
            for amount in credit(spec, state, index, participating, total)
        )
        assert deltas[index] == expected > 0
        assert_inactive_set_share(spec, deltas[index], deltas[unseated_active[0]])


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_inactive_set_paid_credit_full_participation(spec, state):
    check_inactive_set_pay(spec, state, 1, 1)
    yield "post", state


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_inactive_set_paid_credit_partial_participation(spec, state):
    check_inactive_set_pay(spec, state, 3, 4)
    yield "post", state


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_inactive_set_paid_credit_low_participation(spec, state):
    check_inactive_set_pay(spec, state, 1, 2)
    yield "post", state


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_inactive_set_unpaid_and_unscored_in_leak(spec, state):
    inactive = move_unseated_to_inactive_set(spec, state, 2)
    for _ in range(int(spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY) + 3):
        next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    scores = [int(state.inactivity_scores[index]) for index in inactive]
    previous_epoch = spec.get_previous_epoch(state)
    participants = seated_participants_for_share(spec, state, previous_epoch, 1, 2)

    deltas, _, _ = process_rewards(spec, state, participants)

    for index, score in zip(inactive, scores, strict=True):
        assert deltas[index] == 0
        assert int(state.inactivity_scores[index]) == score
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_inactive_set_marker(spec, state):
    """
    In the inactive set means exited, unslashed and with no withdrawable epoch, from the
    exit epoch on and with no end.
    """
    (index,) = move_unseated_to_inactive_set(spec, state)
    validator = state.validators[index]
    exit_epoch = validator.exit_epoch
    for epoch in (exit_epoch, exit_epoch + 1, spec.Epoch(2**40)):
        assert spec.is_in_inactive_set(validator, epoch)
        assert not spec.is_active_validator(validator, epoch)
        assert not spec.is_fully_withdrawable_validator(validator, state.balances[index], epoch)
    assert index not in spec.get_active_validator_indices(state, spec.get_current_epoch(state))
    if exit_epoch > 0:
        assert not spec.is_in_inactive_set(validator, exit_epoch - 1)
    # Not before its exit epoch, where it is still active
    later = validator.copy()
    later.exit_epoch = exit_epoch + 3
    assert not spec.is_in_inactive_set(later, exit_epoch + 2)
    assert spec.is_active_validator(later, exit_epoch + 2)
    # Not once slashed
    slashed = validator.copy()
    slashed.slashed = True
    assert not spec.is_in_inactive_set(slashed, exit_epoch)
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_only_fork_moves_to_inactive_set(spec, state):
    """
    No exit after the fork moves a validator to the inactive set: an exit, a slashing and
    a validator created by a legacy deposit all get a withdrawable epoch, and
    a validator created by a registered deposit is not exited.
    """
    current_epoch = spec.get_current_epoch(state)
    exited, slashed = get_unseated_indices(spec, state, current_epoch)[:2]
    state.validators[exited].withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    spec.initiate_validator_exit(state, exited)
    spec.slash_validator(state, slashed)
    count = len(state.validators)
    for deposit_pubkey in (spec.XMSS_DEPOSIT_PREFIX + xmss_pubkeys[-1], pubkeys[-2]):
        spec.apply_pending_deposit(
            state,
            spec.PendingDeposit(
                pubkey=deposit_pubkey,
                withdrawal_credentials=spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS,
                amount=spec.MIN_ACTIVATION_BALANCE,
                signature=get_vrf_root(len(pubkeys) - 1) + b"\x00" * 64,
                slot=state.slot,
            ),
        )
    assert len(state.validators) == count + 2

    assert state.validators[count].exit_epoch == spec.FAR_FUTURE_EPOCH
    for index in (exited, slashed, count + 1):
        assert state.validators[index].withdrawable_epoch != spec.FAR_FUTURE_EPOCH
    for index in (exited, slashed, count, count + 1):
        validator = state.validators[index]
        for epoch in (current_epoch, spec.Epoch(current_epoch + 10)):
            assert not spec.is_in_inactive_set(validator, epoch)
    assert spec.get_inactive_set_indices(state, spec.Epoch(current_epoch + 10)) == []
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_inactive_set_effective_balance_frozen(spec, state):
    next_epoch(spec, state)
    # In the inactive set from the current epoch, still active in the previous one
    (index,) = move_unseated_to_inactive_set(spec, state)
    effective_balance = state.validators[index].effective_balance
    state.balances[index] += 5 * spec.EFFECTIVE_BALANCE_INCREMENT

    spec.process_effective_balance_updates(state)

    assert state.validators[index].effective_balance == effective_balance
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_inactive_set_eth1_excess_skimmed(spec, state):
    # A 0x01 validator in the inactive set stays at the minimum effective balance, so its
    # rewards and top-ups above it are still withdrawn
    (index,) = move_unseated_to_inactive_set(spec, state)
    validator = state.validators[index]
    validator.withdrawal_credentials = spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    validator.effective_balance = spec.MIN_ACTIVATION_BALANCE
    balance = spec.MIN_ACTIVATION_BALANCE + spec.Gwei(3 * 10**9)
    state.balances[index] = balance

    spec.process_effective_balance_updates(state)

    assert state.validators[index].effective_balance == spec.MIN_ACTIVATION_BALANCE
    assert spec.is_partially_withdrawable_validator(state.validators[index], balance)
    yield "post", state


def append_deposit(spec, state, index, amount):
    state.pending_deposits.append(
        spec.PendingDeposit(
            pubkey=spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey,
            withdrawal_credentials=state.validators[index].withdrawal_credentials,
            amount=amount,
            signature=spec.Bytes96(),
            slot=spec.GENESIS_SLOT,
        )
    )


@with_phases([PQ])
@spec_state_test
def test_deposit_to_inactive_set_applied_not_postponed(spec, state):
    (index,) = move_unseated_to_inactive_set(spec, state)
    amount = spec.Gwei(2 * 10**9)
    append_deposit(spec, state, index, amount)
    balance = state.balances[index]
    effective_balance = state.validators[index].effective_balance

    spec.process_pending_deposits(state)
    spec.process_effective_balance_updates(state)

    assert len(state.pending_deposits) == 0
    assert state.balances[index] == balance + amount
    assert state.validators[index].effective_balance == effective_balance
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_deposit_to_inactive_set_consumes_churn(spec, state):
    # It waits for activation churn as one for an active validator does
    (index,) = move_unseated_to_inactive_set(spec, state)
    churn = spec.get_activation_churn_limit(state)
    append_deposit(spec, state, index, churn + spec.EFFECTIVE_BALANCE_INCREMENT)
    balance = state.balances[index]

    spec.process_pending_deposits(state)

    assert len(state.pending_deposits) == 1
    assert state.balances[index] == balance
    assert state.deposit_balance_to_consume == churn
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_deposit_to_inactive_set_applied_after_any_time(spec, state):
    # With no end to the inactive set, a postponed deposit would wait for ever
    (index,) = move_unseated_to_inactive_set(spec, state)
    state.slot = spec.compute_start_slot_at_epoch(spec.Epoch(10**6))
    state.finalized_checkpoint = spec.Checkpoint(epoch=spec.Epoch(10**6 - 2))
    append_deposit(spec, state, index, spec.Gwei(10**9))
    balance = state.balances[index]

    spec.process_pending_deposits(state)

    assert len(state.pending_deposits) == 0
    assert state.balances[index] == balance + spec.Gwei(10**9)
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_consolidation_into_inactive_set_target(spec, state):
    """
    A consolidation queued before the fork into a validator the fork moves to
    the inactive set still moves the source's balance, without raising the
    target's pay.
    """
    source, target = get_unseated_indices(spec, state, spec.get_current_epoch(state))[:2]
    move_to_inactive_set(spec, state, target)
    spec.initiate_validator_exit(state, source)
    state.pending_consolidations.append(
        spec.PendingConsolidation(source_index=source, target_index=target)
    )
    state.slot = spec.compute_start_slot_at_epoch(state.validators[source].withdrawable_epoch)
    amount = state.validators[source].effective_balance
    balance = state.balances[target]
    effective_balance = state.validators[target].effective_balance

    spec.process_pending_consolidations(state)
    spec.process_effective_balance_updates(state)

    assert len(state.pending_consolidations) == 0
    assert state.balances[target] == balance + amount
    assert state.validators[target].effective_balance == effective_balance
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_inactive_set_full_exit(spec, state):
    (index,) = move_unseated_to_inactive_set(spec, state)
    state.slot = spec.compute_start_slot_at_epoch(spec.Epoch(1000))
    current_epoch = spec.get_current_epoch(state)
    earliest_exit_epoch = state.earliest_exit_epoch
    exit_balance_to_consume = state.exit_balance_to_consume

    spec.process_withdrawal_request(state, full_exit_request(spec, state, index))

    # No exit churn is consumed
    assert state.earliest_exit_epoch == earliest_exit_epoch
    assert state.exit_balance_to_consume == exit_balance_to_consume

    validator = state.validators[index]
    assert validator.withdrawable_epoch == (
        current_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY_PQ
    )
    assert not spec.is_in_inactive_set(validator, current_epoch)
    assert index not in spec.get_inactive_set_indices(state, current_epoch)
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_inactive_set_full_exit_not_postponed_by_seats(spec, state):
    """
    Exits of seat holders wait for rotation, but one from the inactive set is
    never postponed: the validator has already exited, so even a seat in the
    newest dynasty would not make it active again.
    """
    (index,) = move_unseated_to_inactive_set(spec, state)
    spec.process_withdrawal_request(state, full_exit_request(spec, state, index))
    exit_epoch = state.validators[index].exit_epoch
    withdrawable_epoch = state.validators[index].withdrawable_epoch
    state.previous_dynasty_seats[0] = index
    state.current_dynasty_seats[0] = index

    spec.process_seated_exits(state)

    assert state.validators[index].exit_epoch == exit_epoch
    assert state.validators[index].withdrawable_epoch == withdrawable_epoch
    yield "post", state


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_seat_charge_on_active_stake_only(spec, state):
    """
    The inactive set's stake raises no seat holder's miss charge: the charge
    splits the base reward of active increments only, with the per-increment
    base reward taken over the active and inactive sets together.
    """
    move_unseated_to_inactive_set(spec, state, 8)
    next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    participants = seated_participants_for_share(spec, state, previous_epoch, 1, 2)
    weights = spec.get_seat_weights(state, previous_epoch)
    missing = next(
        index
        for index in spec.get_signer_indices(state, previous_epoch)
        if index not in participants and weights[index] > 0
    )
    set_participation(spec, state, previous_epoch, participants)
    flag_index = spec.TIMELY_TARGET_FLAG_INDEX
    weight = int(spec.PARTICIPATION_FLAG_WEIGHTS[flag_index])
    denominator = int(spec.WEIGHT_DENOMINATOR)
    total = int(spec.get_total_seat_weight(state, previous_epoch))
    participating = sum(int(weights[index]) for index in participants)
    increment = int(spec.EFFECTIVE_BALANCE_INCREMENT)
    active_balance = int(spec.get_total_active_balance(state))
    inactive_balance = int(state.inactive_set_balance)
    assert inactive_balance > 0
    per_increment = (
        increment
        * int(spec.BASE_REWARD_FACTOR)
        // int(spec.integer_squareroot(active_balance + inactive_balance))
    )

    def charge(increments):
        seat_base_reward = per_increment * increments * int(weights[missing]) // total
        return (
            seat_base_reward * weight // denominator * participating // total
            + seat_base_reward * weight // denominator
        )

    _, penalties = spec.get_flag_index_deltas(state, flag_index)

    assert int(penalties[missing]) == charge(active_balance // increment)
    assert charge(active_balance // increment) != charge(
        (active_balance + inactive_balance) // increment
    )
    yield "post", state


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_seat_holders_never_drawn_from_inactive_set(spec, state):
    for index in range(1, len(state.validators)):
        move_to_inactive_set(spec, state, index)

    holders = spec.compute_seat_holders(
        state, spec.get_current_epoch(state), spec.config.SEAT_COUNT
    )

    assert set(holders) == {0}
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_inactive_set_full_exit_twice_ignored(spec, state):
    (index,) = move_unseated_to_inactive_set(spec, state)
    spec.process_withdrawal_request(state, full_exit_request(spec, state, index))
    next_epoch(spec, state)
    pre = state.copy()

    spec.process_withdrawal_request(state, full_exit_request(spec, state, index))

    assert state == pre
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_inactive_set_partial_withdrawal_ignored(spec, state):
    (index,) = move_unseated_to_inactive_set(spec, state)
    pre = state.copy()

    spec.process_withdrawal_request(
        state, full_exit_request(spec, state, index, amount=spec.Gwei(10**9))
    )

    assert state == pre
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_inactive_set_full_exit_wrong_source_ignored(spec, state):
    (index,) = move_unseated_to_inactive_set(spec, state)
    pre = state.copy()

    spec.process_withdrawal_request(
        state, full_exit_request(spec, state, index, source_address=b"\x33" * 20)
    )

    assert state == pre
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_inactive_set_full_exit_by_bls_pubkey_ignored(spec, state):
    # A request must name the XMSS key derived from the BLS key, not the BLS key
    (index,) = move_unseated_to_inactive_set(spec, state)
    pre = state.copy()
    request = spec.WithdrawalRequest(
        source_address=ADDRESS,
        validator_pubkey=pubkeys[index],
        amount=spec.FULL_EXIT_REQUEST_AMOUNT,
    )

    spec.process_withdrawal_request(state, request)

    assert state == pre
    yield "post", state


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_validator_leaving_inactive_set_unpaid(spec, state):
    (index,) = move_unseated_to_inactive_set(spec, state)
    next_epoch(spec, state)
    spec.process_withdrawal_request(state, full_exit_request(spec, state, index))
    next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)

    deltas, _, _ = process_rewards(spec, state, spec.get_signer_indices(state, previous_epoch))

    assert deltas[index] == 0
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_base_reward_counts_inactive_set_stake(spec, state):
    """
    Base rewards follow the curve over the active and inactive sets together,
    so moving validators to the inactive set leaves every other validator's
    base reward unchanged.
    """
    before = int(spec.get_base_reward_per_increment(state))
    unseated = get_unseated_indices(spec, state, spec.get_current_epoch(state))
    active_index = unseated[-1]
    base_reward = int(spec.get_base_reward(state, active_index))
    inactive = unseated[:4]
    for index in inactive:
        move_to_inactive_set(spec, state, index)
    inactive_balance = sum(int(state.validators[index].effective_balance) for index in inactive)
    active_balance = int(spec.get_total_active_balance(state))

    assert int(state.inactive_set_balance) == inactive_balance
    assert int(spec.get_base_reward_per_increment(state)) == (
        int(spec.EFFECTIVE_BALANCE_INCREMENT)
        * int(spec.BASE_REWARD_FACTOR)
        // int(spec.integer_squareroot(active_balance + inactive_balance))
    )
    assert int(spec.get_base_reward_per_increment(state)) == before
    assert int(spec.get_base_reward(state, active_index)) == base_reward
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_base_reward_drops_inactive_set_stake_after_exit(spec, state):
    """
    A full exit leaves the base reward unchanged until the epoch ends, then
    takes the validator's stake out from under the curve.
    """
    (index,) = move_unseated_to_inactive_set(spec, state)
    inactive_balance = int(state.inactive_set_balance)
    active_index = get_unseated_indices(spec, state, spec.get_current_epoch(state))[-1]
    base_reward = int(spec.get_base_reward(state, active_index))

    spec.process_withdrawal_request(state, full_exit_request(spec, state, index))

    assert int(state.inactive_set_balance) == inactive_balance
    assert int(spec.get_base_reward(state, active_index)) == base_reward

    spec.process_inactive_set_balance_update(state)

    assert int(state.inactive_set_balance) == (
        inactive_balance - int(state.validators[index].effective_balance)
    )
    # Less stake under the curve, so every active validator's base reward rises
    assert int(spec.get_base_reward(state, active_index)) > base_reward
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_epoch_transition_records_inactive_set_exit(spec, state):
    (index,) = move_unseated_to_inactive_set(spec, state)
    inactive_balance = int(state.inactive_set_balance)
    spec.process_withdrawal_request(state, full_exit_request(spec, state, index))

    next_epoch(spec, state)

    assert int(state.inactive_set_balance) == (
        inactive_balance - int(state.validators[index].effective_balance)
    )
    yield "post", state


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_inactive_set_full_exit_then_attestation_same_epoch(spec, state):
    """
    An attestation included after a full exit from the inactive set, in the
    same epoch, pays the proposer what it would have without the exit, so
    clients can keep base rewards for the whole epoch.
    """
    (index,) = move_unseated_to_inactive_set(spec, state)
    next_slots(spec, state, 1)
    attestation = get_valid_attestation(spec, state, slot=state.slot, signed=True)
    next_slots(spec, state, spec.MIN_ATTESTATION_INCLUSION_DELAY)
    epoch = spec.get_current_epoch(state)
    assert spec.compute_epoch_at_slot(attestation.data.slot) == epoch
    proposer_index = spec.get_beacon_proposer_index(state)
    # Written out from the rule, on active increments only
    expected_reward, _ = get_expected_proposer_reward_and_payment_weight(
        spec, state, attestation, spec.get_seats(state, epoch)
    )
    without_exit = state.copy()
    spec.process_attestation(without_exit, attestation, state.latest_block_header.slot)
    expected = int(without_exit.balances[proposer_index]) - int(state.balances[proposer_index])
    assert expected == expected_reward > 0
    base_reward_per_increment = int(spec.get_base_reward_per_increment(state))

    spec.process_withdrawal_request(state, full_exit_request(spec, state, index))
    assert not spec.is_in_inactive_set(state.validators[index], epoch)
    proposer_balance = int(state.balances[proposer_index])
    spec.process_attestation(state, attestation, state.latest_block_header.slot)

    assert int(state.balances[proposer_index]) - proposer_balance == expected
    assert int(spec.get_base_reward_per_increment(state)) == base_reward_per_increment
    # The exit does lower the total from the next epoch
    spec.process_inactive_set_balance_update(state)
    assert int(spec.get_base_reward_per_increment(state)) != base_reward_per_increment
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_inactive_set_total_counts_frozen_effective_balance(spec, state):
    (index,) = move_unseated_to_inactive_set(spec, state)
    state.balances[index] += 100 * spec.EFFECTIVE_BALANCE_INCREMENT

    assert int(spec.get_total_inactive_set_balance(state, spec.get_current_epoch(state))) == int(
        state.validators[index].effective_balance
    )
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_inactive_set_total_counts_from_exit_epoch(spec, state):
    # A validator due to exit later is still active, not in the inactive set, until then
    (index,) = move_unseated_to_inactive_set(spec, state)
    current_epoch = spec.get_current_epoch(state)
    state.validators[index].exit_epoch = current_epoch + 2

    assert int(spec.get_total_inactive_set_balance(state, current_epoch + 1)) == 0
    assert int(spec.get_total_inactive_set_balance(state, current_epoch + 2)) == int(
        state.validators[index].effective_balance
    )
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_voluntary_exit_request_cannot_reach_inactive_set(spec, state):
    # A validator in the inactive set is not active, so an XMSS-signed exit request for its
    # key changes nothing; its only way out is a full exit from its address
    (index,) = move_unseated_to_inactive_set(spec, state)
    state.slot = spec.compute_start_slot_at_epoch(spec.Epoch(1000))
    pre = state.copy()

    spec.process_voluntary_exit_request(
        state, spec.VoluntaryExitRequest(pubkey=state.validators[index].pubkey)
    )

    assert state == pre
    yield "post", state


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_new_inactive_set_member_paid_as_active_for_epoch_before(spec, state):
    """
    In the first epoch transition after the fork, a validator that joined the
    inactive set at it was still active in the previous epoch, so it is paid
    once, as an active validator without a seat, not as inactive.
    """
    next_epoch(spec, state)
    (index,) = move_unseated_to_inactive_set(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    assert spec.is_active_validator(state.validators[index], previous_epoch)
    assert not spec.is_in_inactive_set(state.validators[index], previous_epoch)
    unseated_active = [
        other
        for other in unseated_active_like(spec, state, previous_epoch, index)
        if other != index
    ]
    participants = seated_participants_for_share(spec, state, previous_epoch, 1, 1)

    deltas, _, _ = process_rewards(spec, state, participants)

    assert deltas[index] == deltas[unseated_active[0]] > 0
    yield "post", state
