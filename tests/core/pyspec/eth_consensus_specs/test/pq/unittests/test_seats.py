from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.block import build_empty_block
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_to
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store
from eth_consensus_specs.test.helpers.seats import (
    advance_past_dynasty_start,
    get_dynasty_seats,
    get_unseated_indices,
    has_seat_quorum,
    make_dynasty_ready,
    seat_leaver,
    seated_participants_for_share,
    set_participation,
)
from eth_consensus_specs.test.helpers.state import next_epoch, state_transition_and_sign_block

SLOW_MAINNET = "seat draws are slow with the mainnet seat count"


def independent_weights(spec, state, seats, epoch):
    """
    Seat weights written out from the rule: seats held, times
    ``(cap**2 - score**2) / cap`` with the score capped at ``cap``.
    """
    cap = int(spec.config.SEAT_INACTIVITY_SCORE_CAP)
    weights = [0] * len(state.validators)
    for holder in seats:
        if spec.is_active_validator(state.validators[holder], epoch):
            weights[holder] += 1
    if cap == 0:
        return weights
    for index, count in enumerate(weights):
        score = min(int(state.inactivity_scores[index]), cap)
        weights[index] = count * (cap * cap - score * score) // cap
    return weights


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_seat_weights_discounted_by_inactivity(spec, state):
    """
    A seat weighs ``SEAT_INACTIVITY_SCORE_CAP`` at score 0, three quarters of
    that at half the cap, and nothing at or above the cap. Holders that are not
    active at the epoch weigh nothing.
    """
    epoch = spec.get_current_epoch(state)
    seats = spec.get_seats(state, epoch)
    holders = spec.get_signer_indices(state, epoch)
    cap = spec.config.SEAT_INACTIVITY_SCORE_CAP
    full, half, capped, beyond, exited = holders[:5]
    state.inactivity_scores[half] = cap // 2
    state.inactivity_scores[capped] = cap
    state.inactivity_scores[beyond] = 3 * cap
    state.validators[exited].exit_epoch = epoch

    weights = spec.get_seat_weights(state, epoch)

    assert list(weights) == independent_weights(spec, state, seats, epoch)
    count = list(seats).count
    assert weights[full] == count(full) * cap
    assert weights[half] == count(half) * (cap * cap - (cap // 2) ** 2) // cap
    assert weights[capped] == 0
    assert weights[beyond] == 0
    assert weights[exited] == 0
    assert exited not in spec.get_signer_indices(state, epoch)


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_configured_state_test({"SEAT_INACTIVITY_SCORE_CAP": 0})
def test_seat_weights_without_discount(spec, state):
    """
    With ``SEAT_INACTIVITY_SCORE_CAP`` of 0 a seat weighs one whatever the
    score, so quorums are counted in undiscounted seats.
    """
    epoch = spec.get_current_epoch(state)
    seats = spec.get_seats(state, epoch)
    for index in range(len(state.validators)):
        state.inactivity_scores[index] = 10**6
    weights = spec.get_seat_weights(state, epoch)
    assert list(weights) == [list(seats).count(index) for index in range(len(state.validators))]
    assert spec.get_total_seat_weight(state, epoch) == len(seats)


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_quorum_restored_by_discount(spec, state):
    """
    With 60% of the seat weight voting there is no quorum. Once the absent
    holders' scores pass half the cap their seats weigh at most three quarters,
    and the same votes are a quorum. The result matches the rule computed
    independently at every score tried.
    """
    next_epoch(spec, state)
    epoch = spec.get_previous_epoch(state)
    participants = seated_participants_for_share(spec, state, epoch, 3, 5)
    set_participation(spec, state, epoch, participants)
    seats = spec.get_seats(state, epoch)
    absent = [index for index in spec.get_signer_indices(state, epoch) if index not in participants]
    cap = spec.config.SEAT_INACTIVITY_SCORE_CAP
    outcomes = []
    for score in (0, cap // 4, cap // 2 - 1, cap // 2 + 1, 3 * cap // 4, cap):
        for index in absent:
            state.inactivity_scores[index] = score
        weights = independent_weights(spec, state, seats, epoch)
        voted = sum(weights[index] for index in participants)
        expected = voted > 0 and 3 * voted >= 2 * sum(weights)
        assert has_seat_quorum(spec, state, epoch) == expected
        outcomes.append(expected)
    assert outcomes[0] is False
    assert outcomes[-1] is True


def vote_with_new_seats(spec, state):
    """
    Enter a dynasty, let it take effect, and give votes in its first full epoch
    to holders of its seats, those that gained seats first, until they hold
    just two thirds of the new seats but less than two thirds of the old ones.
    """
    next_epoch(spec, state)
    advance_past_dynasty_start(spec, state)
    epoch = spec.get_previous_epoch(state)
    assert epoch >= state.dynasty_start_epoch
    old_seats = get_dynasty_seats(spec, state, state.dynasty - 1)
    new_seats = get_dynasty_seats(spec, state, state.dynasty)
    # Prefer validators that gained seats, then those that kept them
    ordered = sorted(
        set(new_seats), key=lambda index: (old_seats.count(index) - new_seats.count(index), index)
    )
    participants = set()
    for index in ordered:
        if 3 * sum(1 for holder in new_seats if holder in participants) >= 2 * len(new_seats):
            break
        participants.add(index)
    assert 3 * sum(1 for holder in old_seats if holder in participants) < 2 * len(old_seats)
    set_participation(spec, state, epoch, participants)
    return epoch, old_seats, new_seats


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_configured_state_test({"SEAT_INACTIVITY_SCORE_CAP": 0})
def test_single_quorum_counts_dynasty_in_effect(spec, state):
    """
    Votes that hold two thirds of the new seats but not of the old ones are a
    quorum in the first epoch of the new dynasty, which alone counts.
    """
    epoch, _, new_seats = vote_with_new_seats(spec, state)
    assert list(spec.get_seats(state, epoch)) == new_seats
    assert has_seat_quorum(spec, state, epoch)


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_configured_state_test({"SEAT_INACTIVITY_SCORE_CAP": 0})
def test_quorum_before_dynasty_start_counts_dynasty_before(spec, state):
    """
    In the epoch before a new dynasty starts, votes that hold two thirds of its
    seats but not of the dynasty in effect are no quorum, also when that epoch
    is measured from the dynasty's start epoch.
    """
    next_epoch(spec, state)
    assert state.dynasty == 1
    while spec.get_current_epoch(state) < state.dynasty_start_epoch:
        next_epoch(spec, state)
    epoch = spec.get_previous_epoch(state)
    assert epoch + 1 == state.dynasty_start_epoch
    old_seats = get_dynasty_seats(spec, state, 0)
    new_seats = get_dynasty_seats(spec, state, 1)
    ordered = sorted(
        set(new_seats), key=lambda index: (old_seats.count(index) - new_seats.count(index), index)
    )
    participants = set()
    for index in ordered:
        if 3 * sum(1 for holder in new_seats if holder in participants) >= 2 * len(new_seats):
            break
        participants.add(index)
    assert 3 * sum(1 for holder in old_seats if holder in participants) < 2 * len(old_seats)
    set_participation(spec, state, epoch, participants)
    assert list(spec.get_seats(state, epoch)) == old_seats
    assert not has_seat_quorum(spec, state, epoch)


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_configured_state_test({"SEAT_INACTIVITY_SCORE_CAP": 0})
def test_quorum_at_exactly_two_thirds(spec, state):
    """
    Votes holding exactly two thirds of the seat weight are a quorum, and one
    seat fewer is not.
    """
    epoch = spec.get_current_epoch(state)
    seats = [spec.ValidatorIndex(index) for index in range(60)]
    for dynasty in range(spec.DYNASTY_SEATS_LENGTH):
        state.dynasty_seats[dynasty] = spec.Seats(data=seats)
    set_participation(spec, state, epoch, set(range(40)))
    assert has_seat_quorum(spec, state, epoch)
    set_participation(spec, state, epoch, set(range(39)))
    assert not has_seat_quorum(spec, state, epoch)


def holders_for_weight(spec, state, epoch, holders, minimum):
    """
    Return the shortest prefix of ``holders`` whose seat weight at ``epoch`` is
    at least ``minimum``, and that weight.
    """
    weights = spec.get_seat_weights(state, epoch)
    chosen = set()
    held = 0
    for index in holders:
        if held >= minimum:
            break
        chosen.add(index)
        held += weights[index]
    return chosen, held


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_justification_weighs_each_epoch_in_its_dynasty(spec, state):
    """
    In the first epoch of a dynasty, the previous epoch is weighed in the old
    seats and the current one in the new. The old seats' leaver weighs nothing,
    so the old total is smaller. Votes holding two thirds of the old total but
    not of the new justify the previous epoch and not the current one.
    """
    leaver = seat_leaver(spec, state)
    state.inactivity_scores[leaver] = spec.config.SEAT_INACTIVITY_SCORE_CAP
    start_epoch, _ = advance_to_first_dynasty(spec, state)
    run_epoch_processing_to(spec, state, "process_justification_and_finalization")
    previous_epoch = spec.get_previous_epoch(state)
    assert previous_epoch + 1 == start_epoch == spec.get_current_epoch(state)
    previous_total = spec.get_total_seat_weight(state, previous_epoch)
    current_total = spec.get_total_seat_weight(state, start_epoch)
    assert previous_total < current_total

    holders = [index for index in spec.get_signer_indices(state, start_epoch) if index != leaver]
    minimum = (2 * previous_total + 2) // 3
    previous_voters, previous_weight = holders_for_weight(
        spec, state, previous_epoch, holders, minimum
    )
    current_voters, current_weight = holders_for_weight(spec, state, start_epoch, holders, minimum)
    assert 3 * previous_weight >= 2 * previous_total
    assert 3 * previous_weight < 2 * current_total
    assert 3 * current_weight >= 2 * previous_total
    assert 3 * current_weight < 2 * current_total
    set_participation(spec, state, previous_epoch, previous_voters)
    set_participation(spec, state, start_epoch, current_voters)

    yield "pre", state
    spec.process_justification_and_finalization(state)
    yield "post", state

    assert state.justification_bits[1]
    assert not state.justification_bits[0]
    assert state.current_justified_checkpoint.epoch == previous_epoch


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_no_quorum_without_seat_weight(spec, state):
    """
    When every seat weighs nothing and no one votes, there is no quorum,
    although zero votes are two thirds of a zero total.
    """
    epoch = spec.get_current_epoch(state)
    for index in spec.get_signer_indices(state, epoch):
        state.inactivity_scores[index] = spec.config.SEAT_INACTIVITY_SCORE_CAP
    set_participation(spec, state, epoch, set())
    assert sum(spec.get_seat_weights(state, epoch)) == 0
    assert not has_seat_quorum(spec, state, epoch)


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_fork_choice_weights_in_seats(spec, state):
    """
    A latest message weighs its validator's seat weight in the justified
    state, so a validator without a seat adds nothing, and proposer boost is a
    fraction of the total seat weight.
    """
    store = get_genesis_forkchoice_store(spec, state)
    justified_state = store.checkpoint_states[store.justified_checkpoint]
    epoch = spec.get_current_epoch(justified_state)
    weights = spec.get_seat_weights(justified_state, epoch)
    seated = spec.get_signer_indices(justified_state, epoch)[:3]
    unseated = get_unseated_indices(spec, justified_state, epoch)[:3]
    root = store.justified_checkpoint.root
    for index in seated + unseated:
        store.latest_messages[index] = spec.LatestMessage(slot=0, root=root, payload_present=False)
    node = spec.ForkChoiceNode(root=root, payload_status=spec.PAYLOAD_STATUS_PENDING)

    score = spec.get_attestation_score(store, node, justified_state)

    total = sum(int(weight) for weight in weights)
    per_slot = total // int(spec.SLOTS_PER_EPOCH)
    assert int(score) == sum(int(weights[index]) for index in seated)
    assert int(spec.calculate_committee_fraction(justified_state, 100)) == per_slot
    assert int(spec.compute_proposer_score(justified_state)) == (
        per_slot * int(spec.config.PROPOSER_SCORE_BOOST) // 100
    )


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_ptc_drawn_from_all_active(spec, state):
    """
    The payload timeliness committee is drawn from all active validators, so
    validators without a seat serve on it.
    """
    epoch = spec.get_current_epoch(state)
    unseated = set(get_unseated_indices(spec, state, epoch))
    members = set()
    for slot in range(spec.compute_start_slot_at_epoch(epoch + 1)):
        members |= set(spec.compute_ptc(state, spec.Slot(slot)))
    assert members & unseated


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_proposers_include_unseated(spec, state):
    """
    Proposers are still drawn from all active validators.
    """
    epoch = spec.get_current_epoch(state)
    unseated = set(get_unseated_indices(spec, state, epoch))
    proposers = set()
    for _ in range(4):
        proposers |= set(state.proposer_lookahead)
        next_epoch(spec, state)
    assert proposers & unseated


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_slashing_penalty_measured_against_seat_holders(spec, state):
    """
    The correlation penalty is measured against the effective balance of the
    seat holders. Slashing a third of their balance burns the whole balance of a
    slashed validator, where measured against all active validators it would
    burn less.
    """
    epoch = spec.get_current_epoch(state)
    holders = spec.get_signer_indices(state, epoch)
    holder_balance = sum(int(state.validators[index].effective_balance) for index in holders)
    active_balance = int(spec.get_total_active_balance(state))
    assert holder_balance < active_balance
    slashed_index = holders[0]
    validator = state.validators[slashed_index]
    validator.slashed = True
    validator.withdrawable_epoch = epoch + spec.EPOCHS_PER_SLASHINGS_VECTOR // 2
    state.slashings[0] = holder_balance // spec.PROPORTIONAL_SLASHING_MULTIPLIER_BELLATRIX
    pre_balance = int(state.balances[slashed_index])

    yield "pre", state
    spec.process_slashings(state)
    yield "post", state

    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    adjusted = min(
        int(state.slashings[0]) * spec.PROPORTIONAL_SLASHING_MULTIPLIER_BELLATRIX, holder_balance
    )
    expected = (
        adjusted // (holder_balance // increment) * (int(validator.effective_balance) // increment)
    )
    assert pre_balance - int(state.balances[slashed_index]) == expected
    assert expected >= int(validator.effective_balance) - increment


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_two_seat_lists_cover_two_epochs_back(spec, state):
    """
    From the epoch a dynasty is entered until it starts and after, a state
    answers ``get_seats`` exactly for every epoch from two before its own, the
    furthest back fast confirmation asks, to the end of the lookahead.
    """
    next_epoch(spec, state)
    assert state.dynasty == 1
    advance_past_dynasty_start(spec, state)
    first_start = state.dynasty_start_epoch
    make_dynasty_ready(spec, state)
    next_epoch(spec, state)
    assert state.dynasty == 2
    second_start = state.dynasty_start_epoch
    assert second_start - spec.get_current_epoch(state) == spec.MAX_SEED_LOOKAHEAD
    assert second_start - first_start == 2 + spec.MAX_SEED_LOOKAHEAD
    first_seats = get_dynasty_seats(spec, state, 1)
    second_seats = get_dynasty_seats(spec, state, 2)
    assert first_seats != second_seats

    while spec.get_current_epoch(state) <= second_start + 2:
        own_epoch = spec.get_current_epoch(state)
        for epoch in range(own_epoch - 2, own_epoch + spec.MAX_SEED_LOOKAHEAD + 1):
            assert epoch >= first_start
            expected = second_seats if epoch >= second_start else first_seats
            assert list(spec.get_seats(state, spec.Epoch(epoch))) == expected
        next_epoch(spec, state)


def advance_to_first_dynasty(spec, state):
    """
    Advance to the start of the first epoch of dynasty 1, recording a copy of
    the state at the start of the epoch before. Return the start epoch and that
    copy.
    """
    next_epoch(spec, state)
    start_epoch = state.dynasty_start_epoch
    previous_state = None
    while spec.get_current_epoch(state) < start_epoch:
        if spec.get_current_epoch(state) == start_epoch - 1:
            previous_state = state.copy()
        next_epoch(spec, state)
    assert previous_state is not None
    return start_epoch, previous_state


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_builder_payment_quorum_in_previous_epoch_seats(spec, state):
    """
    In the first epoch of a dynasty, the builder payment quorum, which the
    epoch transition applies to the epoch before, is measured in that epoch's
    seat weight, not in the new dynasty's: here the validator that left has
    seats discounted by its inactivity score.
    """
    leaver = seat_leaver(spec, state)
    start_epoch, _ = advance_to_first_dynasty(spec, state)
    state.inactivity_scores[leaver] = spec.config.SEAT_INACTIVITY_SCORE_CAP // 2

    def quorum(epoch):
        weights = independent_weights(spec, state, spec.get_seats(state, epoch), epoch)
        per_slot = max(1, sum(weights)) // int(spec.SLOTS_PER_EPOCH)
        threshold = per_slot * int(spec.BUILDER_PAYMENT_THRESHOLD_NUMERATOR)
        return max(1, threshold // int(spec.BUILDER_PAYMENT_THRESHOLD_DENOMINATOR))

    assert quorum(start_epoch - 1) != quorum(start_epoch)
    assert spec.get_builder_payment_quorum_threshold(state) == quorum(start_epoch - 1)


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_fast_confirmation_span_weight_across_switch(spec, state):
    """
    The committee weight of the whole first epoch of a dynasty, measured in a
    balance source from the epoch before, is the old seat weight of the new
    dynasty's holders. The validator that left weighs nothing there, so the
    span weighs less than the balance source's total, though it covers a whole
    epoch.
    """
    leaver = seat_leaver(spec, state)
    store = get_genesis_forkchoice_store(spec, state)
    start_epoch, balance_source = advance_to_first_dynasty(spec, state)
    old_epoch = start_epoch - 1
    assert spec.get_current_epoch(balance_source) == old_epoch

    # A block in the new dynasty's first epoch makes the head state hold its
    # committees
    start_slot = spec.compute_start_slot_at_epoch(start_epoch)
    block = build_empty_block(spec, state, slot=start_slot + 1)
    signed_block = state_transition_and_sign_block(spec, state, block)
    spec.on_tick(store, spec.compute_time_at_slot_ms(store.genesis_time_ms, start_slot + 1))
    spec.on_block(store, signed_block)

    members = set()
    for slot in range(start_slot, start_slot + spec.SLOTS_PER_EPOCH):
        for index in range(spec.get_committee_count_per_slot(state, start_epoch)):
            members |= set(spec.get_beacon_committee(state, slot, spec.CommitteeIndex(index)))
    assert leaver not in members
    weights = independent_weights(
        spec, balance_source, spec.get_seats(balance_source, old_epoch), old_epoch
    )
    assert weights[leaver] > 0

    weight = spec.compute_committee_weight_between_slots(
        store, balance_source, start_slot, spec.Slot(start_slot + spec.SLOTS_PER_EPOCH - 1)
    )

    assert int(weight) == sum(weights[index] for index in members)
    assert int(weight) < sum(weights)
