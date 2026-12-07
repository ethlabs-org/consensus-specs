from eth_consensus_specs.test.context import (
    default_activation_threshold,
    never_bls,
    single_phase,
    spec_test,
    with_custom_state,
    with_matching_spec_config,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import build_attestation_data
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.state import next_slots, state_transition_and_sign_block

# Attestations with set aggregation bits across slots
#
# Only the first committee of each slot votes, and ``MAX_ATTESTATIONS_ELECTRA``
# attestations of the minimal preset's committees hold fewer signatures than
# ``MAX_ATTESTATION_SIGNATURES_PER_BLOCK``, so these tests use 1,024 validators,
# whose slots have 4 committees of 32.


def many_validators(spec):
    return [spec.MAX_EFFECTIVE_BALANCE] * 1024


def build_unsigned_attestation(spec, state, slot, set_bits):
    """
    An attestation for ``slot`` by its first committee, with its first
    ``set_bits`` members set, and a zero signature for each.
    """
    data = build_attestation_data(spec, state, slot, 0)
    size = len(spec.get_beacon_committee(state, slot, spec.CommitteeIndex(0)))
    assert 0 < set_bits <= size
    return spec.Attestation(
        aggregation_bits=spec.AggregationBits(data=[i < set_bits for i in range(size)]),
        data=data,
        signature=spec.XMSSSignatures(data=b"\x00" * spec.XMSS_SIGNATURE_SIZE * set_bits),
        committee_bits=spec.CommitteeBits(
            data=[index == 0 for index in range(spec.MAX_COMMITTEES_PER_SLOT)]
        ),
    )


def run_block_with_attestation_bits(spec, state, set_bits_per_slot, valid=True):
    """
    Apply a block with one attestation for each of the slots before it, the
    attestation for the ``i``-th slot back with ``set_bits_per_slot[i]`` set
    bits.
    """
    next_slots(spec, state, len(set_bits_per_slot))
    block = build_empty_block_for_next_slot(spec, state)
    for offset, set_bits in enumerate(set_bits_per_slot):
        block.body.attestations.append(
            build_unsigned_attestation(spec, state, state.slot - offset, set_bits)
        )
    set_bits = sum(set_bits_per_slot)
    assert len(block.body.attestations) <= spec.MAX_ATTESTATIONS_ELECTRA

    yield "pre", state
    signed_block = state_transition_and_sign_block(spec, state, block, expect_fail=not valid)
    yield "blocks", [signed_block]
    yield "post", state if valid else None
    return set_bits


@with_phases([PQ])
@with_presets([MINIMAL], reason="sized to the minimal preset's signature limit")
@spec_test
@with_custom_state(balances_fn=many_validators, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
@never_bls
def test_attestation_signatures_at_limit(spec, state):
    """
    A block with exactly ``MAX_ATTESTATION_SIGNATURES_PER_BLOCK`` set
    aggregation bits, spread over the first committees of several slots, is
    valid.
    """
    per_slot = [31, 31, 31, 31, 4]
    assert sum(per_slot) == spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK
    yield from run_block_with_attestation_bits(spec, state, per_slot)


@with_phases([PQ])
@with_presets([MINIMAL], reason="sized to the minimal preset's signature limit")
@spec_test
@with_custom_state(balances_fn=many_validators, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
@never_bls
def test_invalid_attestation_signatures_over_limit(spec, state):
    """
    A block with one set aggregation bit more than
    ``MAX_ATTESTATION_SIGNATURES_PER_BLOCK``, spread over the first committees
    of several slots, is invalid.
    """
    per_slot = [31, 31, 31, 31, 5]
    assert sum(per_slot) == spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK + 1
    yield from run_block_with_attestation_bits(spec, state, per_slot, valid=False)
