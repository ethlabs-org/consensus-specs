from eth_consensus_specs.test.context import (
    always_bls,
    spec_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import (
    get_valid_attestation,
    to_single_attestation,
)
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.fork_choice import (
    get_genesis_forkchoice_store_and_block,
)
from eth_consensus_specs.test.helpers.gossip import (
    get_filename,
    get_seen,
    run_validate_gossip,
    wrap_genesis_block,
)
from eth_consensus_specs.test.helpers.state import next_slot


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
@always_bls
def test_gossip_beacon_attestation__reject_second_committee(spec, state):
    """
    A correctly signed single attestation of a member of the second committee
    of the slot, on its subnet, is rejected: only the first committee votes.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_attestation"
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    anchor_root = anchor_block.hash_tree_root()

    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    next_slot(spec, state)

    committees_per_slot = spec.get_committee_count_per_slot(state, spec.get_current_epoch(state))
    assert committees_per_slot >= 2
    attestation = get_valid_attestation(
        spec, state, signed=True, index=1, beacon_block_root=anchor_root
    )
    attestation = to_single_attestation(spec, state, attestation)
    assert attestation.committee_index == 1

    yield get_filename(attestation), attestation

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, attestation.data.slot)
    current_time_ms += 500
    subnet_id = spec.compute_subnet_for_attestation(
        committees_per_slot, attestation.data.slot, attestation.committee_index
    )
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses={},
    )
    assert result == "reject"
    assert reason == "committee index out of range"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(attestation),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )
