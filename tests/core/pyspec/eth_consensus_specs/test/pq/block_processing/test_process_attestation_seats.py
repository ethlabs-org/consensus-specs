from eth_consensus_specs.test.context import spec_state_test, with_phases, with_presets
from eth_consensus_specs.test.helpers.attestations import (
    get_valid_attestation,
    run_attestation_processing,
    sign_attestation,
)
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.seats import get_dynasty_seats, seat_leaver
from eth_consensus_specs.test.helpers.state import (
    next_epoch,
    transition_to,
    transition_to_slot_via_block,
)

SLOW_MAINNET = "seat draws are slow with the mainnet seat count"


def enter_first_dynasty(spec, state):
    """
    Enter dynasty 1 at the genesis epoch transition and return the epoch at
    which it takes effect.
    """
    next_epoch(spec, state)
    assert state.dynasty == 1
    return state.dynasty_start_epoch


def get_epoch_members(spec, state, epoch):
    members = set()
    for slot in range(
        spec.compute_start_slot_at_epoch(epoch), spec.compute_start_slot_at_epoch(epoch + 1)
    ):
        for index in range(spec.get_committee_count_per_slot(state, epoch)):
            members |= set(spec.get_beacon_committee(state, slot, spec.CommitteeIndex(index)))
    return members


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_attestations_across_switch(spec, state):
    """
    In the first epoch of a dynasty, an attestation for the epoch before is
    checked against the seats of the dynasty before, and one for the current
    epoch against the new seats. A validator that entered a seat is in a
    committee only from the start epoch, and one that left only before it.
    """
    leaver = seat_leaver(spec, state)
    start_epoch = enter_first_dynasty(spec, state)
    old_seats = set(get_dynasty_seats(spec, state, 0))
    new_seats = set(get_dynasty_seats(spec, state, 1))
    entrants = new_seats - old_seats
    leavers = old_seats - new_seats
    assert leaver in leavers

    transition_to(
        spec,
        state,
        spec.compute_start_slot_at_epoch(start_epoch) + spec.MIN_ATTESTATION_INCLUSION_DELAY,
    )
    old_members = get_epoch_members(spec, state, start_epoch - 1)
    new_members = get_epoch_members(spec, state, start_epoch)
    assert old_members == old_seats
    assert new_members == new_seats
    assert not (entrants & old_members)
    assert not (leavers & new_members)

    previous = get_valid_attestation(
        spec, state, slot=spec.compute_start_slot_at_epoch(start_epoch) - 1, signed=True
    )
    current = get_valid_attestation(
        spec, state, slot=spec.compute_start_slot_at_epoch(start_epoch), signed=True
    )
    assert spec.get_attesting_indices(state, previous) <= old_seats
    assert spec.get_attesting_indices(state, current) <= new_seats

    yield from run_attestation_processing(spec, state, previous)
    for index in spec.get_attesting_indices(state, previous):
        assert spec.has_flag(
            state.previous_epoch_participation[index], spec.TIMELY_TARGET_FLAG_INDEX
        )
    spec.process_attestation(state, current, state.latest_block_header.slot)
    for index in spec.get_attesting_indices(state, current):
        assert spec.has_flag(
            state.current_epoch_participation[index], spec.TIMELY_TARGET_FLAG_INDEX
        )


