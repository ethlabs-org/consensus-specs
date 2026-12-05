from eth_consensus_specs.test.context import spec_state_test, with_config_overrides, with_phases
from eth_consensus_specs.test.helpers.attestations import (
    get_valid_attestation,
    to_single_attestation,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store_and_block
from eth_consensus_specs.test.helpers.gossip import (
    get_filename,
    get_seen,
    run_validate_gossip,
    wrap_genesis_block,
)
from eth_consensus_specs.test.helpers.state import next_slot


def run_single_attestation_from(spec, state, position, holder_position):
    """
    Validate the attestation of the member at ``position`` in the first
    committee of slot 1, when every seat is held by the member at
    ``holder_position``.
    """
    committee = spec.get_beacon_committee(state, spec.Slot(1), spec.CommitteeIndex(0))
    seats = spec.DynastySeats(data=[committee[holder_position]] * spec.config.DYNASTY_SEAT_COUNT)
    for i in range(spec.DYNASTY_SEATS_WINDOW_LENGTH):
        state.dynasty_seats[i] = seats
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_attestation"
    yield "state", anchor_state

    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]
    next_slot(spec, state)
    attestation = get_valid_attestation(
        spec, state, signed=False, beacon_block_root=anchor_block.hash_tree_root()
    )
    single = to_single_attestation(spec, state, attestation, attester_index=committee[position])
    yield get_filename(single), single

    committees_per_slot = spec.get_committee_count_per_slot(state, single.data.target.epoch)
    subnet_id = spec.compute_subnet_for_attestation(
        committees_per_slot, single.data.slot, single.committee_index
    )
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, single.data.slot) + 500
    result, reason = run_validate_gossip(
        spec,
        seen=get_seen(spec),
        store=store,
        attestation=single,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses={},
    )
    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(single),
                "expected": result,
                "reason": reason,
            }
        ],
    )
    return result, reason


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"HEAD_VOTE_SUBSET_DIVISOR": 4})
def test_gossip_beacon_attestation__reject_outside_voting_committee(spec, state):
    result, reason = yield from run_single_attestation_from(spec, state, 1, 2)
    assert result == "reject"
    assert reason == "attester is not in the voting committee"


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"HEAD_VOTE_SUBSET_DIVISOR": 4})
def test_gossip_beacon_attestation__valid_finality_voter(spec, state):
    result, _ = yield from run_single_attestation_from(spec, state, 1, 1)
    assert result == "valid"


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"HEAD_VOTE_SUBSET_DIVISOR": 4})
def test_gossip_beacon_attestation__valid_head_voter(spec, state):
    result, _ = yield from run_single_attestation_from(spec, state, 0, 2)
    assert result == "valid"
