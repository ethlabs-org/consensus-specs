from eth_consensus_specs.test.context import (
    always_bls,
    expect_assertion_error,
    single_phase,
    spec_test,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.keys import privkeys, xmss_pubkeys
from eth_consensus_specs.utils.test_xmss import MESSAGE, OTHER_PUBKEY, PUBKEY, SIGNATURE

OTHER_MESSAGE = b"\x02" * 32


def get_fixtures(spec):
    """
    Two keys and two messages: key ``a`` signs the first message (a known
    answer), and key ``b`` signs both, so that every signature differs.
    """
    a = spec.XMSSPubkey(PUBKEY)
    b = spec.XMSSPubkey(xmss_pubkeys[0])
    signature_a = spec.XMSSSignature(SIGNATURE)
    signature_b = spec.xmss_sign(privkeys[0], 0, spec.Bytes32(MESSAGE))
    signature_b_other = spec.xmss_sign(privkeys[0], 1, spec.Bytes32(OTHER_MESSAGE))
    statement_1 = spec.XMSSAggregateStatement(pubkeys=[a, b], message=spec.Bytes32(MESSAGE))
    statement_2 = spec.XMSSAggregateStatement(pubkeys=[b], message=spec.Bytes32(OTHER_MESSAGE))
    signatures_1 = [signature_a, signature_b]
    signatures_2 = [signature_b_other]
    return statement_1, statement_2, signatures_1, signatures_2


def proof_of(spec, *signatures):
    return spec.AttestationProof(data=b"".join(bytes(signature) for signature in signatures))


@with_phases([PQ])
@spec_test
@single_phase
@always_bls
def test_proof_concatenates_signatures_in_statement_and_key_order(spec):
    """
    Test that a proof is the signatures concatenated by statement and, within
    a statement, by key, and that the same signatures in another order, or a
    statement checked against another message, are invalid.
    """
    statement_1, statement_2, signatures_1, signatures_2 = get_fixtures(spec)
    statements = [statement_1, statement_2]
    proof = spec.stark_prove_aggregates(statements, [signatures_1, signatures_2])
    assert bytes(proof) == bytes(proof_of(spec, *signatures_1, *signatures_2))
    assert spec.stark_verify_aggregates(statements, proof)

    # Keys swapped within the first statement
    swapped = proof_of(spec, signatures_1[1], signatures_1[0], *signatures_2)
    assert not spec.stark_verify_aggregates(statements, swapped)
    # Statements swapped against the proof
    assert not spec.stark_verify_aggregates([statement_2, statement_1], proof)
    # The second key's signature replaced by the first key's
    repeated = proof_of(spec, signatures_1[0], signatures_1[0], *signatures_2)
    assert not spec.stark_verify_aggregates(statements, repeated)
    # The second statement checked against the first statement's message
    wrong_message = spec.XMSSAggregateStatement(
        pubkeys=statement_2.pubkeys, message=statement_1.message
    )
    assert not spec.stark_verify_aggregates([statement_1, wrong_message], proof)


@with_phases([PQ])
@spec_test
@single_phase
@always_bls
def test_merged_proof_verifies_statements_in_order(spec):
    """
    Test that merging proofs concatenates them in order, so the merged proof
    verifies their statements in that order only, and that a statement whose
    last key did not sign fails.
    """
    statement_1, statement_2, signatures_1, signatures_2 = get_fixtures(spec)
    proof_1 = spec.stark_prove_aggregates([statement_1], [signatures_1])
    proof_2 = spec.stark_prove_aggregates([statement_2], [signatures_2])
    merged = spec.stark_merge_proofs([proof_1, proof_2])
    assert bytes(merged) == bytes(proof_1) + bytes(proof_2)
    assert spec.stark_verify_aggregates([statement_1, statement_2], merged)
    assert not spec.stark_verify_aggregates([statement_2, statement_1], merged)

    unsigned_last = spec.XMSSAggregateStatement(
        pubkeys=[statement_1.pubkeys[0], spec.XMSSPubkey(OTHER_PUBKEY)],
        message=statement_1.message,
    )
    assert not spec.stark_verify_aggregates([unsigned_last], proof_1)


@with_phases([PQ])
@spec_test
@single_phase
@always_bls
def test_invalid_proof_with_wrong_length(spec):
    """
    Test that a proof is invalid with a signature fewer or more than its
    statements' keys, with a partial signature, or with bytes but no
    statements.
    """
    statement_1, statement_2, signatures_1, signatures_2 = get_fixtures(spec)
    statements = [statement_1, statement_2]
    assert spec.stark_verify_aggregates(statements, proof_of(spec, *signatures_1, *signatures_2))
    assert not spec.stark_verify_aggregates(statements, proof_of(spec, *signatures_1))
    assert not spec.stark_verify_aggregates(
        statements, proof_of(spec, *signatures_1, *signatures_2, *signatures_2)
    )
    partial = spec.AttestationProof(
        data=bytes(proof_of(spec, *signatures_1, *signatures_2)) + b"\x00"
    )
    assert not spec.stark_verify_aggregates(statements, partial)

    assert spec.stark_verify_aggregates([], spec.stark_prove_aggregates([], []))
    assert not spec.stark_verify_aggregates([], spec.AttestationProof(data=b"\x00"))
    assert not spec.stark_verify_aggregates([], proof_of(spec, signatures_1[0]))


@with_phases([PQ])
@spec_test
@single_phase
@always_bls
def test_invalid_prove_with_mismatched_signatures(spec):
    """
    Test that proving fails when the signatures do not match the statements
    in number, or a statement's keys in number.
    """
    statement_1, statement_2, signatures_1, _ = get_fixtures(spec)
    expect_assertion_error(
        lambda: spec.stark_prove_aggregates([statement_1, statement_2], [signatures_1])
    )
    expect_assertion_error(lambda: spec.stark_prove_aggregates([statement_1], [signatures_1[:1]]))
