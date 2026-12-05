from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.attestations import (
    get_valid_attestation,
    run_attestation_processing,
)
from eth_consensus_specs.test.helpers.block import apply_empty_block
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.pq.seats import (
    count_seats,
    find_holders_with_seats,
    find_unseated,
    hand_over_seats,
)
from eth_consensus_specs.test.helpers.state import next_epoch, next_slots, transition_to


def epoch_committees(spec, state, epoch):
    """
    Every (slot, committee index, committee) of ``epoch``.
    """
    start_slot = spec.compute_start_slot_at_epoch(epoch)
    return [
        (
            spec.Slot(slot),
            spec.CommitteeIndex(index),
            list(spec.get_beacon_committee(state, slot, index)),
        )
        for slot in range(start_slot, start_slot + spec.SLOTS_PER_EPOCH)
        for index in range(spec.get_committee_count_per_slot(state, epoch))
    ]


def find_duty(spec, state, epoch, validator_index):
    """
    The slot and committee index of ``validator_index`` in ``epoch``.
    """
    for slot, index, committee in epoch_committees(spec, state, epoch):
        if validator_index in committee:
            return slot, index
    raise AssertionError(f"validator {validator_index} has no duty in epoch {epoch}")


def has_later_duty(spec, state, epoch, validator_index):
    return find_duty(spec, state, epoch, validator_index)[0] > state.slot


def attest_at(spec, state, slot, index, attester):
    """
    Apply an empty block at ``slot`` and return an attestation to it by
    ``attester`` alone.
    """
    transition_to(spec, state, slot - 1)
    apply_empty_block(spec, state, slot)
    return get_valid_attestation(
        spec, state, slot=slot, index=index, filter_participant_set=lambda _: {attester}
    )


def set_up_handover(spec, state):
    """
    In the current epoch ``e``, move every seat of a validator ``old`` that
    holds one seat to an unseated validator ``new`` from epoch ``e + 1`` on.
    """
    current_epoch = spec.get_current_epoch(state)
    old = next(
        index
        for index in find_holders_with_seats(spec, state, current_epoch, 1)
        if has_later_duty(spec, state, current_epoch, index)
    )
    new = find_unseated(spec, state, [current_epoch, current_epoch + 1])
    hand_over_seats(spec, state, old, new, current_epoch + 1)
    return old, new


@with_phases([PQ])
@spec_state_test
def test_committees_list_each_seat_holder_once(spec, state):
    next_epoch(spec, state)
    epoch = spec.get_current_epoch(state)
    members = [m for _, _, committee in epoch_committees(spec, state, epoch) for m in committee]
    seated = count_seats(spec, state, epoch)
    assert sorted(members) == sorted(seated)
    # Some validators hold several seats, and some hold none
    assert any(count > 1 for count in seated.values())
    assert len(seated) < len(spec.get_active_validator_indices(state, epoch))
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_committees_follow_handover(spec, state):
    next_epoch(spec, state)
    epoch = spec.get_current_epoch(state)
    old, new = set_up_handover(spec, state)

    current = [m for _, _, c in epoch_committees(spec, state, epoch) for m in c]
    following = [m for _, _, c in epoch_committees(spec, state, epoch + 1) for m in c]
    assert old in current
    assert new not in current
    assert new in following
    assert old not in following
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_late_previous_epoch_attestation_across_handover(spec, state):
    """
    An attestation from the last holder of a seat, included in the last slot
    of the epoch in which its successor holds the seat, still counts for the
    last holder.
    """
    next_epoch(spec, state)
    epoch = spec.get_current_epoch(state)
    old, new = set_up_handover(spec, state)
    slot, index = find_duty(spec, state, epoch, old)
    attestation = attest_at(spec, state, slot, index, old)
    # Last slot of the next epoch, after the handover took effect
    transition_to(spec, state, spec.compute_start_slot_at_epoch(epoch + 2) - 1)
    assert spec.get_current_epoch(state) == epoch + 1
    assert old not in count_seats(spec, state, epoch + 1)

    yield from run_attestation_processing(spec, state, attestation)

    assert spec.get_attesting_indices(state, attestation) == {old}
    assert spec.has_flag(state.previous_epoch_participation[old], spec.TIMELY_TARGET_FLAG_INDEX)
    assert state.previous_epoch_participation[new] == 0


