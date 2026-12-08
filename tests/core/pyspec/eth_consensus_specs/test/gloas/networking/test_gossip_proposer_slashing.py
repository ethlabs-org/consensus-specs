from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    with_gloas_and_later,
)
from eth_consensus_specs.test.helpers.gossip import (
    get_filename,
    get_optional_time,
    get_seen,
    get_store_from_state,
    run_validate_gossip,
)
from eth_consensus_specs.test.helpers.proposer_slashings import (
    get_valid_proposer_slashing,
)


def _time(spec, store):
    return get_optional_time(spec, "validate_proposer_slashing_gossip", store.time_ms)


def _run_proposer_slashing_gossip_in_epoch(spec, state, epoch, expected):
    yield "topic", "meta", "proposer_slashing"
    state.slot = spec.compute_start_slot_at_epoch(epoch)
    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    assert spec.get_current_store_epoch(store) == epoch
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    proposer_slashing = get_valid_proposer_slashing(spec, state, signed_1=True, signed_2=True)
    yield get_filename(proposer_slashing), proposer_slashing

    result, reason = run_validate_gossip(
        spec,
        seen=get_seen(spec),
        store=store,
        proposer_slashing=proposer_slashing,
        **_time(spec, store),
    )
    assert result == expected
    message = {**_time(spec, store), "message": get_filename(proposer_slashing), "expected": result}
    if reason is not None:
        assert reason == "slashing exceeds the slashing limit"
        message["reason"] = reason

    yield "messages", "meta", [message]


@with_gloas_and_later
@spec_configured_state_test(
    {"SLASHING_LIMIT_EPOCH": 2, "SLASHING_BALANCE_LIMIT": 16 * 10**9}, activate_at_genesis=True
)
def test_gossip_proposer_slashing__valid_before_slashing_limit(spec, state):
    """
    A proposer slashing over the limit is valid in the epoch before
    ``SLASHING_LIMIT_EPOCH``.
    """
    yield from _run_proposer_slashing_gossip_in_epoch(spec, state, 1, "valid")


@with_gloas_and_later
@spec_configured_state_test(
    {"SLASHING_LIMIT_EPOCH": 2, "SLASHING_BALANCE_LIMIT": 16 * 10**9}, activate_at_genesis=True
)
def test_gossip_proposer_slashing__ignore_over_slashing_limit(spec, state):
    """
    From ``SLASHING_LIMIT_EPOCH``, a proposer slashing that would slash more than
    the limit is ignored.
    """
    yield from _run_proposer_slashing_gossip_in_epoch(spec, state, 2, "ignore")


@with_gloas_and_later
@spec_configured_state_test({"SLASHING_LIMIT_EPOCH": 2}, activate_at_genesis=True)
def test_gossip_proposer_slashing__valid_within_slashing_limit(spec, state):
    """
    From ``SLASHING_LIMIT_EPOCH``, a proposer slashing within the limit is valid.
    """
    yield from _run_proposer_slashing_gossip_in_epoch(spec, state, 2, "valid")
