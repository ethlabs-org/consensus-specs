from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.seats import (
    advance_past_dynasty_start,
    get_dynasty_seats,
    get_unseated_indices,
    seated_participants_for_share,
    set_participation,
)
from eth_consensus_specs.test.helpers.state import next_epoch

SLOW_MAINNET = "seat draws are slow with the mainnet seat count"


def flag_reward_and_penalty(base, weight, denominator, participating, total, leak, is_head):
    """
    For a base reward ``base``, return the reward for having a flag,
    ``base * weight / D * P / T`` and none in a leak, and the penalty for
    missing it, ``base * weight / D`` and none for the head flag.
    """
    reward = 0 if leak else base * weight // denominator * participating // total
    penalty = 0 if is_head else base * weight // denominator
    return reward, penalty


def flag_participants(participants, flag_index):
    """
    ``participants`` is either the validators with every flag, or a mapping
    from each flag index to the validators with that flag.
    """
    if isinstance(participants, dict):
        return participants[flag_index]
    return participants


def expected_flag_deltas(spec, state, participants):
    """
    The deltas of every flag for the previous epoch, from the rule written out
    independently. A slashed validator loses the penalty on its own balance.
    Every other validator earns the reward on its own balance, seat or not. A
    seat holder of seat weight ``w`` that misses a flag also loses the reward
    and the penalty on a base reward of ``w / T`` of all active validators'
    base rewards.
    """
    previous_epoch = spec.get_previous_epoch(state)
    cap = int(spec.config.SEAT_INACTIVITY_SCORE_CAP)
    weights = {}
    for seats in spec.get_seat_lists(state, previous_epoch):
        counts = {}
        for holder in seats:
            if spec.is_active_validator(state.validators[holder], previous_epoch):
                counts[holder] = counts.get(holder, 0) + 1
        for holder, count in counts.items():
            if cap > 0:
                score = min(int(state.inactivity_scores[holder]), cap)
                count = count * (cap * cap - score * score) // cap
            weights[holder] = weights.get(holder, 0) + count
    total = max(1, sum(weights.values()))
    leak = spec.is_in_inactivity_leak(state)
    denominator = int(spec.WEIGHT_DENOMINATOR)
    increments = int(spec.get_total_active_balance(state)) // int(spec.EFFECTIVE_BALANCE_INCREMENT)
    per_increment = int(spec.get_base_reward_per_increment(state))

    deltas = {}
    for index in spec.get_eligible_validator_indices(state):
        base = int(spec.get_base_reward(state, index))
        seat_base = increments * per_increment * weights.get(index, 0) // total
        delta = 0
        for flag_index, flag_weight in enumerate(spec.PARTICIPATION_FLAG_WEIGHTS):
            attesters = {
                index
                for index in flag_participants(participants, flag_index)
                if not state.validators[index].slashed
            }
            participating = sum(weights.get(index, 0) for index in attesters)
            args = (
                int(flag_weight),
                denominator,
                participating,
                total,
                leak,
                flag_index == spec.TIMELY_HEAD_FLAG_INDEX,
            )
            reward, penalty = flag_reward_and_penalty(base, *args)
            if state.validators[index].slashed:
                delta -= penalty
                continue
            delta += reward
            if weights.get(index, 0) > 0 and index not in attesters:
                seat_reward, seat_penalty = flag_reward_and_penalty(seat_base, *args)
                delta -= seat_reward + seat_penalty
        deltas[index] = delta
    return deltas


