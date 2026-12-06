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
    head votes and a repeat, make one attestation per data, in the order each
    data was first seen, whose bits follow committee order. Its proof is valid
    in a block, which credits every attester.
    """
    # Seat every validator once, so that a slot has two committees
    seats = spec.Seats(data=range(len(state.validators)))
    for dynasty in range(spec.DYNASTY_SEATS_LENGTH):
        state.dynasty_seats[dynasty] = seats
    next_slot(spec, state)
    slot = state.slot
    assert spec.get_committee_count_per_slot(state, spec.get_current_epoch(state)) >= 2
    head = build_attestation_data(spec, state, slot, 0)
    other_head = head.copy()
    other_head.beacon_block_root = spec.Root(b"\x01" * 32)
    committee_0 = get_single_attestations(spec, state, head, spec.CommitteeIndex(0))
    committee_1 = get_single_attestations(spec, state, head, spec.CommitteeIndex(1))
    other = get_single_attestations(spec, state, other_head, spec.CommitteeIndex(1))[:1]
    # The later committee first, then the other head, then the earlier
    # committee in reverse, then a repeat
    singles = committee_1[1:] + other + committee_0[::-1] + committee_1[1:2]

    block = build_empty_block_for_next_slot(spec, state)
    attestations, proof = spec.compute_block_attestations(state, singles)

    assert [attestation.data for attestation in attestations] == [head, other_head]
    first, second = attestations
    assert spec.get_committee_indices(first.committee_bits) == [0, 1]
    assert bits(first.aggregation_bits) == [True] * len(committee_0) + [False] + [True] * (
        len(committee_1) - 1
    )
    assert spec.get_committee_indices(second.committee_bits) == [1]
    assert bits(second.aggregation_bits) == [True] + [False] * (len(committee_1) - 1)
    signature_count = len(committee_0) + len(committee_1) - 1 + 1
    assert len(proof) == signature_count * spec.XMSS_SIGNATURE_SIZE

    block.body.attestations = spec.Attestations(data=attestations)
    block.body.proof = proof
    yield "pre", state
    signed_block = state_transition_and_sign_block(spec, state, block)
    yield "blocks", [signed_block]
    yield "post", state

    for single in committee_0 + committee_1[1:] + other:
        assert state.current_epoch_participation[single.attester_index] != 0


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
def test_block_attestations_stop_at_limits(spec, state):
    """
    Single attestations beyond the signature limit are left out, as are those
    whose data would need an attestation beyond the attestation limit, while
    later ones with data already included still fit.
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
            state, committee[:1] + other[:1] + committee[1:]
        )

    assert len(attestations) == 1
    assert attestations[0].data == head
    assert bits(attestations[0].aggregation_bits) == [True] * 3 + [False] * (len(committee) - 3)
    assert len(proof) == 3 * spec.XMSS_SIGNATURE_SIZE
