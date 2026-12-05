from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    with_gloas_and_later,
)
from eth_consensus_specs.test.helpers.gossip import (
    get_filename,
    get_seen,
    get_store_from_state,
    run_validate_gossip,
)
from eth_consensus_specs.test.helpers.voluntary_exits import prepare_signed_exits


@with_gloas_and_later
@spec_configured_state_test({"VOLUNTARY_EXITS_OFF_EPOCH": 0}, activate_at_genesis=True)
def test_gossip_voluntary_exit__ignore_voluntary_exits_off(spec, state):
    """
    A valid voluntary exit is ignored once voluntary exits are off.
    """
    yield "topic", "meta", "voluntary_exit"

    # Advance state past SHARD_COMMITTEE_PERIOD
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)

    signed_exit = prepare_signed_exits(spec, state, [spec.ValidatorIndex(0)])[0]
    yield get_filename(signed_exit), signed_exit

    result, reason = run_validate_gossip(
        spec,
        seen=get_seen(spec),
        store=store,
        signed_voluntary_exit=signed_exit,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "voluntary exits are off"

    yield (
        "messages",
        "meta",
        [
            {
                "current_time_ms": int(current_time_ms),
                "message": get_filename(signed_exit),
                "expected": "ignore",
                "reason": reason,
            }
        ],
    )
