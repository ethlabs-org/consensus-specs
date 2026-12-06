from eth_consensus_specs.test.context import always_bls, single_phase, spec_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.utils.test_xmss import MESSAGE, OTHER_PUBKEY, PUBKEY, SIGNATURE


def statement(spec, pubkeys):
    return spec.XMSSAggregateStatement(
        pubkeys=[spec.XMSSPubkey(pubkey) for pubkey in pubkeys], message=spec.Bytes32(MESSAGE)
    )


def signatures(spec, count):
    return [spec.XMSSSignature(SIGNATURE)] * count


@with_phases([PQ])
@spec_test
@single_phase
@always_bls
def test_proof_is_concatenation_of_signatures(spec):
    """
    Test that a proof is the signatures of its statements concatenated in
    order, and that it verifies against those statements.
    """
    statements = [statement(spec, [PUBKEY]), statement(spec, [PUBKEY, PUBKEY])]
    proof = spec.stark_prove_aggregates(statements, [signatures(spec, 1), signatures(spec, 2)])
    assert bytes(proof) == SIGNATURE * 3
    assert spec.stark_verify_aggregates(statements, proof)
    assert spec.stark_verify_aggregates([], spec.stark_prove_aggregates([], []))


@with_phases([PQ])
@spec_test
@single_phase
@always_bls
def test_merged_proof_verifies_statements_in_order(spec):
    """
    Test that merging proofs concatenates them, so the merged proof verifies
    the statements of each proof in order.
    """
    statement_1 = statement(spec, [PUBKEY])
    statement_2 = statement(spec, [OTHER_PUBKEY, PUBKEY])
    proof_1 = spec.stark_prove_aggregates([statement_1], [signatures(spec, 1)])
    proof_2 = spec.stark_prove_aggregates([statement_2], [signatures(spec, 2)])
    merged = spec.stark_merge_proofs([proof_1, proof_2])
    assert bytes(merged) == bytes(proof_1) + bytes(proof_2)
    # The second statement's first key did not sign
    assert not spec.stark_verify_aggregates([statement_1, statement_2], merged)
    statement_3 = statement(spec, [PUBKEY, PUBKEY])
    proof_3 = spec.stark_prove_aggregates([statement_3], [signatures(spec, 2)])
    assert spec.stark_verify_aggregates(
        [statement_1, statement_3], spec.stark_merge_proofs([proof_1, proof_3])
    )


@with_phases([PQ])
@spec_test
@single_phase
@always_bls
def test_invalid_proof_with_wrong_signature_count(spec):
    """
    Test that a proof with a signature fewer or more than its statements' keys,
    or with a partial signature, is invalid.
    """
    statements = [statement(spec, [PUBKEY]), statement(spec, [PUBKEY])]
    one = spec.stark_prove_aggregates(statements[:1], [signatures(spec, 1)])
    assert not spec.stark_verify_aggregates(statements, one)
    three = spec.AttestationProof(data=SIGNATURE * 3)
    assert not spec.stark_verify_aggregates(statements, three)
    partial = spec.AttestationProof(data=SIGNATURE * 2 + b"\x00")
    assert not spec.stark_verify_aggregates(statements, partial)
    assert spec.stark_verify_aggregates(statements, spec.AttestationProof(data=SIGNATURE * 2))
