from eth_consensus_specs.test.context import spec_state_test, with_phases, with_presets
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.seats import (
    get_unseated_indices,
    seated_participants_for_share,
    set_participation,
)
from eth_consensus_specs.test.helpers.state import next_epoch

SLOW_MAINNET = "seat draws are slow with the mainnet seat count"


def net_flag_deltas(base, weight, denominator, participating, total, leak, is_head):
    """
    For a base reward ``base``, return the reward for having a flag
    (``base * weight / D * P / T``), the penalty for missing it
    (``base * weight / D``, none for the head flag) and the average net reward
    of a seat, ``reward * P / T - penalty * (T - P) / T``, cut at zero.
    """
    reward = 0 if leak else base * weight // denominator * participating // total
    penalty = 0 if is_head else base * weight // denominator
    average = reward * participating // total - penalty * (total - participating) // total
    return reward, penalty, max(0, average)


def expected_flag_deltas(spec, state, participants):
    """
    The deltas of every flag for the previous epoch, from the rule written out
    independently. A slashed validator loses the penalty on its own balance.
    Every other validator earns the average net reward of a seat on its own
    balance. A seat holder of seat weight ``w`` also earns, on a base reward of
    ``w / T`` of all active validators' base rewards, the reward for a flag it
    has or loses the penalty for one it misses, and loses that base's average.
    """
    previous_epoch = spec.get_previous_epoch(state)
    seats = spec.get_seat_lists(state, previous_epoch)[-1]
    cap = int(spec.config.SEAT_INACTIVITY_SCORE_CAP)
    weights = {}
    for holder in seats:
        if spec.is_active_validator(state.validators[holder], previous_epoch):
            weights[holder] = weights.get(holder, 0) + 1
    for holder, count in list(weights.items()):
        score = min(int(state.inactivity_scores[holder]), cap)
        weights[holder] = count * (cap * cap - score * score) // cap
    total = max(1, sum(weights.values()))
    attesters = {index for index in participants if not state.validators[index].slashed}
    participating = sum(weights.get(index, 0) for index in attesters)
    leak = spec.is_in_inactivity_leak(state)
    denominator = int(spec.WEIGHT_DENOMINATOR)

    increments = int(spec.get_total_active_balance(state)) // int(spec.EFFECTIVE_BALANCE_INCREMENT)
    total_base = int(spec.get_base_reward_per_increment(state)) * increments

    deltas = {}
    for index in spec.get_eligible_validator_indices(state):
        base = int(spec.get_base_reward(state, index))
        seat_base = total_base * weights.get(index, 0) // total
        delta = 0
        for flag_index, flag_weight in enumerate(spec.PARTICIPATION_FLAG_WEIGHTS):
            args = (
                int(flag_weight),
                denominator,
                participating,
                total,
                leak,
                flag_index == spec.TIMELY_HEAD_FLAG_INDEX,
            )
            _, penalty, average = net_flag_deltas(base, *args)
            if state.validators[index].slashed:
                delta -= penalty
                continue
            delta += average
            if weights.get(index, 0) > 0:
                seat_reward, seat_penalty, seat_average = net_flag_deltas(seat_base, *args)
                delta += (seat_reward if index in attesters else -seat_penalty) - seat_average
        deltas[index] = delta
    return deltas


def average_deltas(spec, state, indices, participants):
    """
    The average net reward of a seat on each of ``indices``' own balance, summed
    over the flags: what a validator without a seat earns.
    """
    previous_epoch = spec.get_previous_epoch(state)
    seats = spec.get_seat_lists(state, previous_epoch)[-1]
    weights = spec.get_seat_weights(state, seats, previous_epoch)
    total = int(spec.get_total_seat_weight(state, previous_epoch))
    participating = sum(int(weights[index]) for index in participants)
    leak = spec.is_in_inactivity_leak(state)
    return {
        index: sum(
            net_flag_deltas(
                int(spec.get_base_reward(state, index)),
                int(flag_weight),
                int(spec.WEIGHT_DENOMINATOR),
                participating,
                total,
                leak,
                flag_index == spec.TIMELY_HEAD_FLAG_INDEX,
            )[2]
            for flag_index, flag_weight in enumerate(spec.PARTICIPATION_FLAG_WEIGHTS)
        )
        for index in indices
    }


