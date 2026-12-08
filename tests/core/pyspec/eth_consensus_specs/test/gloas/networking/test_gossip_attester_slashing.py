from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    with_gloas_and_later,
)
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_valid_attester_slashing,
)
from eth_consensus_specs.test.helpers.gossip import (
    get_filename,
    get_optional_time,
    get_seen,
    get_store_from_state,
    run_validate_gossip,
)


def _time(spec, store):
    return get_optional_time(spec, "validate_attester_slashing_gossip", store.time_ms)


def _run_attester_slashing_gossip(spec, state, expected):
    yield "topic", "meta", "attester_slashing"
    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    yield get_filename(attester_slashing), attester_slashing

    result, reason = run_validate_gossip(
        spec,
        seen=get_seen(spec),
        store=store,
        attester_slashing=attester_slashing,
        **_time(spec, store),
    )
    assert result == expected
    message = {**_time(spec, store), "message": get_filename(attester_slashing), "expected": result}
    if reason is not None:
        assert reason == "slashing exceeds the slashing limit"
        message["reason"] = reason

    yield "messages", "meta", [message]


@with_gloas_and_later
@spec_configured_state_test(
    {"SLASHING_LIMIT_EPOCH": 0, "SLASHING_BALANCE_LIMIT": 32 * 10**9}, activate_at_genesis=True
)
def test_gossip_attester_slashing__ignore_over_slashing_limit(spec, state):
    """
    Once the slashing limit applies, an attester slashing whose intersection
    holds more than the limit is ignored: no block can include it.
    """
    yield from _run_attester_slashing_gossip(spec, state, "ignore")


@with_gloas_and_later
@spec_configured_state_test({"SLASHING_LIMIT_EPOCH": 0}, activate_at_genesis=True)
def test_gossip_attester_slashing__valid_within_slashing_limit(spec, state):
    """
    Once the slashing limit applies, an attester slashing within it is valid.
    """
    yield from _run_attester_slashing_gossip(spec, state, "valid")