@with_phases([PQ])
@spec_state_test
def test_current_epoch_attestation_after_handover(spec, state):
    next_epoch(spec, state)
    epoch = spec.get_current_epoch(state)
    old, new = set_up_handover(spec, state)
    transition_to(spec, state, spec.compute_start_slot_at_epoch(epoch + 1) - 1)
    slot, index = find_duty(spec, state, epoch + 1, new)
    attestation = attest_at(spec, state, slot, index, new)
    next_slots(spec, state, spec.MIN_ATTESTATION_INCLUSION_DELAY_PQ)

    yield from run_attestation_processing(spec, state, attestation)

    assert spec.has_flag(state.current_epoch_participation[new], spec.TIMELY_TARGET_FLAG_INDEX)
    assert state.current_epoch_participation[old] == 0


@with_phases([PQ])
@spec_state_test
def test_proposer_reward_per_seat(spec, state):
    """
    Including a validator with several seats pays the proposer the base reward
    of a seat per seat and flag weight, whatever the validator's own balance.
    """
    next_epoch(spec, state)
    epoch = spec.get_current_epoch(state)
    seated = count_seats(spec, state, epoch)
    attester = next(
        index
        for index in sorted(seated)
        if seated[index] > 1 and has_later_duty(spec, state, epoch, index)
    )
    slot, index = find_duty(spec, state, epoch, attester)
    attestation = attest_at(spec, state, slot, index, attester)
    next_slots(spec, state, spec.MIN_ATTESTATION_INCLUSION_DELAY_PQ)
    flags = spec.get_attestation_participation_flag_indices(
        state, attestation.data, state.slot - slot, state.latest_block_header.slot
    )
    proposer = spec.get_beacon_proposer_index(state)
    pre_balance = state.balances[proposer]

    yield from run_attestation_processing(spec, state, attestation)

    total_increments = (
        sum(v.effective_balance for v in state.validators if spec.is_active_validator(v, epoch))
        // spec.EFFECTIVE_BALANCE_INCREMENT
    )
    seat_base_reward = (
        spec.get_base_reward_per_increment(state) * total_increments // sum(seated.values())
    )
    weights = sum(spec.PARTICIPATION_FLAG_WEIGHTS[flag] for flag in flags)
    denominator = (
        (spec.WEIGHT_DENOMINATOR - spec.PROPOSER_WEIGHT)
        * spec.WEIGHT_DENOMINATOR
        // spec.PROPOSER_WEIGHT
    )
    expected = seated[attester] * seat_base_reward * weights // denominator
    assert expected > 0
    assert state.balances[proposer] - pre_balance == expected


@with_phases([PQ])
@spec_state_test
def test_builder_payment_weight_counts_seats(spec, state):
    next_epoch(spec, state)
    epoch = spec.get_current_epoch(state)
    seated = count_seats(spec, state, epoch)
    attester = next(
        index
        for index in sorted(seated)
        if seated[index] > 1 and has_later_duty(spec, state, epoch, index)
    )
    slot, index = find_duty(spec, state, epoch, attester)
    attestation = attest_at(spec, state, slot, index, attester)
    attestation.data.index = 0
    next_slots(spec, state, spec.MIN_ATTESTATION_INCLUSION_DELAY_PQ)
    assert spec.is_attestation_same_slot(state, attestation.data)
    # Payments of the current epoch's slots sit in the second half
    payment_index = slot % spec.SLOTS_PER_EPOCH
    if spec.get_current_epoch(state) == epoch:
        payment_index += spec.SLOTS_PER_EPOCH
    state.builder_pending_payments[payment_index] = spec.BuilderPendingPayment(
        weight=spec.Gwei(0),
        withdrawal=spec.BuilderPendingWithdrawal(
            fee_recipient=spec.ExecutionAddress(), amount=spec.Gwei(10**9), builder_index=0
        ),
    )

    yield from run_attestation_processing(spec, state, attestation)

    assert state.builder_pending_payments[payment_index].weight == seated[attester]
