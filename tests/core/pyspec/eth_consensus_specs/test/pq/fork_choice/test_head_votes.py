from eth_consensus_specs.test.context import spec_state_test, with_config_overrides, with_phases
from eth_consensus_specs.test.helpers.attestations import get_valid_attestation
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.fork_choice import (
    add_attestation,
    setup_one_block_store,
    tick_store_to_slot,
)


def seat_non_head_members(spec, state):
    """
    Give every seat to the members of the first committee of slot 1 that are
    not at a head vote position, and return them.
    """
    committee = spec.get_beacon_committee(state, spec.Slot(1), spec.CommitteeIndex(0))
    holders = [
        validator_index
        for position, validator_index in enumerate(committee)
        if not spec.is_head_vote_position(position)
    ]
    assert len(holders) > 0
    seats = spec.DynastySeats(
        data=[holders[i % len(holders)] for i in range(spec.config.DYNASTY_SEAT_COUNT)]
    )
    for i in range(spec.DYNASTY_SEATS_WINDOW_LENGTH):
        state.dynasty_seats[i] = seats
    return set(holders)


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"HEAD_VOTE_SUBSET_DIVISOR": 4})
def test_only_head_voters_update_latest_messages(spec, state):
    """
    An attestation from head voters and finality voters moves the latest
    messages of its head voters only.
    """
    finality_voters = seat_non_head_members(spec, state)
    store, block_root, block_state, _, test_steps = yield from setup_one_block_store(spec, state)

    attestation = get_valid_attestation(
        spec, block_state, slot=block_state.slot, beacon_block_root=block_root, signed=True
    )
    attesters = spec.get_attesting_indices(block_state, attestation)
    head_voters = spec.get_head_attesting_indices(block_state, attestation)
    assert len(head_voters) > 0
    assert attesters == head_voters | finality_voters

    tick_store_to_slot(spec, store, attestation.data.slot + 1, test_steps)
    yield from add_attestation(spec, store, attestation, test_steps)

    assert set(store.latest_messages.keys()) == head_voters
    yield "steps", test_steps


@with_phases([PQ])
@spec_state_test
@with_config_overrides({"HEAD_VOTE_SUBSET_DIVISOR": 4})
def test_finality_only_attestation_leaves_fork_choice(spec, state):
    finality_voters = seat_non_head_members(spec, state)
    store, block_root, block_state, _, test_steps = yield from setup_one_block_store(spec, state)

    attestation = get_valid_attestation(
        spec,
        block_state,
        slot=block_state.slot,
        beacon_block_root=block_root,
        filter_participant_set=lambda participants: participants & finality_voters,
        signed=True,
    )
    assert spec.get_attesting_indices(block_state, attestation) == finality_voters

    tick_store_to_slot(spec, store, attestation.data.slot + 1, test_steps)
    yield from add_attestation(spec, store, attestation, test_steps)

    assert len(store.latest_messages) == 0
    yield "steps", test_steps
