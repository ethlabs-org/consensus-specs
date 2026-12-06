from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    spec_test,
    with_config_overrides,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.pq.fork import register_xmss_pubkeys, run_fork_test
from eth_consensus_specs.test.helpers.state import next_epoch

ADDRESS = b"\x22" * 20


def move_to_inactive_set(spec, state, index):
    """
    Leave the validator at ``index`` as the fork leaves a registered validator
    beyond the cap: its XMSS key kept, an execution withdrawal address, exited
    at the current epoch and with no withdrawable epoch.
    """
    validator = state.validators[index]
    validator.withdrawal_credentials = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    validator.exit_epoch = spec.get_current_epoch(state)
    validator.withdrawable_epoch = spec.FAR_FUTURE_EPOCH


def set_previous_participation(spec, state, participants):
    all_flags = spec.ParticipationFlags(0)
    for flag_index in range(len(spec.PARTICIPATION_FLAG_WEIGHTS)):
        all_flags = spec.add_flag(all_flags, flag_index)
    for index in range(len(state.validators)):
        state.previous_epoch_participation[index] = (
            all_flags if index in participants else spec.ParticipationFlags(0)
        )


def expected_flag_credits(spec, state, index, participants, inactive):
    """
    Each flag's reward for a validator that has it, computed from the
    effective balances: Altair's formula with the base reward over active and
    inactive stake.
    """
    epoch = spec.get_current_epoch(state)
    increment = int(spec.EFFECTIVE_BALANCE_INCREMENT)
    active = [
        int(validator.effective_balance)
        for validator in state.validators
        if validator.activation_epoch <= epoch < validator.exit_epoch
    ]
    total_active = sum(active)
    total_inactive = sum(int(state.validators[other].effective_balance) for other in inactive)
    per_increment = (
        increment
        * int(spec.BASE_REWARD_FACTOR)
        // spec.integer_squareroot(total_active + total_inactive)
    )
    base_reward = int(state.validators[index].effective_balance) // increment * per_increment
    participating = sum(int(state.validators[other].effective_balance) for other in participants)
    return [
        base_reward
        * int(weight)
        * (participating // increment)
        // (total_active // increment * int(spec.WEIGHT_DENOMINATOR))
        for weight in spec.PARTICIPATION_FLAG_WEIGHTS
    ]


def process_rewards(spec, state):
    balances = [int(balance) for balance in state.balances]
    spec.process_rewards_and_penalties(state)
    return [int(state.balances[index]) - balances[index] for index in range(len(balances))]


@with_phases([PQ])
@spec_state_test
def test_inactive_set_paid_nine_tenths_of_attester_credit(spec, state):
    inactive = [1, 2]
    for index in inactive:
        move_to_inactive_set(spec, state, index)
    next_epoch(spec, state)
    active = spec.get_active_validator_indices(state, spec.get_previous_epoch(state))
    # Three quarters of the active validators attested, including validator 3
    participants = set(active[: 3 * len(active) // 4])
    assert 3 in participants
    set_previous_participation(spec, state, participants)

    credits = expected_flag_credits(spec, state, 1, participants, inactive)
    deltas = process_rewards(spec, state)

    quotient = int(spec.config.INACTIVE_SET_REWARD_QUOTIENT)
    for index in inactive:
        assert deltas[index] == sum(credit - credit // quotient for credit in credits) > 0
    # An active validator of the same balance that attested gets the full credit
    assert state.validators[3].effective_balance == state.validators[1].effective_balance
    assert deltas[3] == sum(credits) > deltas[1]


@with_phases([PQ])
@spec_state_test
def test_inactive_set_stake_counts_in_base_reward(spec, state):
    move_to_inactive_set(spec, state, 1)
    total = int(spec.get_total_active_balance(state)) + int(state.validators[1].effective_balance)
    assert spec.get_total_inactive_set_balance(state) == state.validators[1].effective_balance
    assert spec.get_base_reward_per_increment(state) == (
        spec.EFFECTIVE_BALANCE_INCREMENT * spec.BASE_REWARD_FACTOR // spec.integer_squareroot(total)
    )


@with_phases([PQ])
@spec_state_test
def test_inactive_set_unpaid_and_unscored_in_leak(spec, state):
    inactive = [1, 2]
    for index in inactive:
        move_to_inactive_set(spec, state, index)
    for _ in range(int(spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY) + 2):
        next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    set_previous_participation(spec, state, set())
    spec.process_inactivity_updates(state)
    deltas = process_rewards(spec, state)

    for index in inactive:
        assert deltas[index] == 0
        assert state.inactivity_scores[index] == 0
    # Active validators that missed every flag pay penalties
    assert deltas[0] < 0


@with_phases([PQ])
@spec_state_test
def test_inactive_set_effective_balance_frozen(spec, state):
    move_to_inactive_set(spec, state, 1)
    active_index = 0
    state.validators[active_index].withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    pre_effective_balance = state.validators[1].effective_balance
    for index in (active_index, 1):
        state.balances[index] += 10 * spec.EFFECTIVE_BALANCE_INCREMENT
    spec.process_effective_balance_updates(state)

    assert state.validators[1].effective_balance == pre_effective_balance
    assert state.validators[active_index].effective_balance == (
        pre_effective_balance + 10 * spec.EFFECTIVE_BALANCE_INCREMENT
    )

    # Nor does a lower balance change it
    state.balances[1] = pre_effective_balance - 5 * spec.EFFECTIVE_BALANCE_INCREMENT
    spec.process_effective_balance_updates(state)
    assert state.validators[1].effective_balance == pre_effective_balance


@with_phases([PQ])
@spec_state_test
def test_inactive_set_deposit_applied_with_churn(spec, state):
    move_to_inactive_set(spec, state, 1)
    exited_index = 2
    spec.initiate_validator_exit(state, exited_index)
    amount = spec.EFFECTIVE_BALANCE_INCREMENT
    for index in (1, exited_index):
        state.pending_deposits.append(
            spec.PendingDeposit(
                pubkey=spec.Bytes48(spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey),
                withdrawal_credentials=state.validators[index].withdrawal_credentials,
                amount=amount,
                signature=spec.Bytes96(),
                slot=spec.GENESIS_SLOT,
            )
        )
    pre_balances = [state.balances[1], state.balances[exited_index]]

    spec.process_pending_deposits(state)

    assert state.balances[1] == pre_balances[0] + amount
    # A deposit to an exiting validator is still postponed
    assert state.balances[exited_index] == pre_balances[1]
    assert len(state.pending_deposits) == 1
    assert state.pending_deposits[0].pubkey[16:] == state.validators[exited_index].pubkey


@with_phases([PQ])
@spec_state_test
def test_inactive_set_deposit_waits_for_churn(spec, state):
    move_to_inactive_set(spec, state, 1)
    churn = spec.get_activation_churn_limit(state)
    amount = churn + spec.EFFECTIVE_BALANCE_INCREMENT
    state.pending_deposits.append(
        spec.PendingDeposit(
            pubkey=spec.Bytes48(spec.XMSS_DEPOSIT_PREFIX + state.validators[1].pubkey),
            withdrawal_credentials=state.validators[1].withdrawal_credentials,
            amount=amount,
            signature=spec.Bytes96(),
            slot=spec.GENESIS_SLOT,
        )
    )
    state.deposit_balance_to_consume = 0
    pre_balance = state.balances[1]

    spec.process_pending_deposits(state)

    # More than one epoch of churn: it waits and the churn carries over
    assert state.balances[1] == pre_balance
    assert len(state.pending_deposits) == 1
    assert state.deposit_balance_to_consume == churn


def withdrawal_request(spec, state, index, amount, source_address=ADDRESS):
    return spec.WithdrawalRequest(
        source_address=source_address,
        validator_pubkey=spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey,
        amount=amount,
    )


@with_phases([PQ])
@spec_state_test
def test_inactive_set_full_exit(spec, state):
    move_to_inactive_set(spec, state, 1)
    current_epoch = spec.get_current_epoch(state)
    exit_epoch = state.validators[1].exit_epoch
    pre_earliest_exit_epoch = state.earliest_exit_epoch
    pre_exit_balance_to_consume = state.exit_balance_to_consume

    # A partial request and a request from another address change nothing
    spec.process_withdrawal_request(state, withdrawal_request(spec, state, 1, 1))
    spec.process_withdrawal_request(
        state,
        withdrawal_request(spec, state, 1, spec.FULL_EXIT_REQUEST_AMOUNT, b"\x33" * 20),
    )
    assert spec.is_in_inactive_set(state.validators[1], current_epoch)
    assert len(state.pending_partial_withdrawals) == 0

    spec.process_withdrawal_request(
        state, withdrawal_request(spec, state, 1, spec.FULL_EXIT_REQUEST_AMOUNT)
    )

    validator = state.validators[1]
    assert validator.exit_epoch == exit_epoch
    # It casts no votes, so it is withdrawable at once
    assert validator.withdrawable_epoch == current_epoch
    assert spec.is_fully_withdrawable_validator(validator, state.balances[1], current_epoch)
    assert not spec.is_in_inactive_set(validator, current_epoch)
    assert spec.get_total_inactive_set_balance(state) == 0
    # No exit churn was consumed
    assert state.earliest_exit_epoch == pre_earliest_exit_epoch
    assert state.exit_balance_to_consume == pre_exit_balance_to_consume


@with_phases([PQ])
@spec_state_test
def test_inactive_set_full_exit_eth1_credentials(spec, state):
    move_to_inactive_set(spec, state, 1)
    state.validators[1].withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    spec.process_withdrawal_request(
        state, withdrawal_request(spec, state, 1, spec.FULL_EXIT_REQUEST_AMOUNT)
    )
    assert state.validators[1].withdrawable_epoch == spec.get_current_epoch(state)


@with_phases([PQ])
@spec_state_test
def test_inactive_set_not_slashable(spec, state):
    epoch = spec.get_current_epoch(state)
    assert spec.is_slashable_validator(state.validators[1], epoch)
    move_to_inactive_set(spec, state, 1)
    assert not spec.is_slashable_validator(state.validators[1], epoch)
    assert not spec.is_slashable_validator(state.validators[1], epoch + 1000)
    # Its full exit makes it withdrawable at once, so it never becomes
    # slashable again
    spec.process_withdrawal_request(
        state, withdrawal_request(spec, state, 1, spec.FULL_EXIT_REQUEST_AMOUNT)
    )
    assert not spec.is_slashable_validator(state.validators[1], epoch)


@with_phases([PQ])
@spec_state_test
def test_inactive_set_excludes_slashed_and_withdrawable(spec, state):
    move_to_inactive_set(spec, state, 1)
    epoch = spec.get_current_epoch(state)
    validator = state.validators[1].copy()
    assert spec.is_in_inactive_set(validator, epoch)
    validator.slashed = True
    assert not spec.is_in_inactive_set(validator, epoch)
    validator.slashed = False
    validator.withdrawable_epoch = epoch + 1
    assert not spec.is_in_inactive_set(validator, epoch)


def make_eligible(spec, state, indices):
    for index in indices:
        validator = state.validators[index]
        validator.activation_eligibility_epoch = spec.GENESIS_EPOCH
        validator.activation_epoch = spec.FAR_FUTURE_EPOCH


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60})
def test_activations_stop_at_cap(spec, state):
    pending = list(range(58, len(state.validators)))
    make_eligible(spec, state, pending)
    activation_epoch = spec.compute_activation_exit_epoch(spec.get_current_epoch(state))
    assert len(spec.get_active_validator_indices(state, activation_epoch)) == 58

    spec.process_registry_updates(state)

    # The two lowest indices fill the active set to the cap; the rest wait
    for index in pending[:2]:
        assert state.validators[index].activation_epoch == activation_epoch
    for index in pending[2:]:
        assert state.validators[index].activation_epoch == spec.FAR_FUTURE_EPOCH
    assert len(spec.get_active_validator_indices(state, activation_epoch)) == 60
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60})
def test_activations_count_active_set_at_activation_epoch(spec, state):
    pending = list(range(58, len(state.validators)))
    make_eligible(spec, state, pending)
    activation_epoch = spec.compute_activation_exit_epoch(spec.get_current_epoch(state))
    # Validator 0 has left by the activation epoch and makes room; validator 1
    # leaves one epoch later, so it still counts
    state.validators[0].exit_epoch = activation_epoch
    state.validators[0].withdrawable_epoch = activation_epoch + 1
    state.validators[1].exit_epoch = activation_epoch + 1
    state.validators[1].withdrawable_epoch = activation_epoch + 2

    spec.process_registry_updates(state)

    activated = [
        index for index in pending if state.validators[index].activation_epoch == activation_epoch
    ]
    assert activated == pending[:3]
    assert len(spec.get_active_validator_indices(state, activation_epoch)) == 60
    yield "post", state


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_config_overrides({"MAX_ACTIVE_VALIDATORS": 6})
@with_state
def test_fork_moves_registered_validators_beyond_cap_to_inactive_set(spec, phases, state):
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    registered = list(range(12))
    for index in registered:
        state.validators[index].withdrawal_credentials = (
            spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
        )
    # Larger balances at higher indices, and ties at the cut
    state.validators[9].effective_balance = 64 * increment
    state.validators[7].effective_balance = 48 * increment
    state.validators[3].effective_balance = 48 * increment
    state.validators[5].effective_balance = 40 * increment
    # An exiting registered validator keeps its place and takes one of the six;
    # one scheduled to activate after the fork is not ranked
    spec.initiate_validator_exit(state, 10)
    state.validators[11].activation_epoch = spec.get_current_epoch(state) + 2
    register_xmss_pubkeys(spec, state, registered)

    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
    epoch = post_state.fork.epoch
    kept = [9, 3, 7, 5, 0]
    for index in registered:
        validator = post_state.validators[index]
        assert post_spec.is_in_inactive_set(validator, epoch) == (index in (1, 2, 4, 6, 8))
        assert post_spec.is_active_validator(validator, epoch) == (index in kept + [10])
    assert post_state.validators[10].exit_epoch == state.validators[10].exit_epoch
    # The scheduled validator is activated again under the cap, so it never
    # takes the set above it
    assert post_state.validators[11].activation_epoch == post_spec.FAR_FUTURE_EPOCH
    assert not post_spec.is_in_inactive_set(post_state.validators[11], epoch)
    for later in range(1, 5):
        assert len(post_spec.get_active_validator_indices(post_state, epoch + later)) <= 6


