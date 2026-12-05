from eth_consensus_specs.test.context import (
    spec_state_test,
    with_config_overrides,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import (
    get_valid_attestation,
    run_attestation_processing,
    sign_attestation,
)
from eth_consensus_specs.test.helpers.block import apply_empty_block
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.state import (
    next_slot,
    next_slots,
    transition_to_slot_via_block,
)


def run_grandparent_attestation(spec, state, block_available, other_available):
    """
    Process an attestation with ``index = 1`` for skipped slot 2, whose block at
    slot 1 is the grandparent of the block at slot 3, setting the availability
    bit at slot 1 to ``block_available`` and the bits at slots 2 and 3 to
    ``other_available``. Return whether the attester received the timely head
    flag.
    """
    apply_empty_block(spec, state, 1)
    apply_empty_block(spec, state, 3)
    next_slot(spec, state)
    assert state.slot == 2 + spec.MIN_ATTESTATION_INCLUSION_DELAY_PQ
    state.execution_payload_availability[1] = block_available
    state.execution_payload_availability[2] = other_available
    state.execution_payload_availability[3] = other_available

    attestation = get_valid_attestation(
        spec, state, slot=2, beacon_block_root=spec.get_block_root_at_slot(state, 1)
    )
    attestation.data.index = 1
    sign_attestation(spec, state, attestation)
    assert not spec.is_attestation_same_slot(state, attestation.data)
    validator_index = next(iter(spec.get_attesting_indices(state, attestation)))

    yield from run_attestation_processing(spec, state, attestation)

    participation = state.current_epoch_participation[validator_index]
    return spec.has_flag(participation, spec.TIMELY_HEAD_FLAG_INDEX)


@with_phases([PQ])
@spec_state_test
def test_grandparent_matching_payload_gets_head_flag(spec, state):
    """
    Test that an attestation for the grandparent gets the head flag when
    ``data.index`` matches the availability bit at the grandparent's slot.
    """
    has_head_flag = yield from run_grandparent_attestation(spec, state, 1, 0)
    assert has_head_flag


@with_phases([PQ])
@spec_state_test
def test_grandparent_mismatched_payload_no_head_flag(spec, state):
    """
    Test that an attestation for the grandparent does not get the head flag when
    ``data.index`` does not match the availability bit at the grandparent's
    slot, even if the bits at ``data.slot`` and the parent's slot match.
    """
    has_head_flag = yield from run_grandparent_attestation(spec, state, 0, 1)
    assert not has_head_flag


@with_phases([PQ])
@with_presets([MINIMAL], reason="too slow")
@spec_state_test
def test_attested_block_older_than_block_roots(spec, state):
    """
    Test that an attestation is valid when the block it votes for is older than
    the block roots kept in the state and is not the parent block.
    """
    attestation_slot = spec.Slot(spec.SLOTS_PER_HISTORICAL_ROOT)
    apply_empty_block(spec, state, attestation_slot + 1)
    next_slots(spec, state, 1)
    assert state.slot == attestation_slot + spec.MIN_ATTESTATION_INCLUSION_DELAY_PQ

    # The parent block comes after the attestation slot, so the attestation
    # votes for the genesis block, whose slot is outside the block roots kept
    assert state.latest_block_header.slot == attestation_slot + 1
    attestation = get_valid_attestation(spec, state, slot=attestation_slot, signed=True)
    assert attestation.data.beacon_block_root == state.latest_block_header.parent_root

    yield from run_attestation_processing(spec, state, attestation)


def set_seats(spec, state, holders):
    """
    Make ``holders`` the only seat holders of every dynasty in the window.
    """
    seats = spec.DynastySeats(
        data=[holders[i % len(holders)] for i in range(spec.config.DYNASTY_SEAT_COUNT)]
    )
    for i in range(spec.DYNASTY_SEATS_WINDOW_LENGTH):
        state.dynasty_seats[i] = seats


def get_flags(spec, state, index):
    participation = state.current_epoch_participation[index]
    return {
        flag_index
        for flag_index in range(len(spec.PARTICIPATION_FLAG_WEIGHTS))
        if spec.has_flag(participation, flag_index)
    }


def committee_with_outsider(spec, state):
    """
    Return the committee at the current slot and index 0 with a validator
    outside it.
    """
    committee = spec.get_beacon_committee(state, state.slot, 0)
    assert len(committee) > spec.config.HEAD_VOTE_SUBSET_DIVISOR or len(committee) > 1
    outsider = next(i for i in range(len(state.validators)) if i not in committee)
    return committee, spec.ValidatorIndex(outsider)


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"HEAD_VOTE_SUBSET_DIVISOR": 4})
def test_invalid_bit_outside_voting_committee(spec, state):
    committee, outsider = committee_with_outsider(spec, state)
    set_seats(spec, state, [outsider])
    attestation = get_valid_attestation(spec, state, signed=True)
    # Position 1 is neither a head vote position nor held by a finality voter
    assert not spec.is_head_vote_position(1)
    assert committee[1] not in spec.get_voting_committee(state, state.slot, 0)
    attestation.aggregation_bits[1] = True
    next_slots(spec, state, spec.MIN_ATTESTATION_INCLUSION_DELAY_PQ)

    yield from run_attestation_processing(spec, state, attestation, valid=False)


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"HEAD_VOTE_SUBSET_DIVISOR": 4})
def test_flags_follow_duties(spec, state):
    """
    A finality voter at a position other than a head vote position gets the
    source and target flags, and a head voter that holds no seat the head flag.
    """
    committee, _ = committee_with_outsider(spec, state)
    head_voter, finality_voter = committee[0], committee[1]
    set_seats(spec, state, [finality_voter])
    attestation = get_valid_attestation(spec, state, signed=True)
    assert spec.get_attesting_indices(state, attestation) == {head_voter, finality_voter}
    next_slots(spec, state, spec.MIN_ATTESTATION_INCLUSION_DELAY_PQ)

    yield from run_attestation_processing(spec, state, attestation)

    assert get_flags(spec, state, head_voter) == {spec.TIMELY_HEAD_FLAG_INDEX}
    assert get_flags(spec, state, finality_voter) == {
        spec.TIMELY_SOURCE_FLAG_INDEX,
        spec.TIMELY_TARGET_FLAG_INDEX,
    }


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"HEAD_VOTE_SUBSET_DIVISOR": 4})
def test_head_voter_holding_a_seat_gets_all_flags(spec, state):
    committee, _ = committee_with_outsider(spec, state)
    set_seats(spec, state, [committee[0]])
    attestation = get_valid_attestation(spec, state, signed=True)
    next_slots(spec, state, spec.MIN_ATTESTATION_INCLUSION_DELAY_PQ)

    yield from run_attestation_processing(spec, state, attestation)

    assert get_flags(spec, state, committee[0]) == {
        spec.TIMELY_SOURCE_FLAG_INDEX,
        spec.TIMELY_TARGET_FLAG_INDEX,
        spec.TIMELY_HEAD_FLAG_INDEX,
    }


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"HEAD_VOTE_SUBSET_DIVISOR": 4})
def test_proposer_reward_scaled_by_duty_share(spec, state):
    committee, outsider = committee_with_outsider(spec, state)
    head_voter, finality_voter = committee[0], committee[1]
    set_seats(spec, state, [finality_voter, outsider])
    attestation = get_valid_attestation(spec, state, signed=True)
    assert spec.get_attesting_indices(state, attestation) == {head_voter, finality_voter}
    next_slots(spec, state, spec.MIN_ATTESTATION_INCLUSION_DELAY_PQ)
    proposer_index = spec.get_beacon_proposer_index(state)
    pre_balance = state.balances[proposer_index]

    yield from run_attestation_processing(spec, state, attestation)

    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    active_increments = spec.get_total_active_balance(state) // increment
    finality_increments = (
        state.validators[finality_voter].effective_balance
        + state.validators[outsider].effective_balance
    ) // increment
    numerator = (
        spec.get_base_reward(state, head_voter)
        * spec.TIMELY_HEAD_WEIGHT
        * spec.config.HEAD_VOTE_SUBSET_DIVISOR
    )
    for weight in (spec.TIMELY_SOURCE_WEIGHT, spec.TIMELY_TARGET_WEIGHT):
        numerator += (
            spec.get_base_reward(state, finality_voter)
            * weight
            * active_increments
            // finality_increments
        )
    denominator = (
        (spec.WEIGHT_DENOMINATOR - spec.PROPOSER_WEIGHT)
        * spec.WEIGHT_DENOMINATOR
        // spec.PROPOSER_WEIGHT
    )
    assert state.balances[proposer_index] == pre_balance + numerator // denominator


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"HEAD_VOTE_SUBSET_DIVISOR": 4})
def test_builder_payment_weight_from_finality_voters_only(spec, state):
    """
    A same-slot vote adds the builder payment weight of its finality voters,
    but not that of head voters without a seat.
    """
    transition_to_slot_via_block(spec, state, 2)
    committee = spec.get_beacon_committee(state, 0, 0)
    head_voter, finality_voter = committee[0], committee[1]
    set_seats(spec, state, [finality_voter])
    attestation = get_valid_attestation(spec, state, slot=0, index=0, payload_index=0, signed=True)
    assert spec.is_attestation_same_slot(state, attestation.data)
    assert spec.get_attesting_indices(state, attestation) == {head_voter, finality_voter}
    payment_index = spec.SLOTS_PER_EPOCH
    state.builder_pending_payments[payment_index] = spec.BuilderPendingPayment(
        weight=spec.Gwei(0),
        withdrawal=spec.BuilderPendingWithdrawal(
            fee_recipient=spec.ExecutionAddress(),
            amount=spec.Gwei(10**9),
            builder_index=0,
        ),
    )

    yield from run_attestation_processing(spec, state, attestation)

    assert state.builder_pending_payments[payment_index].weight == (
        state.validators[finality_voter].effective_balance
    )
