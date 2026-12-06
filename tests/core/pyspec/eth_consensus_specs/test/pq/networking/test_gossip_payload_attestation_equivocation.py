from eth_consensus_specs.test.context import (
    spec_state_test_with_matching_config,
    with_phases,
)
from eth_consensus_specs.test.gloas.networking.test_gossip_payload_attestation_message import (
    setup_store_with_one_block,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.gossip import get_filename, get_seen, run_validate_gossip
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.signatures import get_payload_attestation_message_signature


def build_message(
    spec, state, block_root, validator_index, *, payload_present, blob_data_available
):
    message = spec.PayloadAttestationMessage(
        validator_index=validator_index,
        data=spec.PayloadAttestationData(
            beacon_block_root=block_root,
            slot=state.slot,
            payload_present=payload_present,
            blob_data_available=blob_data_available,
        ),
    )
    message.signature = get_payload_attestation_message_signature(
        spec, state, message, privkeys[validator_index]
    )
    return message


@with_phases([PQ])
@spec_state_test_with_matching_config
def test_gossip_payload_attestation_message__forward_first_conflicting_vote(spec, state):
    """
    The first vote that differs from a validator's earlier vote on the same
    block passes, so that every node sees the equivocation. A repeat of either
    vote, and any further different vote, is ignored.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "payload_attestation_message"

    store, blocks, block_root = setup_store_with_one_block(spec, state)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", [{"block": get_filename(b)} for b in blocks]

    seen = get_seen(spec)
    validator_index = spec.get_ptc(state, state.slot)[0]
    first = build_message(
        spec, state, block_root, validator_index, payload_present=True, blob_data_available=True
    )
    conflicting = build_message(
        spec, state, block_root, validator_index, payload_present=False, blob_data_available=True
    )
    third = build_message(
        spec, state, block_root, validator_index, payload_present=True, blob_data_available=False
    )
    expected = [
        (first, "valid", None),
        (conflicting, "valid", None),
        (first, "ignore", "already seen payload attestation from this validator"),
        (conflicting, "ignore", "already seen payload attestation from this validator"),
        (third, "ignore", "already seen payload attestation from this validator"),
    ]

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    for message, expected_result, expected_reason in expected:
        yield get_filename(message), message
        current_time_ms += 100
        result, reason = run_validate_gossip(
            spec,
            seen=seen,
            store=store,
            payload_attestation_message=message,
            current_time_ms=current_time_ms,
        )
        assert result == expected_result
        assert reason == expected_reason
        entry = {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(message),
            "expected": result,
        }
        if reason is not None:
            entry["reason"] = reason
        messages.append(entry)

    yield "messages", "meta", messages
