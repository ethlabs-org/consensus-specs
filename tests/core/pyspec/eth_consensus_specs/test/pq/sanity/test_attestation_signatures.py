from eth_consensus_specs.test.context import (
    always_bls,
    expect_assertion_error,
    spec_configured_state_test,
    spec_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import (
    get_valid_attestation,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block,
    build_empty_block_for_next_slot,
    get_block_attestation_signatures,
    sign_block,
)
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.state import (
    next_slots,
    state_transition_and_sign_block,
)

SIGNATURE_CAP = 4
# Enough seats that every validator of the minimal test state holds one, so
# that each slot has two committees
ENOUGH_SEATS_FOR_TWO_COMMITTEES = {"SEAT_COUNT": 4096}


def get_single_attestations(spec, state, data, attesters_by_committee):
    """
    The signed ``SingleAttestation`` of each attester in
    ``attesters_by_committee``, a map from committee index to attesters.
    """
    single_attestations = []
    for committee_index, attesters in attesters_by_committee.items():
        for attester_index in attesters:
            single_attestations.append(
                spec.SingleAttestation(
                    committee_index=committee_index,
                    attester_index=attester_index,
                    data=data,
                    signature=spec.get_attestation_signature(state, data, privkeys[attester_index]),
                )
            )
    return single_attestations


def get_attestations_with_signatures(spec, state, slot, count):
    """
    Attestations at ``slot`` by ``count`` attesters, taken from its committees
    in order, and the signatures of their attesters.
    """
    attestations = []
    remaining = count
    committees_per_slot = spec.get_committee_count_per_slot(state, spec.compute_epoch_at_slot(slot))
    for index in range(committees_per_slot):
        if remaining == 0:
            break
        committee = spec.get_beacon_committee(state, slot, index)
        attesters = set(committee[:remaining])
        remaining -= len(attesters)
        attestations.append(
            get_valid_attestation(
                spec,
                state,
                slot=slot,
                index=index,
                filter_participant_set=lambda participants, attesters=attesters: (
                    participants & attesters
                ),
            )
        )
    assert remaining == 0
    signatures = get_block_attestation_signatures(spec, state, attestations)
    return attestations, signatures


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_configured_state_test(ENOUGH_SEATS_FOR_TWO_COMMITTEES)
@always_bls
def test_attestation_signatures_in_aggregation_bit_order(spec, state):
    """
    Test that a block's attestation signatures follow the aggregation bits of
    an attestation over two committees, built by ``compute_on_chain_attestation``
    from single attestations received out of order, and that the same signatures
    in attester index order are rejected.
    """
    next_slots(spec, state, 1)
    slot = state.slot
    assert spec.get_committee_count_per_slot(state, spec.get_current_epoch(state)) >= 2
    committee_0 = spec.get_beacon_committee(state, slot, 0)
    committee_1 = spec.get_beacon_committee(state, slot, 1)
    # Two attesters per committee. In the first committee, the earlier one has
    # the higher index, so committee order is not index order.
    first, second = next(
        (committee_0[i], committee_0[j])
        for i in range(len(committee_0))
        for j in range(i + 1, len(committee_0))
        if committee_0[i] > committee_0[j]
    )
    attesters_by_committee = {
        spec.CommitteeIndex(0): [second, first],
        spec.CommitteeIndex(1): [committee_1[-1], committee_1[0]],
    }
    data = get_valid_attestation(spec, state, slot=slot, index=0).data
    single_attestations = get_single_attestations(spec, state, data, attesters_by_committee)
    attestation, signatures = spec.compute_on_chain_attestation(
        state, list(reversed(single_attestations))
    )
    assert spec.get_committee_indices(attestation.committee_bits) == [0, 1]

    signature_by_attester = {
        single.attester_index: single.signature for single in single_attestations
    }
    attesters_in_bit_order = [
        index for committee in (committee_0, committee_1) for index in committee
    ]
    attesters_in_bit_order = [
        index for index in attesters_in_bit_order if index in signature_by_attester
    ]
    assert list(signatures) == [signature_by_attester[index] for index in attesters_in_bit_order]
    assert attesters_in_bit_order != sorted(attesters_in_bit_order)

    yield "pre", state

    block = build_empty_block_for_next_slot(spec, state)
    block.body.attestations = spec.Attestations.of(attestation)
    # The same signatures in attester index order
    block.body.attestation_signatures = spec.XMSSSignatures(
        data=[signature_by_attester[index] for index in sorted(attesters_in_bit_order)]
    )
    state_transition_and_sign_block(spec, state.copy(), block.copy(), expect_fail=True)
    # Only the last signature wrong
    block.body.attestation_signatures = spec.XMSSSignatures(
        data=list(signatures)[:-1] + [signatures[0]]
    )
    state_transition_and_sign_block(spec, state.copy(), block.copy(), expect_fail=True)

    block.body.attestation_signatures = spec.XMSSSignatures(data=signatures)
    signed_block = state_transition_and_sign_block(spec, state, block)

    yield "blocks", [signed_block]
    yield "post", state

    for index in attesters_in_bit_order:
        assert spec.has_flag(
            state.current_epoch_participation[index], spec.TIMELY_TARGET_FLAG_INDEX
        )


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_configured_state_test(ENOUGH_SEATS_FOR_TWO_COMMITTEES)
@always_bls
def test_attestation_signatures_for_second_committee_only(spec, state):
    """
    Test that the signatures of an attestation that covers only the second
    committee of its slot are verified against that committee.
    """
    next_slots(spec, state, 1)
    slot = state.slot
    assert spec.get_committee_count_per_slot(state, spec.get_current_epoch(state)) >= 2
    committee_1 = spec.get_beacon_committee(state, slot, 1)
    attesters = set(committee_1[:2])
    data = get_valid_attestation(spec, state, slot=slot, index=1).data
    single_attestations = get_single_attestations(
        spec, state, data, {spec.CommitteeIndex(1): list(committee_1[:2])}
    )
    attestation, signatures = spec.compute_on_chain_attestation(state, single_attestations)
    assert spec.get_committee_indices(attestation.committee_bits) == [1]

    yield "pre", state

    block = build_empty_block_for_next_slot(spec, state)
    block.body.attestations = spec.Attestations.of(attestation)
    block.body.attestation_signatures = spec.XMSSSignatures(data=signatures)
    signed_block = state_transition_and_sign_block(spec, state, block)

    yield "blocks", [signed_block]
    yield "post", state

    for index in attesters:
        assert spec.has_flag(
            state.current_epoch_participation[index], spec.TIMELY_TARGET_FLAG_INDEX
        )


@with_phases([PQ])
@spec_state_test
def test_invalid_attestations_without_signatures(spec, state):
    """
    Test that a block with attestations and no signatures is invalid.
    """
    next_slots(spec, state, 1)
    attestations, signatures = get_attestations_with_signatures(spec, state, state.slot, 3)

    yield "pre", state

    block = build_empty_block_for_next_slot(spec, state)
    block.body.attestations = spec.Attestations.of(*attestations)
    assert len(block.body.attestation_signatures) == 0
    spec.process_slots(state, block.slot)

    # The state root is that of a client that skips the missing signatures, so
    # that only the signature check rejects the block
    skipping_state = state.copy()
    signed_body = block.body.copy()
    signed_body.attestation_signatures = signatures
    spec.process_block(
        skipping_state,
        spec.BeaconBlock(
            slot=block.slot,
            proposer_index=block.proposer_index,
            parent_root=block.parent_root,
            body=signed_body,
        ),
    )
    skipping_state.latest_block_header.body_root = spec.hash_tree_root(block.body)
    block.state_root = skipping_state.hash_tree_root()

    # Process the block directly, since the test helpers fill in missing
    # signatures
    expect_assertion_error(lambda: spec.process_block(state, block))
    signed_block = sign_block(spec, state, block)

    yield "blocks", [signed_block]
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_invalid_missing_attestation_signature(spec, state):
    """
    Test that a block with one signature fewer than its attesters is invalid.
    """
    next_slots(spec, state, 1)
    attestations, signatures = get_attestations_with_signatures(spec, state, state.slot, 3)

    yield "pre", state

    block = build_empty_block_for_next_slot(spec, state)
    block.body.attestations = spec.Attestations.of(*attestations)
    block.body.attestation_signatures = spec.XMSSSignatures(data=list(signatures)[:-1])
    signed_block = state_transition_and_sign_block(spec, state, block, expect_fail=True)

    yield "blocks", [signed_block]
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_invalid_extra_attestation_signature(spec, state):
    """
    Test that a block with one signature more than its attesters is invalid.
    """
    next_slots(spec, state, 1)
    attestations, signatures = get_attestations_with_signatures(spec, state, state.slot, 3)

    yield "pre", state

    block = build_empty_block_for_next_slot(spec, state)
    block.body.attestations = spec.Attestations.of(*attestations)
    block.body.attestation_signatures = spec.XMSSSignatures(data=list(signatures) + [signatures[0]])
    signed_block = state_transition_and_sign_block(spec, state, block, expect_fail=True)

    yield "blocks", [signed_block]
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_invalid_attestation_signatures_without_attestations(spec, state):
    """
    Test that a block with signatures but no attestations is invalid.
    """
    next_slots(spec, state, 1)
    _, signatures = get_attestations_with_signatures(spec, state, state.slot, 1)

    yield "pre", state

    block = build_empty_block_for_next_slot(spec, state)
    block.body.attestation_signatures = signatures
    signed_block = state_transition_and_sign_block(spec, state, block, expect_fail=True)

    yield "blocks", [signed_block]
    yield "post", None


@with_phases([PQ])
@spec_configured_state_test({"MAX_ATTESTATION_SIGNATURES_PER_BLOCK": SIGNATURE_CAP})
def test_attestation_signatures_at_cap(spec, state):
    """
    Test that a block with exactly ``MAX_ATTESTATION_SIGNATURES_PER_BLOCK``
    signatures is valid and passes the gossip limit.
    """
    next_slots(spec, state, 1)
    attestations, signatures = get_attestations_with_signatures(
        spec, state, state.slot, SIGNATURE_CAP
    )
    assert len(signatures) == spec.config.MAX_ATTESTATION_SIGNATURES_PER_BLOCK

    yield "pre", state

    block = build_empty_block_for_next_slot(spec, state)
    block.body.attestations = spec.Attestations.of(*attestations)
    block.body.attestation_signatures = signatures
    spec.verify_block_body_operation_limits(block.body)
    signed_block = state_transition_and_sign_block(spec, state, block)

    yield "blocks", [signed_block]
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"MAX_ATTESTATION_SIGNATURES_PER_BLOCK": SIGNATURE_CAP})
def test_invalid_attestation_signatures_over_cap(spec, state):
    """
    Test that a block with one signature over
    ``MAX_ATTESTATION_SIGNATURES_PER_BLOCK`` is invalid and rejected on gossip,
    even though each signature matches an attester.
    """
    next_slots(spec, state, 1)
    attestations, signatures = get_attestations_with_signatures(
        spec, state, state.slot, SIGNATURE_CAP + 1
    )
    assert len(signatures) == spec.config.MAX_ATTESTATION_SIGNATURES_PER_BLOCK + 1

    yield "pre", state

    block = build_empty_block_for_next_slot(spec, state)
    block.body.attestations = spec.Attestations.of(*attestations)
    block.body.attestation_signatures = signatures
    try:
        spec.verify_block_body_operation_limits(block.body)
        raise AssertionError("expected a gossip rejection")
    except spec.GossipReject:
        pass
    signed_block = state_transition_and_sign_block(spec, state, block, expect_fail=True)

    yield "blocks", [signed_block]
    yield "post", None


