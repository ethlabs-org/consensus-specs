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


@with_phases([PQ])
@spec_test
@single_phase
def test_signature_cap_covers_two_slots_of_seat_holders(spec):
    """
    Test that the signature cap is at least twice the most attesters a slot
    can have, when every seat that counts has its own holder, with one or two
    quorum dynasties.
    """
    seats_per_step = max(1, spec.config.SEAT_COUNT // spec.config.SEAT_ROTATION_QUOTIENT)
    # With two quorum dynasties, committees also hold the dynasty before's
    # departing holders
    for quorum_dynasties in (1, 2):
        holders = spec.config.SEAT_COUNT + (quorum_dynasties - 1) * seats_per_step
        max_per_slot = (holders + spec.SLOTS_PER_EPOCH - 1) // spec.SLOTS_PER_EPOCH
        assert 2 * max_per_slot <= spec.config.MAX_ATTESTATION_SIGNATURES_PER_BLOCK
