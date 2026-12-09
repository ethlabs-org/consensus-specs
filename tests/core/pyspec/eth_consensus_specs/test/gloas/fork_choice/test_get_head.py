import random

from eth_consensus_specs.test.context import (
    default_activation_threshold,
    single_phase,
    spec_configured_state_test,
    spec_test,
    with_custom_state,
    with_gloas_and_later,
    with_matching_spec_config,
)
from eth_consensus_specs.test.helpers.attestations import get_valid_attestation
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_valid_attester_slashing_by_indices,
)
from eth_consensus_specs.test.helpers.block import (
    apply_empty_block,
    build_empty_block_for_next_slot,
)
from eth_consensus_specs.test.helpers.fork_choice import (
    add_attestation,
    add_attester_slashing,
    add_block,
    add_payload_vote_checks,
    check_head_against_root,
    get_anchor_root,
    get_genesis_forkchoice_store_and_block,
    on_tick_and_append_step,
    output_head_check,
)
from eth_consensus_specs.test.helpers.payload_attestation import (
    ptc_size_balances,
    setup_verified_parent_with_distinct_ptc,
    vote_via_child_block,
)
from eth_consensus_specs.test.helpers.state import (
    next_slots,
    state_transition_and_sign_block,
)


@with_gloas_and_later
@spec_test
@with_custom_state(balances_fn=ptc_size_balances, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
def test_get_head_full_payload_tiebreak(spec, state):
    """
    Test that get_head picks the FULL variant of a previous slot payload decision
    when should_extend_payload is true.
    """
    store, block_root, block_state, test_steps = yield from setup_verified_parent_with_distinct_ptc(
        spec, state
    )

    yield from vote_via_child_block(
        spec,
        store,
        block_root,
        block_state,
        positions=range(spec.PTC_SIZE // spec.PAYLOAD_TIMELY_THRESHOLD_DENOMINATOR + 1),
        test_steps=test_steps,
        payload_present=True,
        blob_data_available=True,
    )

    # PTC voted timely and available, so the tiebreaker must rank FULL above EMPTY
    assert spec.should_extend_payload(store, block_root)

    full_node = spec.ForkChoiceNode(root=block_root, payload_status=spec.PAYLOAD_STATUS_FULL)
    empty_node = spec.ForkChoiceNode(root=block_root, payload_status=spec.PAYLOAD_STATUS_EMPTY)

    full_rank = spec.get_payload_status_tiebreaker(store, full_node)
    empty_rank = spec.get_payload_status_tiebreaker(store, empty_node)
    assert full_rank > empty_rank

    # get_head stops at the parent FULL node
    head = spec.get_head(store)
    assert head.root == block_root
    assert head.payload_status == spec.PAYLOAD_STATUS_FULL

    add_payload_vote_checks(store, block_root, test_steps)
    output_head_check(spec, store, test_steps)
    yield "steps", test_steps


@with_gloas_and_later
@spec_test
@with_custom_state(balances_fn=ptc_size_balances, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
def test_get_head_empty_payload_tiebreak(spec, state):
    """
    Test that get_head picks the EMPTY variant of a previous slot payload decision
    when should_extend_payload is false.
    """
    store, block_root, block_state, test_steps = yield from setup_verified_parent_with_distinct_ptc(
        spec, state
    )

    child_root = yield from vote_via_child_block(
        spec,
        store,
        block_root,
        block_state,
        positions=range(spec.PTC_SIZE // spec.PAYLOAD_TIMELY_THRESHOLD_DENOMINATOR + 1),
        test_steps=test_steps,
        payload_present=False,
        blob_data_available=True,
    )

    # PTC voted untimely, so the tiebreaker must rank EMPTY above FULL
    assert not spec.should_extend_payload(store, block_root)

    full_node = spec.ForkChoiceNode(root=block_root, payload_status=spec.PAYLOAD_STATUS_FULL)
    empty_node = spec.ForkChoiceNode(root=block_root, payload_status=spec.PAYLOAD_STATUS_EMPTY)

    full_rank = spec.get_payload_status_tiebreaker(store, full_node)
    empty_rank = spec.get_payload_status_tiebreaker(store, empty_node)
    assert empty_rank > full_rank

    # get_head walks past parent EMPTY to the slot-2 child
    head = spec.get_head(store)
    assert head.root == child_root
    assert head.payload_status == spec.PAYLOAD_STATUS_EMPTY

    add_payload_vote_checks(store, block_root, test_steps)
    output_head_check(spec, store, test_steps)
    yield "steps", test_steps


def _run_attestation_then_attester_slashing(spec, state, test_steps):
    """
    Build two competing blocks, an attestation that makes ``block_1`` the head,
    and an attester slashing of every attester of that attestation. Process
    the blocks and the attestation, then the slashing. Return the store and the
    roots of both blocks.
    """
    genesis_state = state.copy()
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    check_head_against_root(spec, store, get_anchor_root(spec, state))

    # Block that is the head while the attestation counts
    state_1 = genesis_state.copy()
    next_slots(spec, state_1, 2)
    block_1 = build_empty_block_for_next_slot(spec, state_1)
    signed_block_1 = state_transition_and_sign_block(spec, state_1, block_1)

    # Equivocating attestations by the same committee
    state_eqv = state_1.copy()
    block_eqv = apply_empty_block(spec, state_eqv, state_eqv.slot + 1)
    attestation_eqv = get_valid_attestation(spec, state_eqv, slot=block_eqv.slot, signed=True)
    next_slots(spec, state_1, 1)
    attestation = get_valid_attestation(spec, state_1, slot=block_eqv.slot, signed=True)
    assert spec.is_slashable_attestation_data(attestation.data, attestation_eqv.data)
    attester_slashing = spec.AttesterSlashing(
        attestation_1=spec.get_indexed_attestation(state_1, attestation),
        attestation_2=spec.get_indexed_attestation(state_eqv, attestation_eqv),
    )

    # Block that is the head when the attestation does not count
    state_2 = genesis_state.copy()
    next_slots(spec, state_2, 3)
    block_2 = build_empty_block_for_next_slot(spec, state_2)
    signed_block_2 = state_transition_and_sign_block(spec, state_2.copy(), block_2)
    rng = random.Random(1001)
    while spec.hash_tree_root(block_1) >= spec.hash_tree_root(block_2):
        block_2.body.graffiti = spec.Bytes32(f"{rng.getrandbits(8 * 32):064x}")
        signed_block_2 = state_transition_and_sign_block(spec, state_2.copy(), block_2)
    block_1_root = spec.hash_tree_root(block_1)
    block_2_root = spec.hash_tree_root(block_2)

    time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, block_eqv.slot + 2)
    on_tick_and_append_step(spec, store, time_ms, test_steps)
    yield from add_block(spec, store, signed_block_1, test_steps)
    yield from add_block(spec, store, signed_block_2, test_steps)
    check_head_against_root(spec, store, block_2_root)
    yield from add_attestation(spec, store, attestation, test_steps)
    check_head_against_root(spec, store, block_1_root)

    yield from add_attester_slashing(spec, store, attester_slashing, test_steps)
    return store, block_1_root, block_2_root


@with_gloas_and_later
@spec_configured_state_test(
    {"SLASHING_LIMIT_EPOCH": 0, "SLASHING_BALANCE_LIMIT": 32 * 10**9}, activate_at_genesis=True
)
def test_attester_slashing_over_limit_ignored(spec, state):
    """
    Once the slashing limit applies, an attester slashing over the limit does
    not remove the weight of the validators it names, so the head does not
    change.
    """
    test_steps = []
    store, block_1_root, _ = yield from _run_attestation_then_attester_slashing(
        spec, state, test_steps
    )

    assert len(store.equivocating_indices) == 0
    check_head_against_root(spec, store, block_1_root)
    output_head_check(spec, store, test_steps)
    yield "steps", test_steps


@with_gloas_and_later
@spec_configured_state_test({"SLASHING_LIMIT_EPOCH": 0}, activate_at_genesis=True)
def test_attester_slashing_within_limit_applied(spec, state):
    """
    Once the slashing limit applies, an attester slashing within the limit still
    removes the weight of the validators it names.
    """
    test_steps = []
    store, _, block_2_root = yield from _run_attestation_then_attester_slashing(
        spec, state, test_steps
    )

    justified_state = store.block_states[store.justified_checkpoint.root]
    assert (
        sum(justified_state.validators[i].effective_balance for i in store.equivocating_indices)
        <= spec.config.SLASHING_BALANCE_LIMIT
    )
    assert len(store.equivocating_indices) > 0
    check_head_against_root(spec, store, block_2_root)
    output_head_check(spec, store, test_steps)
    yield "steps", test_steps


@with_gloas_and_later
@spec_configured_state_test({"SLASHING_LIMIT_EPOCH": 1}, activate_at_genesis=True)
def test_equivocations_cleared_at_slashing_limit_epoch(spec, state):
    """
    An attester slashing received before ``SLASHING_LIMIT_EPOCH`` removes the
    weight of its validators until the limit applies, then their latest votes
    count again.
    """
    test_steps = []
    store, block_1_root, block_2_root = yield from _run_attestation_then_attester_slashing(
        spec, state, test_steps
    )

    # Before the limit applies, the slashing discards the attesters' votes
    assert len(store.equivocating_indices) > 0
    check_head_against_root(spec, store, block_2_root)
    output_head_check(spec, store, test_steps)

    # At the first slot of the limit epoch, the equivocating indices are dropped
    switch_slot = spec.compute_start_slot_at_epoch(spec.config.SLASHING_LIMIT_EPOCH)
    time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, switch_slot)
    on_tick_and_append_step(spec, store, time_ms, test_steps)

    assert len(store.equivocating_indices) == 0
    check_head_against_root(spec, store, block_1_root)
    output_head_check(spec, store, test_steps)
    yield "steps", test_steps


@with_gloas_and_later
@spec_configured_state_test(
    {"SLASHING_LIMIT_EPOCH": 0, "SLASHING_BALANCE_LIMIT": 32 * 10**9}, activate_at_genesis=True
)
def test_equivocating_balance_limited_per_epoch(spec, state):
    """
    Once the slashing limit applies, fork choice adds at most the limit of
    equivocating balance per epoch: a second attester slashing within the limit
    is ignored in the same epoch and applied in the next.
    """
    test_steps = []
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    on_tick_and_append_step(spec, store, store.time_ms + 1, test_steps)

    slashing_1 = get_valid_attester_slashing_by_indices(
        spec, state, [0], signed_1=True, signed_2=True
    )
    slashing_2 = get_valid_attester_slashing_by_indices(
        spec, state, [1], signed_1=True, signed_2=True
    )

    yield from add_attester_slashing(spec, store, slashing_1, test_steps)
    assert store.equivocating_indices == {0}
    yield from add_attester_slashing(spec, store, slashing_2, test_steps)
    assert store.equivocating_indices == {0}

    next_epoch_slot = spec.compute_start_slot_at_epoch(spec.Epoch(1))
    time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, next_epoch_slot)
    on_tick_and_append_step(spec, store, time_ms, test_steps)
    yield from add_attester_slashing(spec, store, slashing_2, test_steps)
    assert store.equivocating_indices == {0, 1}

    yield "steps", test_steps