@with_phases([PQ])
@spec_state_test
@always_bls
def test_votes_of_two_slots_after_missed_slot(spec, state):
    """
    Test that the block after a missed slot includes the votes of the slot
    before it and of the missed slot, with their signatures in the order of the
    attestations, and that only the votes of the missed slot, included one slot
    later, earn the timely head flag.
    """
    next_slots(spec, state, 1)
    block_1 = build_empty_block_for_next_slot(spec, state)

    yield "pre", state

    signed_block_1 = state_transition_and_sign_block(spec, state, block_1)
    (older_attestation,), older_signatures = get_attestations_with_signatures(
        spec, state, block_1.slot, 2
    )

    # The next slot is missed, and its committee still votes for block 1
    missed_slot = block_1.slot + 1
    vote_state = state.copy()
    next_slots(spec, vote_state, 1)
    (newer_attestation,), newer_signatures = get_attestations_with_signatures(
        spec, vote_state, missed_slot, 2
    )
    assert newer_attestation.data.beacon_block_root == older_attestation.data.beacon_block_root

    block_3 = build_empty_block(spec, state, slot=missed_slot + 1)
    block_3.body.attestations = spec.Attestations.of(newer_attestation, older_attestation)
    block_3.body.attestation_signatures = spec.XMSSSignatures(
        data=list(older_signatures) + list(newer_signatures)
    )
    # The signatures do not follow the order of the attestations
    state_transition_and_sign_block(spec, state.copy(), block_3.copy(), expect_fail=True)

    block_3.body.attestations = spec.Attestations.of(older_attestation, newer_attestation)
    signed_block_3 = state_transition_and_sign_block(spec, state, block_3)

    yield "blocks", [signed_block_1, signed_block_3]
    yield "post", state

    older_attesters = spec.get_attesting_indices(state, older_attestation)
    newer_attesters = spec.get_attesting_indices(state, newer_attestation)
    for index in older_attesters:
        participation = state.current_epoch_participation[index]
        assert spec.has_flag(participation, spec.TIMELY_SOURCE_FLAG_INDEX)
        assert spec.has_flag(participation, spec.TIMELY_TARGET_FLAG_INDEX)
        assert not spec.has_flag(participation, spec.TIMELY_HEAD_FLAG_INDEX)
    for index in newer_attesters:
        participation = state.current_epoch_participation[index]
        assert spec.has_flag(participation, spec.TIMELY_SOURCE_FLAG_INDEX)
        assert spec.has_flag(participation, spec.TIMELY_TARGET_FLAG_INDEX)
        assert spec.has_flag(participation, spec.TIMELY_HEAD_FLAG_INDEX)
