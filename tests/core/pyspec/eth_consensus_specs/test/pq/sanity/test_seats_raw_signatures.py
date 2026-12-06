from eth_consensus_specs.test.context import (
    always_bls,
    spec_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import get_valid_attestation
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.seats import get_dynasty_seats
from eth_consensus_specs.test.helpers.state import (
    next_epoch,
    state_transition_and_sign_block,
    transition_to,
)

SLOW_MAINNET = "seat draws are slow with the mainnet seat count"


def get_slot_members(spec, state, slot):
    """
    The members of every committee of ``slot``, committee by committee, with
    their committee index.
    """
    epoch = spec.compute_epoch_at_slot(slot)
    members = []
    for index in range(spec.get_committee_count_per_slot(state, epoch)):
        for validator_index in spec.get_beacon_committee(state, slot, spec.CommitteeIndex(index)):
            members.append((spec.CommitteeIndex(index), validator_index))
    return members


def find_slot_of(spec, state, epoch, validator_index):
    """
    The slot and committee index of ``validator_index`` in ``epoch``.
    """
    start_slot = spec.compute_start_slot_at_epoch(epoch)
    for slot in range(start_slot, start_slot + spec.SLOTS_PER_EPOCH):
        for committee_index, member in get_slot_members(spec, state, slot):
            if member == validator_index:
                return spec.Slot(slot), committee_index
    return None


def sign_single_attestations(spec, state, data, committee_index, attesters):
    return [
        spec.SingleAttestation(
            committee_index=committee_index,
            attester_index=attester_index,
            data=data,
            signature=spec.get_attestation_signature(state, data, privkeys[attester_index]),
        )
        for attester_index in attesters
    ]


def build_attestation_with(spec, state, slot, committee_index, attester, count=2):
    """
    An attestation at ``slot`` by ``attester`` and other members of its
    committee, ``count`` in all, built from signed single attestations with
    ``compute_on_chain_attestation``, and the signatures it returns.
    """
    committee = spec.get_beacon_committee(state, slot, committee_index)
    others = [index for index in committee if index != attester][: count - 1]
    data = get_valid_attestation(spec, state, slot=slot, index=committee_index).data
    single_attestations = sign_single_attestations(
        spec, state, data, committee_index, [attester] + others
    )
    return spec.compute_on_chain_attestation(state, single_attestations)


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_committees_list_each_seat_holder_once(spec, state):
    """
    Test that the committees of an epoch list each seat holder exactly once,
    however many seats it holds, so that no slot has more attesters than
    ``ceil(holders / SLOTS_PER_EPOCH)``, half of the signature cap at most.
    """
    epoch = spec.get_current_epoch(state)
    seats = spec.get_seat_lists(state, epoch)[-1]
    seat_counts = spec.get_seat_counts(state, seats, epoch)
    assert max(seat_counts) >= 2

    members = []
    largest_slot = 0
    start_slot = spec.compute_start_slot_at_epoch(epoch)
    for slot in range(start_slot, start_slot + spec.SLOTS_PER_EPOCH):
        slot_members = [member for _, member in get_slot_members(spec, state, slot)]
        members.extend(slot_members)
        largest_slot = max(largest_slot, len(slot_members))

    holders = spec.get_signer_indices(state, epoch)
    assert sorted(members) == list(holders)
    assert len(holders) == len(set(seats))
    max_per_slot = (len(holders) + spec.SLOTS_PER_EPOCH - 1) // spec.SLOTS_PER_EPOCH
    assert largest_slot <= max_per_slot
    assert 2 * max_per_slot <= spec.config.MAX_ATTESTATION_SIGNATURES_PER_BLOCK


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
@always_bls
def test_multi_seat_holder_signs_once(spec, state):
    """
    Test that a validator holding several seats signs a block's attestation
    once, that a block carrying its signature twice is invalid, and that its
    one vote earns the weight of all its seats.
    """
    epoch = spec.get_current_epoch(state)
    seats = spec.get_seat_lists(state, epoch)[-1]
    seat_counts = spec.get_seat_counts(state, seats, epoch)
    holder = max(range(len(seat_counts)), key=lambda index: seat_counts[index])
    assert seat_counts[holder] >= 2
    slot, committee_index = find_slot_of(spec, state, epoch, holder)
    transition_to(spec, state, slot)
    attestation, signatures = build_attestation_with(spec, state, slot, committee_index, holder)
    attesters = spec.get_attesting_indices(state, attestation)
    assert holder in attesters
    assert len(signatures) == len(attesters)

    yield "pre", state

    block = build_empty_block_for_next_slot(spec, state)
    block.body.attestations = spec.Attestations.of(attestation)
    # The holder's signature once per seat it holds
    committee = spec.get_beacon_committee(state, slot, committee_index)
    position = [index for index in committee if index in attesters].index(holder)
    repeated = list(signatures)
    repeated[position + 1 : position + 1] = [signatures[position]] * (seat_counts[holder] - 1)
    block.body.attestation_signatures = spec.XMSSSignatures(data=repeated)
    state_transition_and_sign_block(spec, state.copy(), block.copy(), expect_fail=True)

    block.body.attestation_signatures = spec.XMSSSignatures(data=signatures)
    signed_block = state_transition_and_sign_block(spec, state, block)

    yield "blocks", [signed_block]
    yield "post", state

    assert spec.has_flag(state.current_epoch_participation[holder], spec.TIMELY_TARGET_FLAG_INDEX)
    seat_weights = spec.get_seat_weights(state, seats, epoch)
    single_seat_weight = seat_weights[holder] // seat_counts[holder]
    assert single_seat_weight > 0
    assert seat_weights[holder] == seat_counts[holder] * single_seat_weight


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
@always_bls
def test_block_signatures_across_dynasty_switch(spec, state):
    """
    Test that one block in the first epoch of a dynasty carries the signatures
    of a vote for the epoch before, checked against the dynasty before, which
    includes a validator that left its seats, and of a vote for the current
    epoch, checked against the new dynasty, which includes a validator that
    entered a seat.
    """
    # A validator without a seat takes the seats the first rotation replaces,
    # so that it leaves
    leaver = next(
        index
        for index in range(len(state.validators))
        if index not in get_dynasty_seats(spec, state, 0)
    )
    seats = get_dynasty_seats(spec, state, 0)
    step = max(1, len(seats) // spec.config.SEAT_ROTATION_QUOTIENT)
    seats[:step] = [leaver] * step
    for dynasty in range(spec.DYNASTY_SEATS_LENGTH):
        state.dynasty_seats[dynasty] = spec.Seats(data=seats)
    next_epoch(spec, state)
    assert state.dynasty == 1
    start_epoch = state.dynasty_start_epoch
    old_seats = set(get_dynasty_seats(spec, state, 0))
    new_seats = set(get_dynasty_seats(spec, state, 1))
    assert leaver in old_seats - new_seats

    transition_to(spec, state, spec.compute_start_slot_at_epoch(start_epoch - 1))
    old_slot, old_index = find_slot_of(spec, state, start_epoch - 1, leaver)
    # An entrant that attests early enough in the start epoch for the block
    # after its slot to stay in that epoch
    last_slot = spec.compute_start_slot_at_epoch(start_epoch) + spec.SLOTS_PER_EPOCH - 2
    entrant, new_slot, new_index = next(
        (index, *found)
        for index in sorted(new_seats - old_seats)
        if (found := find_slot_of(spec, state, start_epoch, index)) is not None
        and found[0] <= last_slot
    )
    assert leaver not in new_seats
    assert entrant not in old_seats

    transition_to(spec, state, new_slot)
    assert spec.get_current_epoch(state) == start_epoch
    old_attestation, old_signatures = build_attestation_with(
        spec, state, old_slot, old_index, leaver
    )
    new_attestation, new_signatures = build_attestation_with(
        spec, state, new_slot, new_index, entrant
    )

    yield "pre", state

    block = build_empty_block_for_next_slot(spec, state)
    block.body.attestations = spec.Attestations.of(old_attestation, new_attestation)
    block.body.attestation_signatures = spec.XMSSSignatures(
        data=list(old_signatures) + list(new_signatures)
    )
    signed_block = state_transition_and_sign_block(spec, state, block)

    yield "blocks", [signed_block]
    yield "post", state

    assert spec.has_flag(state.previous_epoch_participation[leaver], spec.TIMELY_TARGET_FLAG_INDEX)
    assert spec.has_flag(state.current_epoch_participation[entrant], spec.TIMELY_TARGET_FLAG_INDEX)
