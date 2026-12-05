from eth_consensus_specs.test.context import spec_state_test, with_config_overrides, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_to
from eth_consensus_specs.test.helpers.pq.dynasty import seat_half
from eth_consensus_specs.test.helpers.state import next_epoch


def set_previous_flags(spec, state, participants_by_flag):
    for index in range(len(state.validators)):
        flags = spec.ParticipationFlags(0)
        for flag_index, participants in participants_by_flag.items():
            if index in participants:
                flags = spec.add_flag(flags, flag_index)
        state.previous_epoch_participation[index] = flags


def run_rewards(spec, state):
    pre_balances = list(state.balances)
    yield "pre", state
    spec.process_rewards_and_penalties(state)
    yield "post", state
    return [int(state.balances[i]) - int(pre_balances[i]) for i in range(len(state.validators))]


def prepare(spec, state):
    seat_half(spec, state)
    for _ in range(2):
        next_epoch(spec, state)
    run_epoch_processing_to(spec, state, "process_rewards_and_penalties")
    previous_epoch = spec.get_previous_epoch(state)
    duties = {
        flag_index: spec.get_flag_duty_indices(state, flag_index, previous_epoch)
        for flag_index in range(len(spec.PARTICIPATION_FLAG_WEIGHTS))
    }
    return duties


def increments(spec, state, indices):
    return int(sum(int(state.validators[i].effective_balance) for i in indices)) // int(
        spec.EFFECTIVE_BALANCE_INCREMENT
    )