def attester_rewards(spec, state, indices, participants):
    """
    The rewards of a validator that has every flag, on each of ``indices``'
    own balance, summed over the flags: what a validator without a seat earns.
    """
    previous_epoch = spec.get_previous_epoch(state)
    weights = [0] * len(state.validators)
    for seats in spec.get_seat_lists(state, previous_epoch):
        for index, weight in enumerate(spec.get_seat_weights(state, seats, previous_epoch)):
            weights[index] += int(weight)
    total = max(1, sum(weights))
    participating = sum(weights[index] for index in participants)
    leak = spec.is_in_inactivity_leak(state)
    return {
        index: sum(
            flag_reward_and_penalty(
                int(spec.get_base_reward(state, index)),
                int(flag_weight),
                int(spec.WEIGHT_DENOMINATOR),
                participating,
                total,
                leak,
                flag_index == spec.TIMELY_HEAD_FLAG_INDEX,
            )[0]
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
    if isinstance(participants, dict):
        set_participation(spec, state, previous_epoch, set())
        for flag_index, indices in participants.items():
            for index in indices:
                state.previous_epoch_participation[index] = spec.add_flag(
                    state.previous_epoch_participation[index], flag_index
                )
    else:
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
def test_partial_participation_pays_unseated_as_attesters(spec, state):
    """
    With three quarters of the seat weight participating, a validator without a
    seat earns exactly what a participating seat holder with the same balance
    earns, and more than one that missed its duty: others' absence reaches it
    only through the participation share in the reward.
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
    rewards = attester_rewards(spec, state, unseated + list(participants), participants)
    for index in unseated + list(participants):
        assert actual[index] == rewards[index] > 0
    for index in absent:
        assert actual[index] < 0


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_absent_holder_pays_per_seat_not_per_balance(spec, state):
    """
    With three quarters of the seat weight participating, what an absent seat
    holder pays beyond its own reward grows with the seats it holds and does
    not depend on its balance: an absent holder of two seats pays twice what an
    absent holder of one seat pays, whatever their balances.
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

    rewards = attester_rewards(spec, state, absent, participants)
    charge = {index: rewards[index] - actual[index] for index in absent}
    assert charge[single[0]] > rewards[single[0]]
    assert charge[low] == charge[single[0]]
    # Integer division rounds each of the three flags' parts separately
    assert abs(charge[double[0]] - 2 * charge[single[0]]) <= 6


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_low_participation_issuance_follows_today(spec, state):
    """
    With a quarter of the seat weight participating, validators without a seat
    still earn the participating reward, absent seat holders pay for the
    misses, and the total is what today's rule issues when a quarter of all
    stake participates: ``p * p - (1 - p)`` of each source and target base
    reward and ``p * p`` of each head base reward, negative here.
    """
    next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    participants = seated_participants_for_share(spec, state, previous_epoch, 1, 4)
    seats = spec.get_seat_lists(state, previous_epoch)[-1]
    weights = spec.get_seat_weights(state, seats, previous_epoch)
    total = int(spec.get_total_seat_weight(state, previous_epoch))
    participating = sum(int(weights[index]) for index in participants)
    unseated = get_unseated_indices(spec, state, previous_epoch)

    actual = yield from check_deltas(spec, state, participants)

    for index in unseated:
        assert actual[index] > 0
    increments = int(spec.get_total_active_balance(state)) // int(spec.EFFECTIVE_BALANCE_INCREMENT)
    total_base = int(spec.get_base_reward_per_increment(state)) * increments
    today = 0
    for flag_index, flag_weight in enumerate(spec.PARTICIPATION_FLAG_WEIGHTS):
        flag_base = total_base * int(flag_weight) // int(spec.WEIGHT_DENOMINATOR)
        today += flag_base * participating * participating // (total * total)
        if flag_index != spec.TIMELY_HEAD_FLAG_INDEX:
            today -= flag_base * (total - participating) // total
    assert sum(actual.values()) < 0
    # Integer division loses at most a few Gwei per validator and flag
    assert abs(sum(actual.values()) - today) <= 6 * len(actual)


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
def test_slashed_validators_penalized_on_own_balance(spec, state):
    """
    A slashed validator, with or without a seat, is penalized for the source
    and target flags on its own balance, and pays no per-seat charge.
    """
    next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    signers = spec.get_signer_indices(state, previous_epoch)
    slashed_unseated = get_unseated_indices(spec, state, previous_epoch)[0]
    slashed_seated = signers[0]
    for index in (slashed_unseated, slashed_seated):
        state.validators[index].slashed = True

    actual = yield from check_deltas(spec, state, set(signers))

    for index in (slashed_unseated, slashed_seated):
        base = int(spec.get_base_reward(state, index))
        assert actual[index] == -sum(
            base * int(spec.PARTICIPATION_FLAG_WEIGHTS[flag_index]) // spec.WEIGHT_DENOMINATOR
            for flag_index in (spec.TIMELY_SOURCE_FLAG_INDEX, spec.TIMELY_TARGET_FLAG_INDEX)
        )


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_missed_flags_charged_separately(spec, state):
    """
    An absent seat holder that has only the head flag pays the per-seat charge
    for source and target but not for head, one that has only source and
    target pays only the per-seat head reward back, and one that has only
    source pays the target and head charges.
    """
    next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    signers = spec.get_signer_indices(state, previous_epoch)
    head_only, no_head, source_only = signers[0], signers[1], signers[2]
    rest = set(signers[3:])
    participants = {
        spec.TIMELY_SOURCE_FLAG_INDEX: rest | {no_head, source_only},
        spec.TIMELY_TARGET_FLAG_INDEX: rest | {no_head},
        spec.TIMELY_HEAD_FLAG_INDEX: rest | {head_only},
    }

    actual = yield from check_deltas(spec, state, participants)

    rewards = attester_rewards(spec, state, [no_head], rest)
    assert actual[head_only] < 0 < actual[no_head] < rewards[no_head]
    assert actual[source_only] < 0


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_fully_discounted_holder_paid_as_unseated(spec, state):
    """
    A seat holder whose inactivity score reaches ``SEAT_INACTIVITY_SCORE_CAP``
    has no seat weight, so it earns flag rewards as a validator without a seat
    and pays no per-seat charge, only its inactivity penalty.
    """
    next_epoch(spec, state)
    assert not spec.is_in_inactivity_leak(state)
    previous_epoch = spec.get_previous_epoch(state)
    signers = spec.get_signer_indices(state, previous_epoch)
    discounted = signers[0]
    participants = set(signers[1:])
    # An absent holder gains the bias and recovers the recovery rate this epoch
    state.inactivity_scores[discounted] = (
        spec.config.SEAT_INACTIVITY_SCORE_CAP
        + spec.config.INACTIVITY_SCORE_RECOVERY_RATE
        - spec.config.INACTIVITY_SCORE_BIAS
    )

    def inactivity_penalties(state):
        return {
            discounted: int(state.validators[discounted].effective_balance)
            * int(state.inactivity_scores[discounted])
            // int(spec.config.INACTIVITY_SCORE_BIAS * spec.INACTIVITY_PENALTY_QUOTIENT_BELLATRIX)
        }

    actual = yield from check_deltas(spec, state, participants, inactivity_penalties)

    assert state.inactivity_scores[discounted] == spec.config.SEAT_INACTIVITY_SCORE_CAP
    rewards = attester_rewards(spec, state, [discounted], participants)
    assert actual[discounted] == rewards[discounted] - inactivity_penalties(state)[discounted]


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


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_configured_state_test({"SEAT_QUORUM_DYNASTIES": 2})
def test_dual_quorum_charges_holder_of_older_list(spec, state):
    """
    With ``SEAT_QUORUM_DYNASTIES`` of 2, a validator that holds seats only in
    the dynasty before the one in effect still votes in both quorums, so when
    it misses it pays the per-seat charge for those seats, like any holder.
    Seat weight is summed over both lists, so each seat is charged half of
    what it is with one list.
    """
    next_epoch(spec, state)
    advance_past_dynasty_start(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    assert previous_epoch >= state.dynasty_start_epoch
    old_seats = get_dynasty_seats(spec, state, state.dynasty - 1)
    new_seats = get_dynasty_seats(spec, state, state.dynasty)
    leavers = [index for index in set(old_seats) if index not in new_seats]
    assert len(leavers) > 0
    leaver = leavers[0]
    # Leave the leak that the empty epochs before started
    state.finalized_checkpoint = spec.Checkpoint(
        epoch=previous_epoch - 1, root=state.finalized_checkpoint.root
    )
    assert not spec.is_in_inactivity_leak(state)
    participants = {
        index for index in spec.get_signer_indices(state, previous_epoch) if index != leaver
    }

    actual = yield from check_deltas(spec, state, participants)

    rewards = attester_rewards(spec, state, [leaver], participants)
    assert actual[leaver] < rewards[leaver]
