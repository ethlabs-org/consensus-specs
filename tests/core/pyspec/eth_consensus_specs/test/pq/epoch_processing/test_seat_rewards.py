from eth_consensus_specs.test.context import spec_state_test, with_phases, with_presets
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.seats import (
    get_unseated_indices,
    seat_leaver,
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
    seat holder of seat weight ``w`` that misses a flag also pays
    ``1 / SEAT_PENALTY_QUOTIENT`` of the penalty on a base reward of ``w / T``
    of all active validators' base rewards, and nothing for the head flag.
    """
    previous_epoch = spec.get_previous_epoch(state)
    seats = spec.get_seats(state, previous_epoch)
    cap = int(spec.config.SEAT_INACTIVITY_SCORE_CAP)
    weights = {}
    for holder in seats:
        if spec.is_active_validator(state.validators[holder], previous_epoch):
            weights[holder] = weights.get(holder, 0) + 1
    if cap > 0:
        for holder, count in list(weights.items()):
            score = min(int(state.inactivity_scores[holder]), cap)
            weights[holder] = count * (cap * cap - score * score) // cap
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
                _, seat_penalty = flag_reward_and_penalty(seat_base, *args)
                delta -= seat_penalty // int(spec.config.SEAT_PENALTY_QUOTIENT)
        deltas[index] = delta
    return deltas


def attester_rewards(spec, state, indices, participants):
    """
    The rewards of a validator that has every flag, on each of ``indices``'
    own balance, summed over the flags: what a validator without a seat earns.
    """
    previous_epoch = spec.get_previous_epoch(state)
    weights = spec.get_seat_weights(state, previous_epoch)
    total = int(spec.get_total_seat_weight(state, previous_epoch))
    leak = spec.is_in_inactivity_leak(state)
    return {
        index: sum(
            flag_reward_and_penalty(
                int(spec.get_base_reward(state, index)),
                int(flag_weight),
                int(spec.WEIGHT_DENOMINATOR),
                sum(int(weights[i]) for i in flag_participants(participants, flag_index)),
                total,
                leak,
                flag_index == spec.TIMELY_HEAD_FLAG_INDEX,
            )[0]
            for flag_index, flag_weight in enumerate(spec.PARTICIPATION_FLAG_WEIGHTS)
        )
        for index in indices
    }


def seat_charge(spec, state, index, flag_indices):
    """
    What a seat holder pays for missing ``flag_indices``:
    ``1 / SEAT_PENALTY_QUOTIENT`` of the source and target penalties of the
    stake its seat weight stands for, and nothing for the head flag, written
    out apart from the spec.
    """
    previous_epoch = spec.get_previous_epoch(state)
    weight = int(spec.get_seat_weights(state, previous_epoch)[index])
    total = int(spec.get_total_seat_weight(state, previous_epoch))
    increments = int(spec.get_total_active_balance(state)) // int(spec.EFFECTIVE_BALANCE_INCREMENT)
    seat_base = int(spec.get_base_reward_per_increment(state)) * increments * weight // total
    return sum(
        seat_base
        * int(spec.PARTICIPATION_FLAG_WEIGHTS[flag_index])
        // int(spec.WEIGHT_DENOMINATOR)
        // int(spec.config.SEAT_PENALTY_QUOTIENT)
        for flag_index in flag_indices
        if flag_index != spec.TIMELY_HEAD_FLAG_INDEX
    )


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
    earns. One that missed its duty earns the same reward and pays the seat
    charge for source and target. Others' absence reaches a validator only
    through the participation share in the reward.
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
    rewards = attester_rewards(spec, state, unseated + list(signers), participants)
    for index in unseated + list(participants):
        assert actual[index] == rewards[index] > 0
    every_flag = range(len(spec.PARTICIPATION_FLAG_WEIGHTS))
    for index in absent:
        charge = seat_charge(spec, state, index, every_flag)
        assert charge > 0
        assert actual[index] == rewards[index] - charge


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_first_epoch_of_dynasty_pays_previous_epoch_in_old_seats(spec, state):
    """
    At the end of the first epoch of a dynasty, the epoch before is paid in
    the seats of the dynasty before: a validator that has since left its seats
    and missed its vote is penalized as a seat holder, not paid as a validator
    without a seat, and an entrant of the same balance is paid as a validator
    without a seat, more than the leaver.
    """
    leaver = seat_leaver(spec, state)
    next_epoch(spec, state)
    start_epoch = state.dynasty_start_epoch
    while spec.get_current_epoch(state) < start_epoch:
        next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    # Outside a leak, so that seat holders' flag rewards are paid
    state.finalized_checkpoint = spec.Checkpoint(
        epoch=previous_epoch - 1, root=state.finalized_checkpoint.root
    )
    assert not spec.is_in_inactivity_leak(state)
    old_signers = set(spec.get_signer_indices(state, previous_epoch))
    new_signers = set(spec.get_signer_indices(state, start_epoch))
    assert leaver in old_signers - new_signers
    entrants = new_signers - old_signers
    assert len(entrants) > 0

    actual = yield from check_deltas(spec, state, old_signers - {leaver})

    for index in entrants:
        assert actual[index] > 0
    balance = state.validators[leaver].effective_balance
    peers = [index for index in entrants if state.validators[index].effective_balance == balance]
    assert len(peers) > 0
    for index in peers:
        assert actual[leaver] < actual[index]
    every_flag = range(len(spec.PARTICIPATION_FLAG_WEIGHTS))
    rewards = attester_rewards(spec, state, [leaver], old_signers - {leaver})
    assert actual[leaver] == rewards[leaver] - seat_charge(spec, state, leaver, every_flag)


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
    seat_counts = spec.get_seat_counts(state, previous_epoch)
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
    every_flag = range(len(spec.PARTICIPATION_FLAG_WEIGHTS))
    assert charge[single[0]] == seat_charge(spec, state, single[0], every_flag) > 0
    assert charge[low] == charge[single[0]]
    # Integer division rounds the source and target parts separately
    assert abs(charge[double[0]] - 2 * charge[single[0]]) <= 4


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_low_participation_issuance_keeps_rewards(spec, state):
    """
    With a quarter of the seat weight participating, every unslashed validator
    still earns the reward at that share, absent holders keep it, and they pay
    only ``1 / SEAT_PENALTY_QUOTIENT`` of the source and target penalties of the
    seat weight that missed. The total is ``p`` of each base reward less that
    part of ``1 - p`` of each source and target base reward: positive here,
    where today's rule, ``p * p - (1 - p)``, would issue less than nothing.
    """
    next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    participants = seated_participants_for_share(spec, state, previous_epoch, 1, 4)
    weights = spec.get_seat_weights(state, previous_epoch)
    total = int(spec.get_total_seat_weight(state, previous_epoch))
    participating = sum(int(weights[index]) for index in participants)
    unseated = get_unseated_indices(spec, state, previous_epoch)

    actual = yield from check_deltas(spec, state, participants)

    for index in unseated:
        assert actual[index] > 0
    increments = int(spec.get_total_active_balance(state)) // int(spec.EFFECTIVE_BALANCE_INCREMENT)
    total_base = int(spec.get_base_reward_per_increment(state)) * increments
    quotient = int(spec.config.SEAT_PENALTY_QUOTIENT)
    expected = 0
    for flag_index, flag_weight in enumerate(spec.PARTICIPATION_FLAG_WEIGHTS):
        flag_base = total_base * int(flag_weight) // int(spec.WEIGHT_DENOMINATOR)
        expected += flag_base * participating // total
        if flag_index != spec.TIMELY_HEAD_FLAG_INDEX:
            expected -= flag_base * (total - participating) // total // quotient
    assert sum(actual.values()) > 0
    # Integer division loses at most a few Gwei per validator and flag
    assert abs(sum(actual.values()) - expected) <= 6 * len(actual)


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
    Each holder earns the reward of every flag on its own balance. One that has
    only the head flag pays the per-seat charge for source and target, one that
    has only source pays it for target, and one that has source and target but
    misses head pays nothing beyond that reward.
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

    holders = [head_only, no_head, source_only]
    rewards = attester_rewards(spec, state, holders, participants)
    source, target = spec.TIMELY_SOURCE_FLAG_INDEX, spec.TIMELY_TARGET_FLAG_INDEX
    assert actual[no_head] == rewards[no_head]
    head_only_charge = seat_charge(spec, state, head_only, [source, target])
    source_only_charge = seat_charge(spec, state, source_only, [target])
    assert head_only_charge > 0
    assert source_only_charge > 0
    assert actual[head_only] == rewards[head_only] - head_only_charge
    assert actual[source_only] == rewards[source_only] - source_only_charge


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
def test_inactivity_scores_of_validators_without_seat_fall(spec, state):
    """
    In a leak, a seat holder that missed its target gains
    ``INACTIVITY_SCORE_BIAS`` and one that met it loses one point. A validator
    without a seat had no duty, so it counts as having met it and loses one
    point, unless it is slashed. A seat holder whose seats the discount has
    brought to zero weight still has its duty and gains on a miss.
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
    cap = spec.config.SEAT_INACTIVITY_SCORE_CAP
    weightless = min(signers - participants)
    state.inactivity_scores[weightless] = cap
    assert spec.get_seat_weights(state, previous_epoch)[weightless] == 0

    yield from run_epoch_processing_with(spec, state, "process_inactivity_updates")

    for index in unseated:
        if index != slashed_index:
            assert state.inactivity_scores[index] == 9
    # A slashed validator counts as missing its duty, with or without a seat
    assert state.inactivity_scores[slashed_index] == 10 + spec.config.INACTIVITY_SCORE_BIAS
    assert state.inactivity_scores[weightless] == cap + spec.config.INACTIVITY_SCORE_BIAS
    for index in participants:
        assert state.inactivity_scores[index] == 9
    for index in signers:
        if index not in participants and index != weightless:
            assert state.inactivity_scores[index] == 10 + spec.config.INACTIVITY_SCORE_BIAS


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_inactivity_scores_recover_without_seat(spec, state):
    """
    Outside a leak every score recovers, and a validator without a seat also
    loses the point of a validator that met its duty.
    """
    next_epoch(spec, state)
    assert not spec.is_in_inactivity_leak(state)
    previous_epoch = spec.get_previous_epoch(state)
    unseated = get_unseated_indices(spec, state, previous_epoch)
    for index in range(len(state.validators)):
        state.inactivity_scores[index] = 20

    yield from run_epoch_processing_with(spec, state, "process_inactivity_updates")

    for index in unseated:
        assert state.inactivity_scores[index] == 20 - 1 - spec.config.INACTIVITY_SCORE_RECOVERY_RATE
