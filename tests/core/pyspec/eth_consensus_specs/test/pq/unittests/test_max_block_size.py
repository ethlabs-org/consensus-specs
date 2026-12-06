from eth_consensus_specs.test.context import single_phase, spec_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.p2p_size_bounds import (
    build_max_size_signed_beacon_block_pq,
)


@with_phases([PQ])
@spec_test
@single_phase
def test_max_size_block_fits_payload(spec):
    """
    Test that a block with every field at its limit, including
    ``MAX_ATTESTATION_SIGNATURES_PER_BLOCK`` signatures, fits in a gossip
    message.
    """
    encoded = build_max_size_signed_beacon_block_pq(spec).encode_bytes()
    assert len(encoded) <= spec.config.MAX_PAYLOAD_SIZE
