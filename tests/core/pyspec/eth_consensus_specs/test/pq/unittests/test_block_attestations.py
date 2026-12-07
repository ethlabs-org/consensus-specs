from contextlib import contextmanager

from eth_consensus_specs.test.context import (
    always_bls,
    spec_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import (
    build_attestation_data,
    get_attestation_signature,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.seats import set_dynasty_seats
from eth_consensus_specs.test.helpers.state import next_slot, state_transition_and_sign_block


@contextmanager
def limits(spec, max_signatures, max_attestations):
    """
    Lower the per-block limits that ``compute_block_attestations`` reads, so
    that the minimal preset's few validators can reach them.
    """
    saved = spec.MAX_STARK_PROOF_SIZE, spec.MAX_ATTESTATIONS_PQ
    spec.MAX_STARK_PROOF_SIZE = max_signatures * spec.XMSS_SIGNATURE_SIZE
    spec.MAX_ATTESTATIONS_PQ = max_attestations
    try:
        yield
    finally:
        spec.MAX_STARK_PROOF_SIZE, spec.MAX_ATTESTATIONS_PQ = saved


def bits(bitlist):
    return [bool(bit) for bit in bitlist]


def seat_every_validator(spec, state):
    """
    Give every validator one seat, so that a slot has two committees.
    """
    set_dynasty_seats(spec, state, range(len(state.validators)))


def get_single_attestations(spec, state, data, committee_index):
    """
    The ``SingleAttestation`` of each member of a committee for ``data``, in
    committee order.
    """
    committee = spec.get_beacon_committee(state, data.slot, committee_index)
    return [
        spec.SingleAttestation(
            committee_index=committee_index,
            attester_index=index,
            data=data,
            signature=get_attestation_signature(spec, state, data, privkeys[index]),
        )
        for index in committee
    ]


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
@always_bls
def test_block_attestations_from_single_attestations(spec, state):
    """
    Single attestations received out of order, from two committees, with two
    votes that differ only in their index and a later repeat signed at another
    leaf, make one attestation per data, in the order each data was first
    seen, whose bits follow committee order and whose proof holds the first
    signature of each attester. The proof is valid in a block, which credits
    every attester.
    """
    seat_every_validator(spec, state)
    next_slot(spec, state)
    slot = state.slot
    assert spec.get_committee_count_per_slot(state, spec.get_current_epoch(state)) >= 2
    head = build_attestation_data(spec, state, slot, 0)
    other_index = head.copy()
    other_index.index = 1
    committee_0 = get_single_attestations(spec, state, head, spec.CommitteeIndex(0))
    committee_1 = get_single_attestations(spec, state, head, spec.CommitteeIndex(1))
    other = get_single_attestations(spec, state, other_index, spec.CommitteeIndex(1))[:1]
    repeat = committee_1[1].copy()
    domain = spec.get_domain(state, spec.DOMAIN_BEACON_ATTESTER, head.target.epoch)
    repeat.signature = spec.xmss_sign(
        privkeys[repeat.attester_index], 2, spec.compute_signing_root(head, domain)
    )
    assert repeat.signature != committee_1[1].signature
    # The later committee first, then the other vote, then the earlier
    # committee in reverse, then a valid repeat with another signature
    singles = committee_1[1:] + other + committee_0[::-1] + [repeat]

    block = build_empty_block_for_next_slot(spec, state)
    attestations, proof = spec.compute_block_attestations(state, singles)

    assert [attestation.data for attestation in attestations] == [head, other_index]
    first, second = attestations
    assert spec.get_committee_indices(first.committee_bits) == [0, 1]
    assert bits(first.aggregation_bits) == [True] * len(committee_0) + [False] + [True] * (
        len(committee_1) - 1
    )
    assert spec.get_committee_indices(second.committee_bits) == [1]
    assert bits(second.aggregation_bits) == [True] + [False] * (len(committee_1) - 1)
    signature_count = len(committee_0) + len(committee_1) - 1 + 1
    assert len(proof) == signature_count * spec.XMSS_SIGNATURE_SIZE
    assert bytes(committee_1[1].signature) in bytes(proof)
    assert bytes(repeat.signature) not in bytes(proof)

    block.body.attestations = spec.Attestations(data=attestations)
    block.body.proof = proof
    state_transition_and_sign_block(spec, state, block)

    for single in committee_0 + committee_1[1:] + other:
        assert state.current_epoch_participation[single.attester_index] != 0


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs committees of at least four")
@spec_state_test
def test_block_attestations_stop_at_limits(spec, state):
    """
    Single attestations beyond the signature limit are left out, as are those
    whose data would need an attestation beyond the attestation limit, while
    later ones with data already included still fit. A repeat takes no room,
    reaching the signature limit leaves no empty attestation, and no single
    attestations make no attestations.
    """
    next_slot(spec, state)
    slot = state.slot
    head = build_attestation_data(spec, state, slot, 0)
    other_head = head.copy()
    other_head.beacon_block_root = spec.Root(b"\x01" * 32)
    committee = get_single_attestations(spec, state, head, spec.CommitteeIndex(0))
    other = get_single_attestations(spec, state, other_head, spec.CommitteeIndex(0))
    assert len(committee) >= 4

    with limits(spec, max_signatures=3, max_attestations=1):
        attestations, proof = spec.compute_block_attestations(
            state, committee[:1] + other[:1] + committee[:1] + committee[1:]
        )
    assert len(attestations) == 1
    assert attestations[0].data == head
    assert bits(attestations[0].aggregation_bits) == [True] * 3 + [False] * (len(committee) - 3)
    assert len(proof) == 3 * spec.XMSS_SIGNATURE_SIZE

    with limits(spec, max_signatures=2, max_attestations=2):
        attestations, proof = spec.compute_block_attestations(state, committee[:2] + other[:1])
    assert [attestation.data for attestation in attestations] == [head]
    assert len(proof) == 2 * spec.XMSS_SIGNATURE_SIZE

    assert spec.compute_block_attestations(state, []) == ([], spec.AttestationProof())


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
def test_block_attestations_skip_attester_outside_committee(spec, state):
    """
    A single attestation whose attester is not in its committee, or whose
    committee index is out of range, is skipped: it takes no room and does not
    keep out the attester's valid single attestation that follows.
    """
    seat_every_validator(spec, state)
    next_slot(spec, state)
    slot = state.slot
    committees_per_slot = spec.get_committee_count_per_slot(state, spec.get_current_epoch(state))
    assert committees_per_slot >= 2
    head = build_attestation_data(spec, state, slot, 0)
    committee = get_single_attestations(spec, state, head, spec.CommitteeIndex(0))
    wrong_committee = committee[0].copy()
    wrong_committee.committee_index = spec.CommitteeIndex(1)
    # A committee index one past the last of the slot reaches into the next
    # slot's first committee, so take an attester from there
    next_attester = spec.get_beacon_committee(state, slot + 1, spec.CommitteeIndex(0))[0]
    out_of_range = spec.SingleAttestation(
        committee_index=committees_per_slot,
        attester_index=next_attester,
        data=head,
        signature=get_attestation_signature(spec, state, head, privkeys[next_attester]),
    )
    assert next_attester in spec.get_beacon_committee(state, slot, committees_per_slot)

    with limits(spec, max_signatures=2, max_attestations=1):
        attestations, proof = spec.compute_block_attestations(
            state, [wrong_committee, out_of_range] + committee
        )

    assert len(attestations) == 1
    assert spec.get_committee_indices(attestations[0].committee_bits) == [0]
    assert bits(attestations[0].aggregation_bits) == [True] * 2 + [False] * (len(committee) - 2)
    assert bytes(proof) == bytes(committee[0].signature) + bytes(committee[1].signature)


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs committees of at least three")
@spec_state_test
@always_bls
def test_block_attestations_skip_signature_of_other_key(spec, state):
    """
    A single attestation whose signature does not verify against its
    attester's public key in the state, as when another branch gave the
    attester another key, is skipped and takes no room.
    """
    next_slot(spec, state)
    head = build_attestation_data(spec, state, state.slot, 0)
    committee = get_single_attestations(spec, state, head, spec.CommitteeIndex(0))
    assert len(committee) >= 3
    other_key = committee[0].copy()
    other_key.signature = committee[2].signature

    with limits(spec, max_signatures=2, max_attestations=1):
        attestations, proof = spec.compute_block_attestations(state, [other_key] + committee[1:])

    assert bits(attestations[0].aggregation_bits) == [False, True, True] + [False] * (
        len(committee) - 3
    )
    assert bytes(proof) == bytes(committee[1].signature) + bytes(committee[2].signature)