def expected_flag_delta(spec, state, index, flag_index, duty, participants):
    """
    The delta of one flag, computed from the rule in prose: a participant earns
    its share at the duty's participation rate, a missing duty holder loses its
    weight (except for the head flag), and a validator without the duty earns
    the duty holders' average net reward if positive.
    """
    base = int(spec.get_base_reward(state, index))
    weight = int(spec.PARTICIPATION_FLAG_WEIGHTS[flag_index])
    denominator = int(spec.WEIGHT_DENOMINATOR)
    p = increments(spec, state, participants)
    d = increments(spec, state, duty)
    reward = base * weight * p // (d * denominator)
    penalty = 0 if flag_index == spec.TIMELY_HEAD_FLAG_INDEX else base * weight // denominator
    if index in participants:
        return reward
    if index in duty:
        return -penalty
    net = reward * p - penalty * (d - p)
    return max(0, net) // d


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"HEAD_VOTE_SUBSET_DIVISOR": 4})
def test_full_participation_pays_everyone_alike(spec, state):
    duties = prepare(spec, state)
    set_previous_flags(spec, state, duties)
    deltas = yield from run_rewards(spec, state)

    with_duty = set().union(*duties.values())
    without_duty = [i for i in range(len(state.validators)) if i not in with_duty]
    assert len(without_duty) > 0
    # Validators with equal effective balance earn the same, duty or not
    by_balance = {}
    for index in range(len(state.validators)):
        by_balance.setdefault(state.validators[index].effective_balance, set()).add(deltas[index])
    for values in by_balance.values():
        assert max(values) - min(values) <= len(spec.PARTICIPATION_FLAG_WEIGHTS)
    assert all(delta > 0 for delta in deltas)


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"HEAD_VOTE_SUBSET_DIVISOR": 4})
def test_partial_participation_unseated_get_average(spec, state):
    duties = prepare(spec, state)
    participants = {}
    for flag_index, duty in duties.items():
        ordered = sorted(duty)
        # Three quarters of each duty set participate
        participants[flag_index] = set(ordered[: (3 * len(ordered)) // 4])
    set_previous_flags(spec, state, participants)
    deltas = yield from run_rewards(spec, state)

    for index in range(len(state.validators)):
        expected = sum(
            expected_flag_delta(
                spec, state, index, flag_index, duties[flag_index], participants[flag_index]
            )
            for flag_index in duties
        )
        assert deltas[index] == expected


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"HEAD_VOTE_SUBSET_DIVISOR": 4})
def test_low_participation_unseated_get_nothing(spec, state):
    duties = prepare(spec, state)
    participants = {}
    for flag_index, duty in duties.items():
        ordered = sorted(duty)
        participants[flag_index] = set(ordered[: len(ordered) // 4])
    set_previous_flags(spec, state, participants)
    deltas = yield from run_rewards(spec, state)

    with_duty = set().union(*duties.values())
    assert len(with_duty) < len(state.validators)
    head_duty = duties[spec.TIMELY_HEAD_FLAG_INDEX]
    for index in range(len(state.validators)):
        if index in with_duty:
            continue
        # Only the head flag, which has no penalty, pays a positive average
        expected = expected_flag_delta(
            spec,
            state,
            index,
            spec.TIMELY_HEAD_FLAG_INDEX,
            head_duty,
            participants[spec.TIMELY_HEAD_FLAG_INDEX],
        )
        assert deltas[index] == expected


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"HEAD_VOTE_SUBSET_DIVISOR": 4})
def test_flags_without_duty_are_ignored(spec, state):
    """
    Flags left by the fork on validators without the duty change neither the
    participation rate nor anyone's reward.
    """
    duties = prepare(spec, state)
    everyone = set(range(len(state.validators)))
    set_previous_flags(spec, state, dict.fromkeys(duties, everyone))
    deltas_all = yield from run_rewards(spec, state)

    expected = [
        sum(
            expected_flag_delta(spec, state, index, flag_index, duty, duty)
            for flag_index, duty in duties.items()
        )
        for index in range(len(state.validators))
    ]
    assert deltas_all == expected


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"HEAD_VOTE_SUBSET_DIVISOR": 4})
def test_no_participation_pays_nobody(spec, state):
    """
    With no flag set, nobody earns a reward: validators without a duty get
    nothing and duty holders lose their source and target weight.
    """
    duties = prepare(spec, state)
    set_previous_flags(spec, state, {})
    deltas = yield from run_rewards(spec, state)

    finality_duty = duties[spec.TIMELY_TARGET_FLAG_INDEX]
    assert len(finality_duty) < len(state.validators)
    for index in range(len(state.validators)):
        if index in finality_duty:
            assert deltas[index] < 0
        else:
            assert deltas[index] == 0


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"HEAD_VOTE_SUBSET_DIVISOR": 4})
def test_leak_charges_only_finality_duty_and_slashed(spec, state):
    """
    In an inactivity leak, only seat holders that miss the target and slashed
    validators gain inactivity score and pay inactivity penalties; validators
    without a finality duty neither gain score nor lose balance.
    """
    seat_half(spec, state)
    for _ in range(spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY + 2):
        next_epoch(spec, state)
    run_epoch_processing_to(spec, state, "process_inactivity_updates")
    assert spec.is_in_inactivity_leak(state)
    previous_epoch = spec.get_previous_epoch(state)
    finality_duty = spec.get_finality_voter_indices(state, previous_epoch)
    unseated = [i for i in range(len(state.validators)) if i not in finality_duty]
    slashed_unseated = unseated[0]
    state.validators[slashed_unseated].slashed = True
    participants = set(sorted(finality_duty)[: len(finality_duty) // 2])
    target = spec.TIMELY_TARGET_FLAG_INDEX
    set_previous_flags(spec, state, {target: participants})
    for index in range(len(state.validators)):
        state.inactivity_scores[index] = spec.Uint64(8)
    pre_balances = list(state.balances)

    yield "pre", state
    spec.process_inactivity_updates(state)
    spec.process_rewards_and_penalties(state)
    yield "post", state

    for index in range(len(state.validators)):
        delta = int(state.balances[index]) - int(pre_balances[index])
        score = state.inactivity_scores[index]
        if index in participants:
            assert score == 7
        elif index in finality_duty or index == slashed_unseated:
            assert score == 8 + spec.config.INACTIVITY_SCORE_BIAS
            assert delta < 0
        else:
            assert score == 8
            assert delta == 0
