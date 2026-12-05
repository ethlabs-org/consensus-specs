"""The gossip size bound of FG slashing evidence."""

from importlib import import_module

import pytest

from eth_consensus_specs.test import context


@pytest.fixture
def spec(preset):
    return import_module(f"eth_consensus_specs.eip8453.{context.DEFAULT_TEST_PRESET}")


def test_attester_slashing_bound_is_the_largest_encoding(spec):
    largest = spec.IndexedAttestation(
        attesting_indices=spec.AttestingIndices(
            data=[spec.ValidatorIndex(0)] * spec.MAX_VALIDATORS_PER_AGGREGATE
        ),
        data=spec.AttestationData(),
        proof=spec.AttestationProof(data=b"\x00" * spec.MAX_STARK_PROOF_SIZE),
    )
    slashing = spec.AttesterSlashing(attestation_1=largest, attestation_2=largest)
    assert len(slashing.encode_bytes()) == spec.MAX_ATTESTER_SLASHING_SIZE_EIP8453
