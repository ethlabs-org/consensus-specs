from eth_consensus_specs.test.context import (
    always_bls,
    spec_configured_state_test,
    spec_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import get_valid_attestation
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.seats import (
    advance_past_dynasty_start,
    get_dynasty_seats,
    make_dynasty_ready,
)
from eth_consensus_specs.test.helpers.state import (
    get_balance,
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


def get_epoch_members(spec, state, epoch):
    """
    The members of every committee of ``epoch``, in slot and committee order.
    """
    start_slot = spec.compute_start_slot_at_epoch(epoch)
    members = []
    for slot in range(start_slot, start_slot + spec.SLOTS_PER_EPOCH):
        members.extend(member for _, member in get_slot_members(spec, state, slot))
    return members


def set_all_seats(spec, state, seats):
    for dynasty in range(spec.DYNASTY_SEATS_LENGTH):
        state.dynasty_seats[dynasty] = spec.Seats(data=seats)


def make_leaver(spec, state, rotation):
    """
    Give a validator without a seat the seats that rotation ``rotation`` (1 for
    the first) replaces, so that it holds seats until then and leaves at it.
    """
    seats = get_dynasty_seats(spec, state, 0)
    leaver = next(index for index in range(len(state.validators)) if index not in seats)
    step = max(1, len(seats) // spec.config.SEAT_ROTATION_QUOTIENT)
    first = (rotation - 1) * step
    seats[first : first + step] = [leaver] * step
    set_all_seats(spec, state, seats)
    return leaver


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
@spec_configured_state_test({"SEAT_QUORUM_DYNASTIES": 2})
def test_committees_list_holders_of_both_dynasties_once(spec, state):
    """
    Test that with ``SEAT_QUORUM_DYNASTIES`` of 2, the committees of the first
    epoch of a dynasty list each active holder of a seat in it or in the
    dynasty before exactly once, including one that left its seats, and leave
    out a holder that exited.
    """
    leaver = make_leaver(spec, state, 1)
    exiter = next(index for index in get_dynasty_seats(spec, state, 0) if index != leaver)
    next_epoch(spec, state)
    assert state.dynasty == 1
    start_epoch = state.dynasty_start_epoch
    state.validators[exiter].exit_epoch = start_epoch
    old_seats = set(get_dynasty_seats(spec, state, 0))
    new_seats = set(get_dynasty_seats(spec, state, 1))
    assert leaver in old_seats - new_seats
    transition_to(spec, state, spec.compute_start_slot_at_epoch(start_epoch))

    members = get_epoch_members(spec, state, start_epoch)
    expected = (old_seats | new_seats) - {exiter}
    assert len(members) == len(set(members))
    assert set(members) == expected
    assert leaver in members
    assert exiter not in members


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


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
@always_bls
def test_multi_seat_holder_vote_earns_all_its_seats(spec, state):
    """
    Test that the proposer that includes the one vote of a holder of k seats
    earns k times what it earns for the same vote of a holder of one seat in
    the same committee.
    """
    epoch = spec.get_current_epoch(state)
    seats = spec.get_seat_lists(state, epoch)[-1]
    seat_counts = spec.get_seat_counts(state, seats, epoch)
    holder = max(range(len(seat_counts)), key=lambda index: seat_counts[index])
    seat_count = int(seat_counts[holder])
    assert seat_count >= 2
    slot, committee_index = find_slot_of(spec, state, epoch, holder)
    committee = spec.get_beacon_committee(state, slot, committee_index)
    single = next(index for index in committee if seat_counts[index] == 1)
    transition_to(spec, state, slot)
    holder_attestation, holder_signatures = build_attestation_with(
        spec, state, slot, committee_index, holder, count=1
    )
    single_attestation, single_signatures = build_attestation_with(
        spec, state, slot, committee_index, single, count=1
    )

    def proposer_balance_after(attestations, signatures):
        post = state.copy()
        block = build_empty_block_for_next_slot(spec, post)
        block.body.attestations = spec.Attestations.of(*attestations)
        block.body.attestation_signatures = spec.XMSSSignatures(data=signatures)
        state_transition_and_sign_block(spec, post, block)
        return get_balance(spec, post, block.proposer_index)

    empty = proposer_balance_after([], [])
    holder_reward = proposer_balance_after([holder_attestation], holder_signatures) - empty
    single_reward = proposer_balance_after([single_attestation], single_signatures) - empty

    assert single_reward > 0
    assert abs(holder_reward - seat_count * single_reward) < seat_count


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
    # A validator without a seat takes the seats the second rotation
    # replaces, so that it leaves at dynasty 2, when the three stored seat
    # lists all differ
    leaver = make_leaver(spec, state, 2)
    next_epoch(spec, state)
    assert state.dynasty == 1
    advance_past_dynasty_start(spec, state)
    make_dynasty_ready(spec, state)
    next_epoch(spec, state)
    assert state.dynasty == 2
    start_epoch = state.dynasty_start_epoch
    old_seats = set(get_dynasty_seats(spec, state, 1))
    new_seats = set(get_dynasty_seats(spec, state, 2))
    assert leaver in old_seats - new_seats
    assert len({tuple(get_dynasty_seats(spec, state, d)) for d in range(3)}) == 3

    transition_to(spec, state, spec.compute_start_slot_at_epoch(start_epoch - 1))
    old_slot, old_index = find_slot_of(spec, state, start_epoch - 1, leaver)
    # The committees an attester of the epoch before signs for
    old_members_at_vote = get_epoch_members(spec, state, start_epoch - 1)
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
    # The including state checks the epoch before against the dynasty before,
    # and the current epoch against the new one
    old_members = get_epoch_members(spec, state, start_epoch - 1)
    new_members = get_epoch_members(spec, state, start_epoch)
    assert old_members == old_members_at_vote
    assert set(old_members) == old_seats
    assert set(new_members) == new_seats
    assert entrant not in old_members
    assert leaver not in new_members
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
