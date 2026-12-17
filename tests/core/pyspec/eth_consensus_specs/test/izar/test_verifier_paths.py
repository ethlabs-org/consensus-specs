"""
Lead's check for decision 11: full generalized indices of validator fields from
the actual BeaconState root on the minimal preset, and direct SSZ branch
verification against the real Heze and upgraded state roots.
"""

from eth_consensus_specs.test.context import (
    spec_test,
    with_custom_state,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR, MINIMAL
from eth_consensus_specs.test.helpers.merkle import build_proof, get_generalized_index
from eth_consensus_specs.test.helpers.pq.registrations import register_xmss_pubkeys
from eth_consensus_specs.test.izar.test_v_early import (
    activation_threshold,
    get_izar_spec,
    upgrade,
    v_early_balances,
)

FIELDS = ("slashed", "effective_balance")
INDICES = (0, 1, 31)  # 0 and 30 register and go live; 1 and 31 stay frozen


def verify(spec, state, index, field):
    gindex = get_generalized_index(type(state), "validators", index, field)
    branch = build_proof(state, gindex)
    depth = gindex.bit_length() - 1
    leaf = spec.hash_tree_root(getattr(state.validators[index], field))
    ok = spec.is_valid_merkle_branch(
        leaf, branch, depth, gindex - (1 << depth), spec.hash_tree_root(state)
    )
    return gindex, ok


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=v_early_balances, threshold_fn=activation_threshold)
@spec_test
def test_validator_field_paths(spec, phases, state):
    izar_spec = get_izar_spec(phases)
    register_xmss_pubkeys(spec, state, range(0, len(state.validators), 2))
    heze_state = state.copy()
    spec.process_slots(heze_state, spec.compute_start_slot_at_epoch(2) - 1)
    izar_state = upgrade(spec, izar_spec, state)
    rows = []
    for index in INDICES:
        for field in FIELDS:
            gh, okh = verify(spec, heze_state, index, field)
            gi, oki = verify(izar_spec, izar_state, index, field)
            assert okh and oki
            rows.append((index, field, gh, gi))
    for index in (1000, 1_000_000):
        for field in FIELDS:
            rows.append((
                index,
                field,
                get_generalized_index(type(heze_state), "validators", index, field),
                get_generalized_index(type(izar_state), "validators", index, field),
            ))
    print("\nVERIFIER-PATHS index field heze_gindex izar_gindex same")
    for index, field, gh, gi in rows:
        print("VERIFIER-PATHS", index, field, gh, gi, gh == gi)
