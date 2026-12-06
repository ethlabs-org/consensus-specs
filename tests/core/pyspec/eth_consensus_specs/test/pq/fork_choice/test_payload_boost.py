from eth_consensus_specs.test.context import (
    default_activation_threshold,
    single_phase,
    spec_test,
    with_custom_state,
    with_matching_spec_config,
    with_phases,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.fork_choice import (
    add_block,
    add_payload_attestation_message,
    add_payload_vote_checks,
    on_tick_and_append_step,
    output_head_check,
    tick_and_add_block,
)
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.payload_attestation import (
    get_ptc_size,
    ptc_size_balances,
    setup_verified_parent_with_distinct_ptc,
)
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block


def send_votes(spec, store, block_root, block_state, positions, test_steps, *, payload_present):
    for position in positions:
        data = spec.PayloadAttestationData(
            beacon_block_root=block_root,
            slot=block_state.slot,
            payload_present=payload_present,
            blob_data_available=True,
        )
        ptc_message = spec.PayloadAttestationMessage(
            validator_index=spec.ValidatorIndex(position), data=data
        )
        ptc_message.signature = spec.get_payload_attestation_message_signature(
            block_state, ptc_message, privkeys[position]
        )
        yield from add_payload_attestation_message(spec, store, ptc_message, test_steps)


def build_empty_child(spec, block_state):
    """Build a block for the next slot that builds on the parent's empty payload."""
    child_state = block_state.copy()
    child = build_empty_block_for_next_slot(spec, child_state)
    return state_transition_and_sign_block(spec, child_state, child)


def setup_split_votes(spec, state, in_favor):
    """
    Return a store whose block at ``state.slot + 1`` has a verified payload and
    ``in_favor`` votes for it, with the rest of the committee voting against.
    """
    store, block_root, block_state, test_steps = yield from setup_verified_parent_with_distinct_ptc(
        spec, state
    )
    size = get_ptc_size(spec)
    yield from send_votes(
        spec, store, block_root, block_state, range(in_favor), test_steps, payload_present=True
    )
    yield from send_votes(
        spec,
        store,
        block_root,
        block_state,
        range(in_favor, size),
        test_steps,
        payload_present=False,
    )
    return store, block_root, block_state, test_steps


def get_boost(spec):
    return get_ptc_size(spec) * spec.config.PROPOSER_SCORE_BOOST // 100


@with_phases([PQ])
@spec_test
@with_custom_state(balances_fn=ptc_size_balances, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
def test_payload_boost_keeps_empty_proposer_against_thin_majority(spec, state):
    """
    A majority in favor of the payload that does not exceed the votes against
    by the boost does not overrule a timely proposer that built on empty.
    """
    size = get_ptc_size(spec)
    in_favor = size // 2 + 1
    assert 2 * in_favor - size <= get_boost(spec)
    store, block_root, block_state, test_steps = yield from setup_split_votes(spec, state, in_favor)
    assert spec.payload_timeliness(store, block_root, timely=True)

    signed_child = build_empty_child(spec, block_state)
    yield from tick_and_add_block(spec, store, signed_child, test_steps)
    child_root = signed_child.message.hash_tree_root()
    assert store.proposer_boost_root == child_root

    assert not spec.should_extend_payload(store, block_root)
    assert spec.get_head(store).root == child_root
    add_payload_vote_checks(store, block_root, test_steps)
    output_head_check(spec, store, test_steps)
    yield "steps", test_steps


@with_phases([PQ])
@spec_test
@with_custom_state(balances_fn=ptc_size_balances, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
def test_payload_boost_overruled_by_wide_majority(spec, state):
    """
    Votes in favor that exceed those against by more than the boost still
    overrule a timely proposer that built on empty.
    """
    size = get_ptc_size(spec)
    in_favor = size // 2 + get_boost(spec) // 2 + 1
    assert 2 * in_favor - size > get_boost(spec)
    store, block_root, block_state, test_steps = yield from setup_split_votes(spec, state, in_favor)

    signed_child = build_empty_child(spec, block_state)
    yield from tick_and_add_block(spec, store, signed_child, test_steps)
    assert store.proposer_boost_root == signed_child.message.hash_tree_root()

    assert spec.should_extend_payload(store, block_root)
    head = spec.get_head(store)
    assert head.root == block_root
    assert head.payload_status == spec.PAYLOAD_STATUS_FULL
    add_payload_vote_checks(store, block_root, test_steps)
    output_head_check(spec, store, test_steps)
    yield "steps", test_steps


@with_phases([PQ])
@spec_test
@with_custom_state(balances_fn=ptc_size_balances, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
def test_payload_boost_not_applied_for_late_proposer(spec, state):
    """
    A proposer block that arrives late gets no proposer boost, so a thin
    majority in favor still extends the payload.
    """
    size = get_ptc_size(spec)
    store, block_root, block_state, test_steps = yield from setup_split_votes(
        spec, state, size // 2 + 1
    )

    signed_child = build_empty_child(spec, block_state)
    slot_start_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, signed_child.message.slot)
    late_ms = slot_start_ms + spec.config.SLOT_DURATION_MS // 2
    on_tick_and_append_step(spec, store, late_ms, test_steps)
    yield from add_block(spec, store, signed_child, test_steps)
    assert store.proposer_boost_root == spec.Root()

    assert spec.should_extend_payload(store, block_root)
    add_payload_vote_checks(store, block_root, test_steps)
    output_head_check(spec, store, test_steps)
    yield "steps", test_steps
