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


def expected_flag_deltas(spec, state, participants):
    """
    The deltas of every flag for the previous epoch, from the rule written out
    independently: a seat holder earns ``base * weight / D * P / T`` for a
    flag it has and loses ``base * weight / D`` for a source or target flag it
    misses, where ``P / T`` is the share of seat weight with the flag. A
    validator without a seat earns ``reward * P / T - penalty * (T - P) / T``
    when that is positive, and nothing otherwise.
    """
    previous_epoch = spec.get_previous_epoch(state)
    seats = spec.get_seats(state, previous_epoch)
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

    deltas = {}
    for index in spec.get_eligible_validator_indices(state):
        base = int(spec.get_base_reward(state, index))
        delta = 0
        for flag_index, flag_weight in enumerate(spec.PARTICIPATION_FLAG_WEIGHTS):
            weight = int(flag_weight)
            reward = 0 if leak else base * weight // denominator * participating // total
            penalty = (
                0 if flag_index == spec.TIMELY_HEAD_FLAG_INDEX else base * weight // denominator
            )
            if index in weights or state.validators[index].slashed:
                delta += reward if index in attesters else -penalty
            else:
                average = (
                    reward * participating // total - penalty * (total - participating) // total
                )
                delta += max(0, average)
        deltas[index] = delta
    return deltas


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
def test_first_epoch_of_dynasty_pays_previous_epoch_in_old_seats(spec, state):
    """
    At the end of the first epoch of a dynasty, the epoch before is paid in
    the seats of the dynasty before: a validator that has since left its seats
    and missed its vote is penalized as a seat holder, not paid as a validator
    without a seat, and an entrant is paid as a validator without a seat.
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

    assert actual[leaver] < 0
    for index in entrants:
        assert actual[index] > 0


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