def check_deltas(spec, state, participants, inactivity_penalties=None):
    """
    Process rewards and penalties, and return the balance change of every
    eligible validator, checked against ``expected_flag_deltas`` plus any
    expected inactivity penalties.
    """
    previous_epoch = spec.get_previous_epoch(state)
    set_participation(spec, state, previous_epoch, participants)
    spec.process_inactivity_updates(state)
    expected = expected_flag_deltas(spec, state, participants)
    if inactivity_penalties is not None:
        for index, penalty in inactivity_penalties(state).items():
            expected[index] -= penalty
    balances = [int(balance) for balance in state.balances]
    yield "pre", state
    spec.process_rewards_and_penalties(state)
    yield "post", state
    actual = {index: int(state.balances[index]) - balances[index] for index in expected}
    for index, delta in expected.items():
        # A penalty larger than the balance is cut at zero
        assert actual[index] == max(delta, -balances[index])
    return actual


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_full_participation_pays_unseated_as_seated(spec, state):
    """
    With every seat holder participating, a validator without a seat earns
    exactly what a seat holder with the same balance earns, which is what every
    active validator earns today with full participation, so issuance is kept.
    """
    next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    signers = set(spec.get_signer_indices(state, previous_epoch))
    unseated = get_unseated_indices(spec, state, previous_epoch)
    assert len(unseated) > 0

    actual = yield from check_deltas(spec, state, signers)

    for index, delta in actual.items():
        base = int(spec.get_base_reward(state, index))
        assert delta == sum(
            base * weight // spec.WEIGHT_DENOMINATOR for weight in spec.PARTICIPATION_FLAG_WEIGHTS
        )


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_partial_participation_pays_unseated_the_average(spec, state):
    """
    With three quarters of the seat weight participating, a validator without a
    seat earns the average net reward of a seat: less than a participating
    seat holder, more than one that missed its duty.
    """
    next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    participants = seated_participants_for_share(spec, state, previous_epoch, 3, 4)
    signers = set(spec.get_signer_indices(state, previous_epoch))
    unseated = get_unseated_indices(spec, state, previous_epoch)

    actual = yield from check_deltas(spec, state, participants)

    absent = [index for index in signers if index not in participants]
    assert len(absent) > 0
    assert len(unseated) > 0
    for index in unseated:
        assert actual[index] > 0
        for other in participants:
            if (
                state.validators[other].effective_balance
                == state.validators[index].effective_balance
            ):
                assert actual[index] < actual[other]
        for other in absent:
            if (
                state.validators[other].effective_balance
                == state.validators[index].effective_balance
            ):
                assert actual[index] > actual[other]


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_seat_holder_delta_scales_with_seats_not_balance(spec, state):
    """
    With three quarters of the seat weight participating, what a seat holder
    earns or pays beyond the average on its own balance grows with the seats it
    holds and does not depend on its balance: an absent holder of two seats
    pays twice what an absent holder of one seat pays, whatever their balances.
    """
    next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    seats = spec.get_seat_lists(state, previous_epoch)[-1]
    seat_counts = spec.get_seat_counts(state, seats, previous_epoch)
    participants = seated_participants_for_share(spec, state, previous_epoch, 3, 4)
    absent = [
        index
        for index in spec.get_signer_indices(state, previous_epoch)
        if index not in participants
    ]
    single = [index for index in absent if seat_counts[index] == 1]
    double = [index for index in absent if seat_counts[index] == 2]
    assert len(single) >= 2
    assert len(double) >= 1
    # Halve one single-seat holder's balance
    low = single[1]
    state.validators[low].effective_balance //= 2
    state.balances[low] = state.validators[low].effective_balance

    actual = yield from check_deltas(spec, state, participants)

    averages = average_deltas(spec, state, absent, participants)
    beyond = {index: actual[index] - averages[index] for index in absent}
    assert beyond[single[0]] < 0
    # Integer division rounds each of the three flags' parts separately
    assert abs(beyond[low] - beyond[single[0]]) <= 6
    assert abs(beyond[double[0]] - 2 * beyond[single[0]]) <= 6


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_seat_holder_deltas_sum_to_zero(spec, state):
    """
    With three quarters of the seat weight participating, the average is
    positive, so what seat holders earn and pay beyond it sums to zero:
    issuance is the average net reward of a seat on every validator's balance.
    """
    next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    participants = seated_participants_for_share(spec, state, previous_epoch, 3, 4)
    signers = spec.get_signer_indices(state, previous_epoch)

    actual = yield from check_deltas(spec, state, participants)

    averages = average_deltas(spec, state, signers, participants)
    beyond = [actual[index] - averages[index] for index in signers]
    assert max(beyond) > 0 > min(beyond)
    # Integer division loses at most a few Gwei per holder and flag
    assert abs(sum(beyond)) <= 6 * len(signers)


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_low_participation_pays_unseated_only_head(spec, state):
    """
    With a quarter of the seat weight participating, the average source and
    target rewards of a seat are negative, so a validator without a seat gets
    nothing for them and is not penalized. The head flag has no penalty, so it
    still earns the average head reward.
    """
    next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    participants = seated_participants_for_share(spec, state, previous_epoch, 1, 4)
    unseated = get_unseated_indices(spec, state, previous_epoch)

    actual = yield from check_deltas(spec, state, participants)

    for index in unseated:
        assert actual[index] > 0
        base = int(spec.get_base_reward(state, index))
        head_weight = spec.PARTICIPATION_FLAG_WEIGHTS[spec.TIMELY_HEAD_FLAG_INDEX]
        assert actual[index] < base * head_weight // spec.WEIGHT_DENOMINATOR


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_leak_unseated_neither_paid_nor_penalized(spec, state):
    """
    In a leak nobody earns flag rewards. A validator without a seat is neither
    rewarded nor penalized, as a participating validator is today, and pays no
    inactivity penalty. A seat holder that missed its target pays both
    penalties.
    """
    for _ in range(int(spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY) + 3):
        next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    previous_epoch = spec.get_previous_epoch(state)
    participants = seated_participants_for_share(spec, state, previous_epoch, 1, 2)
    signers = set(spec.get_signer_indices(state, previous_epoch))
    unseated = get_unseated_indices(spec, state, previous_epoch)

    def inactivity_penalties(state):
        return {
            index: int(state.validators[index].effective_balance)
            * int(state.inactivity_scores[index])
            // int(spec.config.INACTIVITY_SCORE_BIAS * spec.INACTIVITY_PENALTY_QUOTIENT_BELLATRIX)
            for index in signers
            if index not in participants
        }

    actual = yield from check_deltas(spec, state, participants, inactivity_penalties)

    for index in unseated:
        assert actual[index] == 0
    for index in participants:
        assert actual[index] == 0
    assert all(actual[index] < 0 for index in signers if index not in participants)


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_slashed_unseated_penalized(spec, state):
    """
    A slashed validator without a seat is penalized as a non-participant, not
    paid the average.
    """
    next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    signers = set(spec.get_signer_indices(state, previous_epoch))
    slashed_index = get_unseated_indices(spec, state, previous_epoch)[0]
    state.validators[slashed_index].slashed = True

    actual = yield from check_deltas(spec, state, signers)

    assert actual[slashed_index] < 0


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_inactivity_scores_move_only_for_seat_holders(spec, state):
    """
    In a leak, a seat holder that missed its target gains
    ``INACTIVITY_SCORE_BIAS`` and one that met it loses one point. A validator
    without a seat had no duty, so its score does not move, unless it is
    slashed.
    """
    for _ in range(int(spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY) + 3):
        next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    previous_epoch = spec.get_previous_epoch(state)
    participants = seated_participants_for_share(spec, state, previous_epoch, 1, 2)
    signers = set(spec.get_signer_indices(state, previous_epoch))
    unseated = get_unseated_indices(spec, state, previous_epoch)
    set_participation(spec, state, previous_epoch, participants)
    for index in range(len(state.validators)):
        state.inactivity_scores[index] = 10
    slashed_index = unseated[0]
    state.validators[slashed_index].slashed = True

    yield from run_epoch_processing_with(spec, state, "process_inactivity_updates")

    for index in unseated:
        if index != slashed_index:
            assert state.inactivity_scores[index] == 10
    # A slashed validator counts as missing its duty, with or without a seat
    assert state.inactivity_scores[slashed_index] == 10 + spec.config.INACTIVITY_SCORE_BIAS
    for index in participants:
        assert state.inactivity_scores[index] == 9
    for index in signers:
        if index not in participants:
            assert state.inactivity_scores[index] == 10 + spec.config.INACTIVITY_SCORE_BIAS


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_inactivity_scores_recover_without_seat(spec, state):
    """
    Outside a leak every score recovers, including that of a validator without
    a seat.
    """
    next_epoch(spec, state)
    assert not spec.is_in_inactivity_leak(state)
    previous_epoch = spec.get_previous_epoch(state)
    unseated = get_unseated_indices(spec, state, previous_epoch)
    for index in range(len(state.validators)):
        state.inactivity_scores[index] = 20

    yield from run_epoch_processing_with(spec, state, "process_inactivity_updates")

    for index in unseated:
        assert state.inactivity_scores[index] == 20 - spec.config.INACTIVITY_SCORE_RECOVERY_RATE