def get_expected_proposer_reward_and_payment_weight(spec, state, attestation, seats):
    """
    The proposer reward and builder payment weight of including ``attestation``
    for the first time, written out from the rule with the seats ``seats``:
    each attester adds the total base reward times its share of the seats per
    flag it earns, and its seat weight to the payment of a same-slot vote.
    """
    epoch = attestation.data.target.epoch
    cap = int(spec.config.SEAT_INACTIVITY_SCORE_CAP)
    counts = [0] * len(state.validators)
    for holder in seats:
        if spec.is_active_validator(state.validators[holder], epoch):
            counts[holder] += 1
    total_seats = max(1, sum(counts))
    increments = int(spec.get_total_active_balance(state)) // int(spec.EFFECTIVE_BALANCE_INCREMENT)
    total_base_reward = int(spec.get_base_reward_per_increment(state)) * increments
    flags = spec.get_attestation_participation_flag_indices(
        state, attestation.data, state.slot - attestation.data.slot, state.latest_block_header.slot
    )
    numerator = 0
    payment_weight = 0
    for index in spec.get_attesting_indices(state, attestation):
        for flag_index in flags:
            numerator += (
                total_base_reward
                * counts[index]
                // total_seats
                * int(spec.PARTICIPATION_FLAG_WEIGHTS[flag_index])
            )
        score = min(int(state.inactivity_scores[index]), cap)
        payment_weight += counts[index] * (cap * cap - score * score) // cap
    weight_denominator = int(spec.WEIGHT_DENOMINATOR)
    proposer_weight = int(spec.PROPOSER_WEIGHT)
    denominator = (weight_denominator - proposer_weight) * weight_denominator // proposer_weight
    return numerator // denominator, payment_weight


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_inclusion_after_switch_pays_in_old_seats(spec, state):
    """
    A same-slot vote from the last epoch of a dynasty, included in the first
    epoch of the next, pays the proposer and adds to the builder's payment in
    the seats of the dynasty it was cast in, where a validator that has since
    left still holds seats.
    """
    leaver = seat_leaver(spec, state)
    start_epoch = enter_first_dynasty(spec, state)
    old_epoch = start_epoch - 1
    transition_to(spec, state, max(state.slot, spec.compute_start_slot_at_epoch(old_epoch) - 1))
    _, committee_index, slot = spec.get_committee_assignment(state, old_epoch, leaver)
    assert slot > state.slot
    transition_to(spec, state, slot - 1)
    transition_to_slot_via_block(spec, state, slot)
    attestation = get_valid_attestation(spec, state, slot=slot, index=committee_index, signed=True)
    assert leaver in spec.get_attesting_indices(state, attestation)

    # Include it in the first slot of the new dynasty, with a builder payment due
    transition_to(spec, state, spec.compute_start_slot_at_epoch(start_epoch))
    assert spec.is_attestation_same_slot(state, attestation.data)
    payment_index = slot % spec.SLOTS_PER_EPOCH
    payment = state.builder_pending_payments[payment_index].copy()
    payment.withdrawal.amount = spec.Gwei(1)
    state.builder_pending_payments[payment_index] = payment
    old_seats = spec.get_seats(state, old_epoch)
    new_seats = spec.get_seats(state, start_epoch)
    assert leaver in old_seats
    assert leaver not in new_seats
    expected = get_expected_proposer_reward_and_payment_weight(spec, state, attestation, old_seats)
    assert expected != get_expected_proposer_reward_and_payment_weight(
        spec, state, attestation, new_seats
    )
    proposer_index = spec.get_beacon_proposer_index(state)
    proposer_balance = state.balances[proposer_index]

    spec.process_attestation(state, attestation, state.latest_block_header.slot)

    assert state.balances[proposer_index] - proposer_balance == expected[0]
    assert state.builder_pending_payments[payment_index].weight == expected[1]


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_late_inclusion_across_switch_justifies_with_old_seats(spec, state):
    """
    Attestations for the last epoch of a dynasty, all included at the last slot
    of the next epoch, still count, against the dynasty they were made in. The
    epoch transition then justifies that epoch, though no holder of a new seat
    voted for it.
    """
    start_epoch = enter_first_dynasty(spec, state)
    transition_to(spec, state, spec.compute_start_slot_at_epoch(start_epoch - 1))
    target_epoch = spec.get_current_epoch(state)
    # Move to the last slot of the start epoch, the last at which an attestation
    # for the epoch before can be included
    transition_to(spec, state, spec.compute_start_slot_at_epoch(start_epoch + 1) - 1)
    assert spec.get_previous_epoch(state) == target_epoch

    attesters = set()
    for slot in range(
        spec.compute_start_slot_at_epoch(target_epoch),
        spec.compute_start_slot_at_epoch(target_epoch + 1),
    ):
        for index in range(spec.get_committee_count_per_slot(state, target_epoch)):
            attestation = get_valid_attestation(spec, state, slot=slot, index=index, signed=True)
            attesters |= spec.get_attesting_indices(state, attestation)
            spec.process_attestation(state, attestation, state.latest_block_header.slot)

    old_seats = set(get_dynasty_seats(spec, state, 0))
    assert attesters == old_seats
    assert spec.has_seat_quorum(state, target_epoch)

    yield "pre", state
    spec.process_slots(state, state.slot + 1)
    yield "post", state

    assert state.current_justified_checkpoint.epoch == target_epoch


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_proposer_reward_per_seat(spec, state):
    """
    The proposer is rewarded for each attester in proportion to its seats, as a
    share of the base rewards of all active validators.
    """
    transition_to_slot_via_block(spec, state, spec.MIN_ATTESTATION_INCLUSION_DELAY + 1)
    attestation = get_valid_attestation(spec, state, slot=1, signed=True)
    epoch = spec.get_current_epoch(state)
    seats = list(spec.get_seats(state, epoch))
    total_base_reward = int(spec.get_base_reward_per_increment(state)) * int(
        spec.get_total_active_balance(state) // spec.EFFECTIVE_BALANCE_INCREMENT
    )
    pre_participation = [int(flags) for flags in state.current_epoch_participation]
    proposer_index = spec.get_beacon_proposer_index(state)
    pre_balance = int(state.balances[proposer_index])

    yield from run_attestation_processing(spec, state, attestation)

    numerator = 0
    for index in spec.get_attesting_indices(state, attestation):
        seat_reward = total_base_reward * seats.count(index) // len(seats)
        new_flags = int(state.current_epoch_participation[index]) & ~pre_participation[index]
        for flag_index, weight in enumerate(spec.PARTICIPATION_FLAG_WEIGHTS):
            if new_flags >> flag_index & 1:
                numerator += seat_reward * weight
    denominator = (
        (spec.WEIGHT_DENOMINATOR - spec.PROPOSER_WEIGHT)
        * spec.WEIGHT_DENOMINATOR
        // spec.PROPOSER_WEIGHT
    )
    assert numerator > 0
    assert int(state.balances[proposer_index]) - pre_balance == numerator // denominator


