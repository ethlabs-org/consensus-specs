from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    with_gloas_and_later,
)
from eth_consensus_specs.test.helpers.bls_to_execution_changes import get_signed_address_change
from eth_consensus_specs.test.helpers.gossip import (
    get_filename,
    get_seen,
    get_store_from_state,
    run_validate_gossip,
)


@with_gloas_and_later
@spec_configured_state_test({"BLS_TO_EXECUTION_CHANGES_OFF_EPOCH": 0}, activate_at_genesis=True)
def test_gossip_bls_to_execution_change__ignore_bls_to_execution_changes_off(spec, state):
    """
    A valid BLS to execution change is ignored once these changes are off.
    """
    yield "topic", "meta", "bls_to_execution_change"
    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)

    signed_address_change = get_signed_address_change(spec, state)
    yield get_filename(signed_address_change), signed_address_change

    result, reason = run_validate_gossip(
        spec,
        seen=get_seen(spec),
        store=store,
        signed_bls_to_execution_change=signed_address_change,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "bls to execution changes are off"

    yield (
        "messages",
        "meta",
        [
            {
                "current_time_ms": int(current_time_ms),
                "message": get_filename(signed_address_change),
                "expected": "ignore",
                "reason": reason,
            }
        ],
    )
