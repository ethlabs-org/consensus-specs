import math

from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.pq.seats import count_seats, run_epoch_processing_capturing
from eth_consensus_specs.test.helpers.state import next_epoch


def full_flags(spec):
    flags = spec.ParticipationFlags(0)
    for flag_index in range(len(spec.PARTICIPATION_FLAG_WEIGHTS)):
        flags = spec.add_flag(flags, flag_index)
    return flags


def set_previous_participation(spec, state, participants):
    for index in range(len(state.validators)):
        state.previous_epoch_participation[index] = (
            full_flags(spec) if index in participants else spec.ParticipationFlags(0)
        )


def choose_participants(spec, state, epoch, share):
    """
    Seat holders, taken in index order, until they hold at least ``share`` of
    the seats of ``epoch``.
    """
    counts = count_seats(spec, state, epoch)
    total = sum(counts.values())
    participants, seats = set(), 0
    for index in sorted(counts):
        if seats >= share * total:
            break
        participants.add(index)
        seats += counts[index]
    return participants, seats, total


def expected_flag_delta(spec, state, index, flag_index, counts, participating, total, leak):
    """
    The flag delta of ``index``, derived from the rule: seated validators earn
    on their own flags with participation measured in seats, unseated ones earn
    the seated average ``p * p * reward - (1 - p) * penalty``, floored at zero.
    """
    base = int(spec.get_base_reward(state, index))
    weight = int(spec.PARTICIPATION_FLAG_WEIGHTS[flag_index])
    denominator = int(spec.WEIGHT_DENOMINATOR)
    is_head = flag_index == spec.TIMELY_HEAD_FLAG_INDEX
    if index in counts:
        if spec.has_flag(state.previous_epoch_participation[index], flag_index):
            return 0 if leak else base * weight * participating // (total * denominator)
        return 0 if is_head else -(base * weight // denominator)
    gain = 0 if leak else participating * participating
    loss = 0 if is_head else (total - participating) * total
    if gain <= loss:
        return 0
    # The average per unit of base reward, rounded down to a ``1 / total`` step
    return base * weight * ((gain - loss) // total) // (total * denominator)


def advance_into_leak(spec, state):
    """
    Advance through empty epochs until the current epoch ends in a leak.
    """
    while not spec.is_in_inactivity_leak(state):
        next_epoch(spec, state)


def expected_inactivity_penalty(spec, state, index, counts, leak):
    """
    The inactivity penalty of ``index``, from a score of zero before
    ``process_inactivity_updates``: a seated validator without the target flag
    gains ``INACTIVITY_SCORE_BIAS``, which the recovery cancels outside a leak,
    and an unseated one has no duty and no penalty.
    """
    participation = state.previous_epoch_participation[index]
    if index not in counts or spec.has_flag(participation, spec.TIMELY_TARGET_FLAG_INDEX):
        return 0
    score = spec.config.INACTIVITY_SCORE_BIAS if leak else 0
    return int(
        state.validators[index].effective_balance
        * score
        // (spec.config.INACTIVITY_SCORE_BIAS * spec.INACTIVITY_PENALTY_QUOTIENT_BELLATRIX)
    )


def run_rewards_test(spec, state, share, leak=False):
    """
    Holders of ``share`` of the previous epoch's seats participated with every
    flag, and nobody else. Check every validator's balance change.
    """
    for _ in range(3):
        next_epoch(spec, state)
    if leak:
        advance_into_leak(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    participants, participating, total = choose_participants(spec, state, previous_epoch, share)
    set_previous_participation(spec, state, participants)
    for index in range(len(state.validators)):
        state.inactivity_scores[index] = 0
    counts = count_seats(spec, state, previous_epoch)
    expected = [
        sum(
            expected_flag_delta(spec, state, index, flag, counts, participating, total, leak)
            for flag in range(len(spec.PARTICIPATION_FLAG_WEIGHTS))
        )
        - expected_inactivity_penalty(spec, state, index, counts, leak)
        for index in range(len(state.validators))
    ]
    pre = {}

    def capture(state):
        assert spec.is_in_inactivity_leak(state) == leak
        pre["balances"] = [int(balance) for balance in state.balances]

    yield from run_epoch_processing_capturing(spec, state, "process_rewards_and_penalties", capture)

    for index in range(len(state.validators)):
        assert int(state.balances[index]) - pre["balances"][index] == expected[index]
    return counts, participants, participating, total, expected


@with_phases([PQ])
@spec_state_test
def test_rewards_seated_and_unseated(spec, state):
    counts, participants, _, _, expected = yield from run_rewards_test(spec, state, 0.9)
    unseated = [i for i in range(len(state.validators)) if i not in counts]
    seated_offline = [i for i in counts if i not in participants]
    assert len(unseated) > 0
    assert len(seated_offline) > 0
    # Unseated validators earn less than participants but more than seated non-participants
    for index in unseated:
        assert 0 < expected[index] < expected[min(participants)]
    for index in seated_offline:
        assert expected[index] < 0


@with_phases([PQ])
@spec_state_test
def test_rewards_unseated_full_participation_match_participants(spec, state):
    """
    With every seat participating, an unseated validator earns exactly what a
    participant with the same balance earns, so issuance is that of the full
    validator set.
    """
    counts, participants, _, _, expected = yield from run_rewards_test(spec, state, 1.0)
    unseated = [i for i in range(len(state.validators)) if i not in counts]
    assert len(unseated) > 0
    for index in unseated:
        assert expected[index] == expected[min(participants)]


@with_phases([PQ])
@spec_state_test
def test_rewards_unseated_low_participation(spec, state):
    """
    Below a participating share of about 0.62, the seated average for source
    and target is negative, so unseated validators earn only the head reward.
    """
    counts, _, participating, total, expected = yield from run_rewards_test(spec, state, 0.5)
    assert participating * participating < (total - participating) * total
    unseated = [i for i in range(len(state.validators)) if i not in counts]
    assert len(unseated) > 0
    for index in unseated:
        base = spec.get_base_reward(state, index)
        head_weight = spec.PARTICIPATION_FLAG_WEIGHTS[spec.TIMELY_HEAD_FLAG_INDEX]
        head_only = (
            base
            * head_weight
            * (participating * participating // total)
            // (total * spec.WEIGHT_DENOMINATOR)
        )
        assert 0 < expected[index] == head_only


@with_phases([PQ])
@spec_state_test
def test_rewards_unseated_zero_in_leak(spec, state):
    counts, _, _, _, expected = yield from run_rewards_test(spec, state, 0.9, leak=True)
    for index in range(len(state.validators)):
        if index not in counts:
            assert expected[index] == 0


@with_phases([PQ])
@spec_state_test
def test_inactivity_scores_unseated_unchanged_in_leak(spec, state):
    advance_into_leak(spec, state)
    set_previous_participation(spec, state, set())
    for index in range(len(state.validators)):
        state.inactivity_scores[index] = 8
    counts = count_seats(spec, state, spec.get_previous_epoch(state))

    yield from run_epoch_processing_with(spec, state, "process_inactivity_updates")

    assert spec.is_in_inactivity_leak(state)
    for index in range(len(state.validators)):
        if index in counts:
            assert state.inactivity_scores[index] == 8 + spec.config.INACTIVITY_SCORE_BIAS
        else:
            assert state.inactivity_scores[index] == 8


@with_phases([PQ])
@spec_state_test
def test_inactivity_penalty_only_for_seated(spec, state):
    for _ in range(3):
        next_epoch(spec, state)
    set_previous_participation(spec, state, set())
    for index in range(len(state.validators)):
        state.inactivity_scores[index] = 2**20
    counts = count_seats(spec, state, spec.get_previous_epoch(state))
    _, penalties = spec.get_inactivity_penalty_deltas(state)
    for index in range(len(state.validators)):
        assert (penalties[index] > 0) == (index in counts)
    yield "post", state


def set_current_target_participation(spec, state, participants):
    for index in range(len(state.validators)):
        state.current_epoch_participation[index] = (
            spec.add_flag(spec.ParticipationFlags(0), spec.TIMELY_TARGET_FLAG_INDEX)
            if index in participants
            else spec.ParticipationFlags(0)
        )


def run_justification_with_exit(spec, state, extra_seats):
    """
    A holder of several seats exits at the current epoch, so the current epoch
    has fewer seats than the previous one. Holders of ``ceil(2/3)`` of the
    current epoch's seats plus ``extra_seats`` vote for the current target.
    """
    for _ in range(3):
        next_epoch(spec, state)
    current_epoch = spec.get_current_epoch(state)
    previous_counts = count_seats(spec, state, current_epoch - 1)
    leaver = max(sorted(previous_counts), key=lambda index: previous_counts[index])
    assert previous_counts[leaver] > 1
    state.validators[leaver].exit_epoch = current_epoch
    counts = count_seats(spec, state, current_epoch)
    current_total = sum(counts.values())
    previous_total = sum(previous_counts.values())
    assert current_total == previous_total - previous_counts[leaver]
    needed = math.ceil(2 * current_total / 3) + extra_seats
    # Holders whose seats add up to exactly ``needed``
    reachable = {0: set()}
    for index in sorted(counts):
        for total, chosen in list(reachable.items()):
            if total + counts[index] not in reachable:
                reachable[total + counts[index]] = chosen | {index}
    participants = reachable[needed]
    seats = sum(counts[index] for index in participants)
    assert seats == needed
    set_current_target_participation(spec, state, participants)
    # The same seats would not justify against the previous epoch's total
    assert 3 * seats < 2 * previous_total or extra_seats < 0
    return current_epoch


@with_phases([PQ])
@spec_state_test
def test_justification_against_current_epoch_seats(spec, state):
    current_epoch = run_justification_with_exit(spec, state, 0)

    yield from run_epoch_processing_with(spec, state, "process_justification_and_finalization")

    assert state.current_justified_checkpoint.epoch == current_epoch


@with_phases([PQ])
@spec_state_test
def test_no_justification_one_seat_short(spec, state):
    current_epoch = run_justification_with_exit(spec, state, -1)

    yield from run_epoch_processing_with(spec, state, "process_justification_and_finalization")

    assert state.current_justified_checkpoint.epoch < current_epoch


@with_phases([PQ])
@spec_configured_state_test({"SEAT_COUNT": 16})
def test_slashing_third_of_seats_draws_full_penalty(spec, state):
    """
    Holders of a third of the seats, with much less than a third of the stake,
    are slashed together and lose their whole effective balance.
    """
    next_epoch(spec, state)
    epoch = spec.get_current_epoch(state)
    counts = count_seats(spec, state, epoch)
    total_balance = spec.get_total_active_balance(state)
    slashed, seats = [], 0
    for index in sorted(counts, key=lambda index: -counts[index]):
        if 3 * seats >= spec.config.SEAT_COUNT:
            break
        slashed.append(index)
        seats += counts[index]
    slashed_balance = sum(state.validators[index].effective_balance for index in slashed)
    # Measured by effective balance alone, the penalty would not be full
    assert slashed_balance * spec.PROPORTIONAL_SLASHING_MULTIPLIER_BELLATRIX < total_balance
    pre_slashings = sum(state.slashings)
    for index in slashed:
        spec.slash_validator(state, index)
    total_increments = total_balance // spec.EFFECTIVE_BALANCE_INCREMENT
    assert sum(state.slashings) - pre_slashings == sum(
        max(
            state.validators[index].effective_balance,
            counts[index]
            * total_increments
            // spec.config.SEAT_COUNT
            * spec.EFFECTIVE_BALANCE_INCREMENT,
        )
        for index in slashed
    )
    # Each offender's exit waits for its seat, so each meets the correlation
    # penalty in its own epoch. Visit them in order without resetting the
    # slashings, which the minimal preset keeps for fewer epochs than the
    # withdrawability delay.
    yield "pre", state
    withdrawable_epochs = sorted({state.validators[index].withdrawable_epoch for index in slashed})
    for withdrawable_epoch in withdrawable_epochs:
        due = [i for i in slashed if state.validators[i].withdrawable_epoch == withdrawable_epoch]
        state.slot = spec.compute_start_slot_at_epoch(
            withdrawable_epoch - spec.EPOCHS_PER_SLASHINGS_VECTOR // 2
        )
        pre_balances = {index: int(state.balances[index]) for index in due}
        spec.process_slashings(state)
        # The penalty is the whole effective balance, which exceeds what is left
        for index in due:
            assert 0 < pre_balances[index] <= state.validators[index].effective_balance
            assert state.balances[index] == 0
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_slashing_unseated_records_effective_balance(spec, state):
    next_epoch(spec, state)
    epoch = spec.get_current_epoch(state)
    counts = count_seats(spec, state, epoch)
    unseated = next(i for i in range(len(state.validators)) if i not in counts)
    pre_slashings = sum(state.slashings)
    spec.slash_validator(state, unseated)
    assert sum(state.slashings) - pre_slashings == state.validators[unseated].effective_balance
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_builder_payment_quorum_in_seats(spec, state):
    next_epoch(spec, state)
    next_epoch(spec, state)
    previous_total = sum(count_seats(spec, state, spec.get_previous_epoch(state)).values())
    expected = (
        previous_total
        * spec.BUILDER_PAYMENT_THRESHOLD_NUMERATOR
        // (spec.SLOTS_PER_EPOCH * spec.BUILDER_PAYMENT_THRESHOLD_DENOMINATOR)
    )
    assert spec.get_builder_payment_quorum_threshold(state) == expected
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"SEAT_COUNT": 8})
def test_ptc_drawn_from_all_active(spec, state):
    """
    The payload timeliness committee includes validators without a seat.
    """
    next_epoch(spec, state)
    epoch = spec.get_current_epoch(state)
    seated = set(count_seats(spec, state, epoch))
    members = set()
    start_slot = spec.compute_start_slot_at_epoch(epoch)
    for slot in range(start_slot, start_slot + spec.SLOTS_PER_EPOCH):
        members |= {int(index) for index in spec.compute_ptc(state, spec.Slot(slot))}
    assert len(members - seated) > 0
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"SEAT_COUNT": 16})
def test_attester_slashing_records_at_least_one_seat(spec, state):
    """
    An attester slashing records at least one seat for an offender, even one
    whose seats have moved away since its offense. A seat here stands for four
    times a validator's effective balance.
    """
    next_epoch(spec, state)
    epoch = spec.get_current_epoch(state)
    counts = count_seats(spec, state, epoch)
    previous_counts = count_seats(spec, state, epoch - 1)
    unseated = next(
        i for i in range(len(state.validators)) if i not in counts and i not in previous_counts
    )
    total_increments = spec.get_total_active_balance(state) // spec.EFFECTIVE_BALANCE_INCREMENT
    seat_balance = total_increments // sum(counts.values()) * spec.EFFECTIVE_BALANCE_INCREMENT
    pre_slashings = sum(state.slashings)
    spec.slash_validator(state, unseated, min_seats=1)
    assert seat_balance > state.validators[unseated].effective_balance
    assert sum(state.slashings) - pre_slashings == seat_balance
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"SEAT_COUNT": 8})
def test_builder_payment_quorum_at_least_one_seat(spec, state):
    """
    With few seats the quorum would round down to zero, and pay builders whose
    blocks no seat attested to.
    """
    next_epoch(spec, state)
    next_epoch(spec, state)
    assert spec.get_builder_payment_quorum_threshold(state) == 1
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_seated_consolidation_does_not_block_queue(spec, state):
    """
    A seated source becomes withdrawable only once its seats are re-drawn.
    A later, unseated source that is ready is still consolidated, not left to
    the withdrawal sweep, and the seated one stays queued.
    """
    next_epoch(spec, state)
    epoch = spec.get_current_epoch(state)
    counts = count_seats(spec, state, epoch)
    holders = {int(seat.holder) for seat in state.seats} | set(counts)
    # The holder whose seats are re-drawn last
    seated = max(sorted(counts), key=lambda index: spec.get_seat_release_epoch(state, index))
    unseated = next(i for i in range(len(state.validators)) if i not in holders)
    target = next(i for i in range(len(state.validators)) if i not in (seated, unseated))
    spec.initiate_validator_consolidation(state, seated, target)
    spec.initiate_validator_consolidation(state, unseated, target)
    seated_ready = state.validators[seated].withdrawable_epoch
    unseated_ready = state.validators[unseated].withdrawable_epoch
    assert unseated_ready < seated_ready
    yield "pre", state
    # The end of the epoch before the unseated source becomes withdrawable
    state.slot = spec.compute_start_slot_at_epoch(unseated_ready - 1)
    unseated_balance = state.validators[unseated].effective_balance
    pre_target_balance = int(state.balances[target])
    spec.process_pending_consolidations(state)
    yield "post", state

    assert int(state.balances[target]) == pre_target_balance + unseated_balance
    assert [c.source_index for c in state.pending_consolidations] == [seated]