def set_pending_payment(spec, state, slot):
    payment_index = spec.SLOTS_PER_EPOCH + slot % spec.SLOTS_PER_EPOCH
    state.builder_pending_payments[payment_index] = spec.BuilderPendingPayment(
        weight=spec.Gwei(0),
        withdrawal=spec.BuilderPendingWithdrawal(
            fee_recipient=spec.ExecutionAddress(),
            amount=spec.Gwei(10**9),
            builder_index=0,
        ),
    )
    return payment_index


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_builder_payment_weight_in_seats(spec, state):
    """
    A same-slot attester adds its seat weight to the builder's payment, and a
    whole slot's committees reach the payment quorum, which is measured in seat
    weight.
    """
    transition_to_slot_via_block(spec, state, spec.MIN_ATTESTATION_INCLUSION_DELAY)
    attestation = get_valid_attestation(spec, state, slot=0, index=0, signed=True)
    attestation.data.index = 0
    sign_attestation(spec, state, attestation)
    assert spec.is_attestation_same_slot(state, attestation.data)
    payment_index = set_pending_payment(spec, state, 0)
    epoch = spec.get_current_epoch(state)
    seat_weights = spec.get_seat_weights(state, spec.get_seats(state, epoch), epoch)
    attesters = spec.get_attesting_indices(state, attestation)

    yield from run_attestation_processing(spec, state, attestation)

    weight = state.builder_pending_payments[payment_index].weight
    assert weight == sum(seat_weights[index] for index in attesters)
    assert weight != sum(state.validators[index].effective_balance for index in attesters)
    # The quorum is 60% of one slot's share of the seat weight, measured at the
    # epoch transition for the epoch the payment belongs to
    total = sum(int(weight) for weight in seat_weights)
    per_slot = total // int(spec.SLOTS_PER_EPOCH)
    quorum = per_slot * int(spec.BUILDER_PAYMENT_THRESHOLD_NUMERATOR)
    quorum //= int(spec.BUILDER_PAYMENT_THRESHOLD_DENOMINATOR)
    next_epoch(spec, state)
    assert int(spec.get_builder_payment_quorum_threshold(state)) == quorum
    assert quorum < per_slot


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_builder_payment_quorum_never_zero(spec, state):
    """
    When every seat holder's score reaches the cap, the seat weight is all but
    gone, yet a builder payment still needs at least one unit of weight, so an
    unattested bid is not paid.
    """
    next_epoch(spec, state)
    for index in range(len(state.validators)):
        state.inactivity_scores[index] = spec.config.SEAT_INACTIVITY_SCORE_CAP
    assert spec.get_total_seat_weight(state, spec.get_previous_epoch(state)) == 1
    assert spec.get_builder_payment_quorum_threshold(state) == 1
    set_pending_payment(
        spec, state, spec.compute_start_slot_at_epoch(spec.get_previous_epoch(state))
    )
    state.builder_pending_payments[0] = state.builder_pending_payments[spec.SLOTS_PER_EPOCH]
    pending_withdrawals = len(state.builder_pending_withdrawals)

    yield "pre", state
    spec.process_builder_pending_payments(state)
    yield "post", state

    assert len(state.builder_pending_withdrawals) == pending_withdrawals
