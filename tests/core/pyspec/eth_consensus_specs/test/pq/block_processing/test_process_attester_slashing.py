from eth_consensus_specs.test.context import (
    never_bls,
    single_phase,
    spec_test,
    with_custom_state,
    with_phases,
)
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_valid_attester_slashing_by_indices,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.phase0.block_processing.test_process_attester_slashing import (
    run_attester_slashing_processing,
)


def indexed_attesters_balances(spec):
    return [spec.MAX_EFFECTIVE_BALANCE] * (spec.MAX_INDEXED_ATTESTERS_PQ + 1)


@with_phases([PQ])
@spec_test
@with_custom_state(
    balances_fn=indexed_attesters_balances,
    threshold_fn=lambda spec: spec.config.EJECTION_BALANCE,
)
@single_phase
@never_bls
def test_max_indexed_attesters(spec, state):
    """
    Test that an attester slashing whose attestations each have
    ``MAX_INDEXED_ATTESTERS_PQ`` attesters and signatures is valid. Signing this
    many with XMSS is too slow, so the signatures are placeholders, which still
    have to match the attesters in number.
    """
    indices = [spec.ValidatorIndex(i) for i in range(spec.MAX_INDEXED_ATTESTERS_PQ)]
    attester_slashing = get_valid_attester_slashing_by_indices(
        spec, state, indices, signed_1=True, signed_2=True
    )
    yield from run_attester_slashing_processing(spec, state, attester_slashing)


@with_phases([PQ])
@spec_test
@with_custom_state(
    balances_fn=indexed_attesters_balances,
    threshold_fn=lambda spec: spec.config.EJECTION_BALANCE,
)
@single_phase
@never_bls
def test_invalid_too_many_indexed_attesters(spec, state):
    """
    Test that an attester slashing whose attestations each have one attester
    over ``MAX_INDEXED_ATTESTERS_PQ``, all signed, is invalid.
    """
    indices = [spec.ValidatorIndex(i) for i in range(spec.MAX_INDEXED_ATTESTERS_PQ + 1)]
    attester_slashing = get_valid_attester_slashing_by_indices(
        spec, state, indices, signed_1=True, signed_2=True
    )
    yield from run_attester_slashing_processing(spec, state, attester_slashing, valid=False)