@with_phases([PQ])
@spec_state_test
def test_inactive_set_paid_as_active_in_epoch_it_joined(spec, state):
    """
    A validator that joins the inactive set in the current epoch was active in
    the previous one, so it is paid for that epoch as an active validator, not
    also as a member of the inactive set.
    """
    next_epoch(spec, state)
    move_to_inactive_set(spec, state, 1)
    previous_epoch = spec.get_previous_epoch(state)
    participants = set(spec.get_active_validator_indices(state, previous_epoch))
    assert 1 in participants
    assert 3 in participants
    set_previous_participation(spec, state, participants)

    deltas = process_rewards(spec, state)

    assert deltas[1] == deltas[3] > 0


def exit_at_fork(spec, state, indices):
    """
    Leave the state as at the end of the fork epoch: ``state.fork.epoch`` is
    the current epoch, and ``indices`` left the active set at it.
    """
    for _ in range(3):
        next_epoch(spec, state)
    epoch = spec.get_current_epoch(state)
    state.fork.epoch = epoch
    for index in indices:
        state.validators[index].exit_epoch = epoch
        state.validators[index].withdrawable_epoch = spec.FAR_FUTURE_EPOCH
    return epoch


@with_phases([PQ])
@spec_state_test
def test_fork_epoch_ignores_previous_epoch_target_votes(spec, state):
    # Half the set leaves at the fork; the other half alone voted for the
    # target of the epoch before
    leaving = list(range(len(state.validators) // 2))
    staying = list(range(len(state.validators) // 2, len(state.validators)))
    epoch = exit_at_fork(spec, state, leaving)
    set_previous_participation(spec, state, set(staying))
    for index in range(len(state.validators)):
        state.current_epoch_participation[index] = spec.ParticipationFlags(0)
    # The staying half is all of the set after the fork
    assert spec.get_total_active_balance(state) == sum(
        state.validators[index].effective_balance for index in staying
    )
    pre_justified = state.current_justified_checkpoint.copy()

    spec.process_justification_and_finalization(state)

    assert state.current_justified_checkpoint == pre_justified
    assert not state.justification_bits[1]

    # One epoch later the same votes would justify it
    state.fork.epoch = epoch - 1
    spec.process_justification_and_finalization(state)
    assert state.current_justified_checkpoint.epoch == epoch - 1


@with_phases([PQ])
@spec_state_test
def test_fork_epoch_rewards_over_the_set_before_the_fork(spec, state):
    leaving = list(range(len(state.validators) // 2))
    exit_at_fork(spec, state, leaving)
    previous_epoch = spec.get_previous_epoch(state)
    voters = set(spec.get_active_validator_indices(state, previous_epoch))
    assert len(voters) == len(state.validators)
    set_previous_participation(spec, state, voters)
    index = len(state.validators) - 1
    base_reward = int(spec.get_base_reward(state, index))
    # Everyone active before the fork voted, so each flag pays its full weight
    expected = sum(
        base_reward * int(weight) // int(spec.WEIGHT_DENOMINATOR)
        for weight in spec.PARTICIPATION_FLAG_WEIGHTS
    )

    deltas = process_rewards(spec, state)

    assert deltas[index] == expected
    assert deltas[0] == expected


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60})
def test_activations_skip_count_for_validators_exited_before_activation(spec, state):
    pending = list(range(58, len(state.validators)))
    make_eligible(spec, state, pending)
    # The first eligible validator was exited before it was ever activated, as
    # a legacy deposit's validator is, so it never takes a place
    current_epoch = spec.get_current_epoch(state)
    state.validators[58].exit_epoch = current_epoch
    state.validators[58].withdrawable_epoch = current_epoch + 1
    activation_epoch = spec.compute_activation_exit_epoch(current_epoch)

    spec.process_registry_updates(state)

    activated = [
        index
        for index in pending[1:]
        if state.validators[index].activation_epoch == activation_epoch
    ]
    assert activated == pending[1:3]
    assert len(spec.get_active_validator_indices(state, activation_epoch)) == 60
    yield "post", state
