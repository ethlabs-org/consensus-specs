from eth_consensus_specs.test.context import (
    get_copy_of_spec,
    spec_configured_state_test,
    spec_state_test,
    spec_with_config_overrides,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.keys import get_vrf_root, pubkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.seats import (
    get_unseated_indices,
    seated_participants_for_share,
    set_participation,
)
from eth_consensus_specs.test.helpers.state import next_epoch
from eth_consensus_specs.test.pq.block_processing.test_process_validator_pq_registration_request import (
    ADDRESS,
    advance_past_fork_lookahead,
    exit_as_unregistered,
    prepare_request,
)

SLOW_MAINNET = "seat draws are slow with the mainnet seat count"


def park_unseated(spec, state, count=1):
    """
    Advance past the fork's lookahead and park ``count`` validators without a
    seat, as the fork parks validators that did not register. Return their
    indices.
    """
    advance_past_fork_lookahead(spec, state)
    indices = get_unseated_indices(spec, state, spec.get_current_epoch(state))[:count]
    for index in indices:
        exit_as_unregistered(spec, state, index)
    return indices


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
    seats = spec.get_seat_lists(state, previous_epoch)[-1]
    weights = spec.get_seat_weights(state, seats, previous_epoch)
    total = int(spec.get_total_seat_weight(state, previous_epoch))
    participating = sum(int(weights[index]) for index in participants)
    balances = [int(balance) for balance in state.balances]
    spec.process_rewards_and_penalties(state)
    deltas = [int(state.balances[i]) - balances[i] for i in range(len(state.validators))]
    return deltas, participating, total


def assert_parked_share(spec, parked_delta, unseated_delta):
    """
    A parked validator earns each of the three flag credits of an active
    validator without a seat of the same balance, less ``1 /
    PARKED_REWARD_QUOTIENT`` of it rounded down, so strictly less overall.
    """
    quotient = int(spec.config.PARKED_REWARD_QUOTIENT)
    assert parked_delta < unseated_delta
    # Each flag gives up its credit // quotient, so 3 flags lose under 3 more
    assert -3 * quotient < quotient * (unseated_delta - parked_delta) - unseated_delta <= 0


def check_parked_pay(spec, state, numerator, denominator):
    parked = park_unseated(spec, state, 2)
    next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    for index in parked:
        assert spec.is_parked_validator(state.validators[index], previous_epoch)
    unseated_active = [
        index
        for index in get_unseated_indices(spec, state, previous_epoch)
        if state.validators[index].effective_balance
        == state.validators[parked[0]].effective_balance
    ]
    assert len(unseated_active) > 0
    participants = seated_participants_for_share(
        spec, state, previous_epoch, numerator, denominator
    )

    deltas, participating, total = process_rewards(spec, state, participants)

    for index in parked:
        expected = sum(
            amount - amount // int(spec.config.PARKED_REWARD_QUOTIENT)
            for amount in credit(spec, state, index, participating, total)
        )
        assert deltas[index] == expected > 0
        # Strictly less than an active validator without a seat of the same balance
        assert_parked_share(spec, deltas[index], deltas[unseated_active[0]])
    return parked, deltas


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_parked_paid_credit_full_participation(spec, state):
    check_parked_pay(spec, state, 1, 1)
    yield "post", state


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_parked_paid_credit_partial_participation(spec, state):
    check_parked_pay(spec, state, 3, 4)
    yield "post", state


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_parked_paid_credit_low_participation(spec, state):
    # Below the share at which an average seat nets a loss, the credit is still
    # positive outside a leak
    check_parked_pay(spec, state, 1, 2)
    yield "post", state


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_parked_unpaid_and_unscored_in_leak(spec, state):
    parked = park_unseated(spec, state, 2)
    for _ in range(int(spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY) + 3):
        next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    scores = [int(state.inactivity_scores[index]) for index in parked]
    previous_epoch = spec.get_previous_epoch(state)
    participants = seated_participants_for_share(spec, state, previous_epoch, 1, 2)

    deltas, _, _ = process_rewards(spec, state, participants)

    for index, score in zip(parked, scores, strict=True):
        assert deltas[index] == 0
        assert int(state.inactivity_scores[index]) == score
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_parked_effective_balance_frozen(spec, state):
    (index,) = park_unseated(spec, state)
    effective_balance = state.validators[index].effective_balance
    state.balances[index] += 5 * spec.EFFECTIVE_BALANCE_INCREMENT

    spec.process_effective_balance_updates(state)
    assert state.validators[index].effective_balance == effective_balance

    # Once it rejoins, its effective balance follows its balance again
    spec.process_validator_pq_registration_request(
        state, prepare_request(spec, exit_bls_pubkey(spec, state, index))
    )
    spec.process_effective_balance_updates(state)
    assert state.validators[index].effective_balance > effective_balance
    yield "post", state


def exit_bls_pubkey(spec, state, index):
    assert state.validators[index].pubkey == spec.compute_legacy_xmss_pubkey(pubkeys[index])
    return pubkeys[index]


@with_phases([PQ])
@spec_state_test
def test_deposit_to_parked_applied_not_postponed(spec, state):
    (index,) = park_unseated(spec, state)
    amount = spec.Gwei(2 * 10**9)
    state.pending_deposits.append(
        spec.PendingDeposit(
            pubkey=spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey,
            withdrawal_credentials=state.validators[index].withdrawal_credentials,
            amount=amount,
            signature=spec.Bytes96(),
            slot=spec.GENESIS_SLOT,
        )
    )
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
def test_parked_full_exit(spec, state):
    (index,) = park_unseated(spec, state)
    current_epoch = spec.get_current_epoch(state)
    request = spec.WithdrawalRequest(
        source_address=ADDRESS,
        validator_pubkey=spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey,
        amount=spec.FULL_EXIT_REQUEST_AMOUNT,
    )

    spec.process_withdrawal_request(state, request)

    validator = state.validators[index]
    assert validator.withdrawable_epoch == (
        current_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    assert not spec.is_parked_validator(validator, current_epoch)
    # It can no longer rejoin
    pre = state.copy()
    spec.process_validator_pq_registration_request(
        state, prepare_request(spec, exit_bls_pubkey(spec, state, index))
    )
    assert state == pre
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_parked_partial_withdrawal_ignored(spec, state):
    (index,) = park_unseated(spec, state)
    pre = state.copy()
    request = spec.WithdrawalRequest(
        source_address=ADDRESS,
        validator_pubkey=spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey,
        amount=spec.Gwei(10**9),
    )

    spec.process_withdrawal_request(state, request)

    assert state == pre
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_parked_full_exit_wrong_source_ignored(spec, state):
    (index,) = park_unseated(spec, state)
    pre = state.copy()
    request = spec.WithdrawalRequest(
        source_address=b"\x33" * 20,
        validator_pubkey=spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey,
        amount=spec.FULL_EXIT_REQUEST_AMOUNT,
    )

    spec.process_withdrawal_request(state, request)

    assert state == pre
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_only_fork_exits_park(spec, state):
    """
    An active validator cannot become parked: an exit after the fork, an exit
    under way before it, a slashing or `0x00` credentials leave it unparked.
    """
    advance_past_fork_lookahead(spec, state)
    current_epoch = spec.get_current_epoch(state)
    unseated = get_unseated_indices(spec, state, current_epoch)
    exited, already_exiting, slashed, bls = unseated[:4]

    state.validators[exited].withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    spec.initiate_validator_exit(state, exited)
    for index in (already_exiting, slashed, bls):
        exit_as_unregistered(spec, state, index)
    state.validators[already_exiting].withdrawable_epoch -= 1
    state.validators[slashed].slashed = True
    state.validators[bls].withdrawal_credentials = spec.BLS_WITHDRAWAL_PREFIX + b"\x00" * 31

    for index in (exited, already_exiting, slashed, bls):
        for epoch in (current_epoch, spec.Epoch(current_epoch + 10)):
            assert not spec.is_parked_validator(state.validators[index], epoch)
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_parked_until_withdrawable(spec, state):
    (index,) = park_unseated(spec, state)
    validator = state.validators[index]
    withdrawable_epoch = validator.withdrawable_epoch
    assert withdrawable_epoch == (
        spec.config.PQ_FORK_EPOCH + spec.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    assert spec.is_parked_validator(validator, spec.Epoch(withdrawable_epoch - 1))
    assert not spec.is_parked_validator(validator, withdrawable_epoch)
    assert spec.is_fully_withdrawable_validator(
        validator, state.balances[index], withdrawable_epoch
    )
    # No duties while parked
    assert index not in spec.get_active_validator_indices(state, spec.get_current_epoch(state))
    yield "post", state


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_rejoining_validator_unpaid_until_active(spec, state):
    """
    A parked validator that rejoins stops being parked at once, earns nothing
    until it is active, and then earns an active validator's reward.
    """
    (index,) = park_unseated(spec, state)
    spec.process_validator_pq_registration_request(
        state, prepare_request(spec, exit_bls_pubkey(spec, state, index))
    )
    assert not spec.is_parked_validator(state.validators[index], spec.get_current_epoch(state))
    while state.validators[index].activation_epoch == spec.FAR_FUTURE_EPOCH or (
        spec.get_current_epoch(state) <= state.validators[index].activation_epoch
    ):
        epoch = spec.get_current_epoch(state)
        set_participation(spec, state, epoch, spec.get_signer_indices(state, epoch))
        balance = state.balances[index]
        next_epoch(spec, state)
        assert state.balances[index] == balance
    epoch = spec.get_current_epoch(state)
    set_participation(spec, state, epoch, spec.get_signer_indices(state, epoch))
    balance = state.balances[index]
    next_epoch(spec, state)
    assert state.balances[index] > balance
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_deposit_to_parked_consumes_churn(spec, state):
    # A deposit for a parked validator waits for activation churn like one for
    # an active validator, so parked validators cannot take in new stake faster
    (index,) = park_unseated(spec, state)
    churn = spec.get_activation_churn_limit(state)
    state.pending_deposits.append(
        spec.PendingDeposit(
            pubkey=spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey,
            withdrawal_credentials=state.validators[index].withdrawal_credentials,
            amount=churn + spec.EFFECTIVE_BALANCE_INCREMENT,
            signature=spec.Bytes96(),
            slot=spec.GENESIS_SLOT,
        )
    )
    balance = state.balances[index]

    spec.process_pending_deposits(state)

    assert len(state.pending_deposits) == 1
    assert state.balances[index] == balance
    assert state.deposit_balance_to_consume == churn
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_parked_eth1_excess_skimmed(spec, state):
    # The effective balance of a parked 0x01 validator is frozen at the
    # minimum, so its rewards and top-ups above it are still withdrawn
    (index,) = park_unseated(spec, state)
    validator = state.validators[index]
    validator.withdrawal_credentials = spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    validator.effective_balance = spec.MIN_ACTIVATION_BALANCE
    balance = spec.MIN_ACTIVATION_BALANCE + spec.Gwei(3 * 10**9)
    state.balances[index] = balance

    spec.process_effective_balance_updates(state)

    assert state.validators[index].effective_balance == spec.MIN_ACTIVATION_BALANCE
    assert spec.is_partially_withdrawable_validator(state.validators[index], balance)
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_parked_full_exit_by_bls_pubkey(spec, state):
    # Withdrawal contracts store the BLS public key, so a legacy request for a
    # parked validator exits it
    (index,) = park_unseated(spec, state)
    current_epoch = spec.get_current_epoch(state)
    request = spec.WithdrawalRequest(
        source_address=ADDRESS,
        validator_pubkey=pubkeys[index],
        amount=spec.FULL_EXIT_REQUEST_AMOUNT,
    )
    assert spec.is_legacy_pubkey(request.validator_pubkey)

    spec.process_withdrawal_request(state, request)

    assert state.validators[index].withdrawable_epoch == (
        current_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_parked_partial_withdrawal_by_bls_pubkey_ignored(spec, state):
    (index,) = park_unseated(spec, state)
    pre = state.copy()
    request = spec.WithdrawalRequest(
        source_address=ADDRESS,
        validator_pubkey=pubkeys[index],
        amount=spec.Gwei(10**9),
    )

    spec.process_withdrawal_request(state, request)

    assert state == pre
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_legacy_full_exit_of_unparked_exited_validator_ignored(spec, state):
    # A validator the fork exited without parking it, here one that was
    # already exiting, is not reached by a legacy request
    advance_past_fork_lookahead(spec, state)
    index = get_unseated_indices(spec, state, spec.get_current_epoch(state))[0]
    exit_as_unregistered(spec, state, index)
    state.validators[index].withdrawable_epoch -= 1
    pre = state.copy()
    request = spec.WithdrawalRequest(
        source_address=ADDRESS,
        validator_pubkey=pubkeys[index],
        amount=spec.FULL_EXIT_REQUEST_AMOUNT,
    )

    spec.process_withdrawal_request(state, request)

    assert state == pre
    yield "post", state


def next_epoch_with_full_participation(spec, state):
    epoch = spec.get_current_epoch(state)
    set_participation(spec, state, epoch, spec.get_signer_indices(state, epoch))
    next_epoch(spec, state)


@with_phases([PQ])
@spec_state_test
def test_parked_marker_boundaries(spec, state):
    """
    The marker of a validator the fork exited, checked on a fork after
    genesis: exited exactly at the fork, active at it, and withdrawable exactly
    the delay later, and parked only from the fork to that epoch.
    """
    fork_epoch = 5
    fork_spec, _ = spec_with_config_overrides(get_copy_of_spec(spec), {"PQ_FORK_EPOCH": fork_epoch})
    delay = int(fork_spec.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY)
    credentials = fork_spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS

    def validator(activation, exit_epoch, withdrawable):
        return fork_spec.Validator(
            withdrawal_credentials=credentials,
            effective_balance=fork_spec.MIN_ACTIVATION_BALANCE,
            activation_eligibility_epoch=0,
            activation_epoch=activation,
            exit_epoch=exit_epoch,
            withdrawable_epoch=withdrawable,
        )

    parked = validator(3, fork_epoch, fork_epoch + delay)
    # Still active, not parked, before the fork
    assert fork_spec.is_active_validator(parked, fork_epoch - 1)
    assert not fork_spec.is_parked_validator(parked, fork_epoch - 1)
    for epoch in (fork_epoch, fork_epoch + delay - 1):
        assert fork_spec.is_parked_validator(parked, epoch)
        assert not fork_spec.is_active_validator(parked, epoch)
    assert not fork_spec.is_parked_validator(parked, fork_epoch + delay)

    # Activated at the fork epoch, so active at it
    assert fork_spec.is_parked_validator(
        validator(fork_epoch, fork_epoch, fork_epoch + delay), fork_epoch
    )
    # Due to be activated after it
    assert not fork_spec.is_parked_validator(
        validator(fork_epoch + 1, fork_epoch, fork_epoch + delay), fork_epoch + 1
    )
    # Exited before the fork with the same gap to its withdrawable epoch
    assert not fork_spec.is_parked_validator(
        validator(1, fork_epoch - 1, fork_epoch - 1 + delay), fork_epoch
    )
    # A gap other than the delay
    assert not fork_spec.is_parked_validator(
        validator(1, fork_epoch, fork_epoch + delay + 1), fork_epoch
    )
    yield "post", state


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_configured_state_test(
    {"UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY": 8}, activate_at_genesis=True
)
def test_parked_paid_for_last_parked_epoch(spec, state):
    # Parked in the previous epoch but withdrawable in the current one, so paid
    (index,) = park_unseated(spec, state)
    withdrawable_epoch = state.validators[index].withdrawable_epoch
    while spec.get_current_epoch(state) < withdrawable_epoch:
        next_epoch_with_full_participation(spec, state)
    assert not spec.is_in_inactivity_leak(state)
    previous_epoch = spec.get_previous_epoch(state)
    assert spec.is_parked_validator(state.validators[index], previous_epoch)
    assert not spec.is_parked_validator(state.validators[index], spec.get_current_epoch(state))
    participants = spec.get_signer_indices(state, previous_epoch)
    unseated_active = [
        other
        for other in get_unseated_indices(spec, state, previous_epoch)
        if state.validators[other].effective_balance == state.validators[index].effective_balance
    ]

    deltas, _, _ = process_rewards(spec, state, participants)

    assert deltas[index] > 0
    assert_parked_share(spec, deltas[index], deltas[unseated_active[0]])
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test(
    {"UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY": 8}, activate_at_genesis=True
)
def test_deposit_to_parked_applied_in_last_parked_epoch(spec, state):
    (index,) = park_unseated(spec, state)
    state.slot = spec.compute_start_slot_at_epoch(state.validators[index].withdrawable_epoch - 1)
    state.pending_deposits.append(
        spec.PendingDeposit(
            pubkey=spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey,
            withdrawal_credentials=state.validators[index].withdrawal_credentials,
            amount=spec.Gwei(10**9),
            signature=spec.Bytes96(),
            slot=spec.GENESIS_SLOT,
        )
    )
    balance = state.balances[index]

    spec.process_pending_deposits(state)

    assert len(state.pending_deposits) == 0
    assert state.balances[index] == balance + spec.Gwei(10**9)
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_deposit_to_fork_exited_bls_validator_not_postponed(spec, state):
    # A validator the fork exited but did not park, here with 0x00 credentials,
    # would otherwise hold up the queue for the whole window
    (index,) = park_unseated(spec, state)
    state.validators[index].withdrawal_credentials = spec.BLS_WITHDRAWAL_PREFIX + b"\x00" * 31
    assert not spec.is_parked_validator(state.validators[index], spec.get_current_epoch(state))
    state.pending_deposits.append(
        spec.PendingDeposit(
            pubkey=spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey,
            withdrawal_credentials=state.validators[index].withdrawal_credentials,
            amount=spec.Gwei(10**9),
            signature=spec.Bytes96(),
            slot=spec.GENESIS_SLOT,
        )
    )

    spec.process_pending_deposits(state)

    assert len(state.pending_deposits) == 0
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_parked_full_exit_near_end_of_window(spec, state):
    # Within MIN_VALIDATOR_WITHDRAWABILITY_DELAY of the end of the window the
    # exit still unparks the validator, so it is no longer paid or able to rejoin
    (index,) = park_unseated(spec, state)
    withdrawable_epoch = state.validators[index].withdrawable_epoch
    state.slot = spec.compute_start_slot_at_epoch(withdrawable_epoch - 10)
    request = spec.WithdrawalRequest(
        source_address=ADDRESS,
        validator_pubkey=pubkeys[index],
        amount=spec.FULL_EXIT_REQUEST_AMOUNT,
    )

    spec.process_withdrawal_request(state, request)

    validator = state.validators[index]
    assert validator.withdrawable_epoch == withdrawable_epoch - 1
    assert not spec.is_parked_validator(validator, spec.get_current_epoch(state))
    pre = state.copy()
    spec.process_validator_pq_registration_request(state, prepare_request(spec, pubkeys[index]))
    assert state == pre
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_legacy_full_exit_of_active_validator_with_derived_key_ignored(spec, state):
    # An active validator whose key happens to be the one derived from a BLS
    # public key is not reached by a legacy request naming that BLS key
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    index = 3
    validator = state.validators[index]
    validator.pubkey = spec.compute_legacy_xmss_pubkey(pubkeys[index])
    validator.withdrawal_credentials = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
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
@spec_configured_state_test({"SEAT_QUORUM_DYNASTIES": 2}, activate_at_genesis=True)
def test_parked_paid_credit_with_dual_quorum(spec, state):
    parked = park_unseated(spec, state, 2)
    next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    unseated_active = [
        index
        for index in get_unseated_indices(spec, state, previous_epoch)
        if state.validators[index].effective_balance
        == state.validators[parked[0]].effective_balance
    ]
    participants = seated_participants_for_share(spec, state, previous_epoch, 3, 4)

    deltas, _, _ = process_rewards(spec, state, participants)

    for index in parked:
        assert deltas[index] > 0
        assert_parked_share(spec, deltas[index], deltas[unseated_active[0]])
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_validator_created_after_fork_never_parked(spec, state):
    """
    A deposit for a new key after the fork creates a validator that is exited
    at once. It was never active, so it is never parked or paid and cannot
    rejoin, whether the deposit names an XMSS or a BLS public key.
    """
    advance_past_fork_lookahead(spec, state)
    fresh = len(pubkeys) - 1
    credentials = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    count = len(state.validators)
    for deposit_pubkey in (spec.XMSS_DEPOSIT_PREFIX + xmss_pubkeys[fresh], pubkeys[fresh - 1]):
        spec.apply_pending_deposit(
            state,
            spec.PendingDeposit(
                pubkey=deposit_pubkey,
                withdrawal_credentials=credentials,
                amount=spec.MIN_ACTIVATION_BALANCE,
                signature=get_vrf_root(fresh) + b"\x00" * 64,
                slot=state.slot,
            ),
        )
    assert len(state.validators) == count + 2
    current_epoch = spec.get_current_epoch(state)
    for index in (count, count + 1):
        validator = state.validators[index]
        assert validator.activation_epoch == spec.FAR_FUTURE_EPOCH
        for epoch in (current_epoch, validator.withdrawable_epoch - 1):
            assert not spec.is_parked_validator(validator, epoch)
            assert not spec.is_exited_by_fork(validator, epoch)
    assert count not in spec.get_parked_validator_indices(state, current_epoch)
    assert count + 1 not in spec.get_parked_validator_indices(state, current_epoch)
    # The legacy deposit's validator cannot rejoin through a registration
    pre = state.copy()
    spec.process_validator_pq_registration_request(state, prepare_request(spec, pubkeys[fresh - 1]))
    assert state == pre
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_base_reward_counts_parked_stake(spec, state):
    """
    Base rewards follow the curve over active and parked stake together, so
    parking validators leaves every other validator's base reward unchanged.
    """
    advance_past_fork_lookahead(spec, state)
    before = int(spec.get_base_reward_per_increment(state))
    active_index = get_unseated_indices(spec, state, spec.get_current_epoch(state))[-1]
    base_reward = int(spec.get_base_reward(state, active_index))
    parked = get_unseated_indices(spec, state, spec.get_current_epoch(state))[:4]
    for index in parked:
        exit_as_unregistered(spec, state, index)
    parked_balance = sum(int(state.validators[index].effective_balance) for index in parked)
    active_balance = int(spec.get_total_active_balance(state))

    assert int(spec.get_total_parked_balance(state)) == parked_balance
    assert int(spec.get_base_reward_per_increment(state)) == (
        int(spec.EFFECTIVE_BALANCE_INCREMENT)
        * int(spec.BASE_REWARD_FACTOR)
        // int(spec.integer_squareroot(active_balance + parked_balance))
    )
    assert int(spec.get_base_reward_per_increment(state)) == before
    assert int(spec.get_base_reward(state, active_index)) == base_reward
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_base_reward_drops_parked_stake_after_exit(spec, state):
    # A parked validator that leaves no longer counts towards the curve
    (index,) = park_unseated(spec, state)
    parked_balance = int(spec.get_total_parked_balance(state))
    request = spec.WithdrawalRequest(
        source_address=ADDRESS,
        validator_pubkey=pubkeys[index],
        amount=spec.FULL_EXIT_REQUEST_AMOUNT,
    )

    active_index = get_unseated_indices(spec, state, spec.get_current_epoch(state))[-1]
    base_reward = int(spec.get_base_reward(state, active_index))

    spec.process_withdrawal_request(state, request)

    assert int(spec.get_total_parked_balance(state)) == (
        parked_balance - int(state.validators[index].effective_balance)
    )
    # Less stake under the curve, so every active validator's base reward rises
    assert int(spec.get_base_reward(state, active_index)) > base_reward
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_parked_total_counts_frozen_effective_balance_of_parked_only(spec, state):
    """
    The parked total counts parked validators' frozen effective balances, not
    their balances, and not validators the fork exited without parking them.
    """
    parked, bls = park_unseated(spec, state, 2)
    state.validators[bls].withdrawal_credentials = spec.BLS_WITHDRAWAL_PREFIX + b"\x00" * 31
    state.balances[parked] += 100 * spec.EFFECTIVE_BALANCE_INCREMENT

    assert int(spec.get_total_parked_balance(state)) == int(
        state.validators[parked].effective_balance
    )
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test(
    {"UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY": 8}, activate_at_genesis=True
)
def test_parked_total_empty_once_window_ends(spec, state):
    # The window ends with no change to the validators, only to the epoch
    (index,) = park_unseated(spec, state)
    withdrawable_epoch = state.validators[index].withdrawable_epoch
    state.slot = spec.compute_start_slot_at_epoch(withdrawable_epoch - 1)
    assert int(spec.get_total_parked_balance(state)) == int(
        state.validators[index].effective_balance
    )
    state.slot = spec.compute_start_slot_at_epoch(withdrawable_epoch)
    assert int(spec.get_total_parked_balance(state)) == 0
    yield "post", state
