"""Fork choice, gossip and import across the EIP-8453 fork, from a real PQ store."""

from dataclasses import fields
from importlib import import_module
from typing import get_origin

import pytest

from eth_consensus_specs.test import context
from eth_consensus_specs.test.helpers.block import (
    build_empty_block,
    build_empty_block_for_next_slot,
    sign_block,
)
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store_and_block
from eth_consensus_specs.test.helpers.genesis import create_genesis_state
from eth_consensus_specs.test.helpers.keys import get_vrf_proof, privkeys
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block

FORK_EPOCH = 1

pytestmark = pytest.mark.usefixtures("fake_xmss")


PRE_FORKS = ("ALTAIR", "BELLATRIX", "CAPELLA", "DENEB", "ELECTRA", "FULU", "GLOAS", "EIP8483", "PQ")


def activate_pre_forks_at_genesis(spec, monkeypatch, **overrides):
    epochs = {f"{fork}_FORK_EPOCH": spec.GENESIS_EPOCH for fork in PRE_FORKS}
    monkeypatch.setattr(spec, "config", spec.config._replace(**epochs, **overrides))


@pytest.fixture
def pq(monkeypatch):
    pq = import_module(f"eth_consensus_specs.pq.{context.DEFAULT_TEST_PRESET}")
    activate_pre_forks_at_genesis(pq, monkeypatch)
    return pq


@pytest.fixture
def spec(preset, monkeypatch):
    spec = import_module(f"eth_consensus_specs.eip8453.{context.DEFAULT_TEST_PRESET}")
    activate_pre_forks_at_genesis(spec, monkeypatch, EIP8453_FORK_EPOCH=spec.Epoch(FORK_EPOCH))
    return spec


def slot_time(spec, slot):
    return spec.compute_time_at_slot_ms(spec.Uint64(0), spec.Slot(slot))


@pytest.fixture
def chain(spec, pq):
    """
    A real PQ store with blocks at slots 1 (imported) and 2 (held back), at
    the fork slot, converted with ``upgrade_store_to_eip8453``.
    """
    genesis_state = create_genesis_state(
        pq, [pq.MAX_EFFECTIVE_BALANCE] * 64, pq.MAX_EFFECTIVE_BALANCE
    )
    pq_store, genesis_block = get_genesis_forkchoice_store_and_block(pq, genesis_state)
    state = genesis_state.copy()
    signed_a = state_transition_and_sign_block(
        pq, state, build_empty_block_for_next_slot(pq, state)
    )
    block_b = build_empty_block_for_next_slot(pq, state)
    signed_b = state_transition_and_sign_block(pq, state, block_b)
    pq.on_tick(pq_store, slot_time(pq, 1))
    pq.on_block(pq_store, signed_a)
    fork_slot = spec.compute_start_slot_at_epoch(spec.Epoch(FORK_EPOCH))
    pq.on_tick(pq_store, slot_time(pq, fork_slot))
    store = spec.upgrade_store_to_eip8453(pq_store)
    return store, pq_store, genesis_block, signed_a, signed_b, fork_slot


def make_seen(spec):
    return spec.Seen(
        **{field.name: (get_origin(field.type) or field.type)() for field in fields(spec.Seen)}
    )


def post_fork_block(spec, store, parent_root, slot):
    upgraded = spec.get_block_state(store, parent_root)
    block = build_empty_block(spec, upgraded, slot)
    assert block.parent_root == parent_root
    post = upgraded.copy()
    if post.slot < slot:
        spec.process_slots(post, slot)
    spec.process_block(post, block)
    block.state_root = post.hash_tree_root()
    return sign_block(spec, upgraded, block, proposer_index=block.proposer_index)


def assert_viable_with_anchor_head(spec, store, root):
    # The new block is in the FG frame; with no head votes yet, the AC head
    # stays at the activation anchor
    frame = spec.get_fg_frame(store)
    assert any(node.root == root for node in frame.tree)
    assert spec.get_head(store).root == store.finalized_checkpoint.root


def test_store_conversion_anchors_at_casper_finality(spec, chain):
    store, pq_store, genesis_block, signed_a, _, fork_slot = chain
    anchor = spec.HeightCheckpoint(height=0, root=pq_store.finalized_checkpoint.root)
    assert anchor.root == genesis_block.hash_tree_root()
    assert store.finalized_checkpoint == anchor
    assert store.justified_checkpoint == anchor
    assert store.max_height == 1
    # The head is not finalized. AC seats need an EIP8453 state, so import the
    # first post-fork block before asking for the head.
    a_root = signed_a.message.hash_tree_root()
    assert a_root != store.finalized_checkpoint.root
    spec.on_block(store, post_fork_block(spec, store, a_root, fork_slot))
    assert spec.get_head(store).root == anchor.root
    upgraded = spec.get_block_state(store, a_root)
    assert upgraded.target_checkpoint == spec.HeightCheckpoint(height=1, root=a_root)
    assert upgraded.finalized_checkpoint.height == anchor.height


def test_finality_advances_at_the_same_fork_anchor_root(spec, chain):
    store, _, _, _, _, _ = chain
    anchor = store.finalized_checkpoint
    assert anchor.height == 0
    state = spec.get_block_state(store, anchor.root)
    checkpoint = spec.HeightCheckpoint(height=1, root=anchor.root)
    assert state.target_checkpoint == checkpoint
    state.justified_checkpoint = checkpoint
    state.finalized_checkpoint = checkpoint

    spec.update_finality(store, state)

    assert store.finalized_checkpoint == checkpoint


def test_historical_head_with_no_eligible_ac_weight(spec, pq):
    state = create_genesis_state(pq, [pq.MAX_EFFECTIVE_BALANCE] * 64, pq.MAX_EFFECTIVE_BALANCE)
    # Nobody is active at the fork, but PQ can still compute its committee
    # and proposer lookahead for the epoch after the fork.
    for index, validator in enumerate(state.validators):
        if index < len(state.validators) // 2:
            validator.exit_epoch = pq.Epoch(FORK_EPOCH)
        else:
            validator.activation_epoch = pq.Epoch(FORK_EPOCH + 1)
    pre_store, anchor = get_genesis_forkchoice_store_and_block(pq, state)
    slot = spec.compute_start_slot_at_epoch(spec.Epoch(FORK_EPOCH))
    pq.on_tick(pre_store, slot_time(pq, slot))
    store = spec.upgrade_store_to_eip8453(pre_store)
    upgraded = spec.get_block_state(store, anchor.hash_tree_root())

    index = spec.ValidatorIndex(0)
    proof = spec.VRFProof(data=get_vrf_proof(index, slot))
    assert not any(upgraded.ac_snapshots[0].weights)
    assert spec.is_valid_vrf_proof(upgraded, index, slot, proof)
    assert spec.get_head_vote_seat_count(upgraded, slot, index, proof) == 0


def test_first_post_fork_block_import(spec, chain):
    store, _, _, signed_a, _, fork_slot = chain
    a_root = signed_a.message.hash_tree_root()
    signed_c = post_fork_block(spec, store, a_root, fork_slot)
    spec.on_block(store, signed_c)
    c_root = signed_c.message.hash_tree_root()
    c_state = store.block_states[c_root]
    assert spec.get_ac_snapshots_and_dynasty(store) == (c_state.ac_snapshots, 0)
    assert store.block_states[c_root].target_checkpoint == spec.HeightCheckpoint(
        height=1, root=a_root
    )
    assert_viable_with_anchor_head(spec, store, c_root)


@pytest.mark.parametrize("missed_slots", [0, 4])
def test_anchor_start_performs_current_slot_duties(spec, chain, missed_slots):
    store, _, _, signed_a, _, fork_slot = chain
    signed_anchor = post_fork_block(spec, store, signed_a.message.hash_tree_root(), fork_slot)
    spec.on_block(store, signed_anchor)
    anchor = signed_anchor.message
    root = anchor.hash_tree_root()
    state = store.block_states[root].copy()
    # Anchor at a height-entry block, whose target root is filled by process_slot.
    spec.advance_height(state)
    anchor = anchor.copy()
    anchor.state_root = state.hash_tree_root()
    root = anchor.hash_tree_root()
    fresh = spec.get_forkchoice_store(state, anchor)
    checkpoint = spec.HeightCheckpoint(height=state.target_checkpoint.height, root=root)
    assert fresh.justified_checkpoint == checkpoint
    assert fresh.finalized_checkpoint == checkpoint
    assert fresh.time_ms == slot_time(spec, state.slot)
    assert fresh.block_receipt_times == {root: fresh.time_ms}
    # Catch up directly to the wall-clock slot, without replaying old duties.
    current_slot = fork_slot + 1 + missed_slots
    spec.on_tick(fresh, slot_time(spec, current_slot))
    assert fresh.prepared_head_vote is None
    assert not fresh.saved_confirmations
    assert not fresh.locks
    head, declarations, bits, ptc_declarations = spec.get_ac_proposal(fresh)
    assert head == spec.ForkChoiceNode(root=root, payload_status=spec.PAYLOAD_STATUS_EMPTY)
    assert not declarations
    assert not bits
    assert not ptc_declarations
    child = post_fork_block(spec, fresh, head.root, current_slot)
    assert child.message.slot > anchor.slot
    assert child.message.parent_root == root
    spec.on_block(fresh, child)
    spec.on_tick(fresh, slot_time(spec, current_slot) + spec.get_head_vote_due_ms())
    prepared = spec.get_ac_vote_head(fresh)
    assert prepared == spec.ForkChoiceNode(
        root=child.message.hash_tree_root(), payload_status=spec.PAYLOAD_STATUS_PENDING
    )
    assert fresh.prepared_head_vote == (current_slot, prepared)
    assert not fresh.saved_confirmations
    assert fresh.time_ms == slot_time(spec, current_slot) + spec.get_head_vote_due_ms()


def test_late_pre_fork_parent_is_imported_with_pq_rules(spec, pq, chain):
    store, _, _, _, signed_b, fork_slot = chain
    b_root = signed_b.message.hash_tree_root()
    spec.on_block(store, signed_b)
    assert isinstance(store.block_states[b_root], pq.BeaconState)
    # PQ blocks carry no PTC votes
    assert not store.ptc_ballots
    signed_c = post_fork_block(spec, store, b_root, fork_slot)
    spec.on_block(store, signed_c)
    c_root = signed_c.message.hash_tree_root()
    assert store.block_states[c_root].target_checkpoint == spec.HeightCheckpoint(
        height=1, root=b_root
    )
    assert_viable_with_anchor_head(spec, store, c_root)


def test_pre_fork_ptc_votes_are_not_counted(spec, pq, chain):
    _, pq_store, _, signed_a, _, _ = chain
    a_root = signed_a.message.hash_tree_root()
    # The PQ store holds a timely PTC majority for the block before the fork
    pq_store.payload_timeliness_vote[a_root] = [True] * pq.PTC_SIZE
    pq_store.payload_data_availability_vote[a_root] = [True] * pq.PTC_SIZE
    store = spec.upgrade_store_to_eip8453(pq_store)
    assert not store.ptc_ballots
    assert not hasattr(store, "payload_timeliness_vote")
    # Nor is a PTC vote for a block before the fork from the wire
    ptc = pq.get_ptc(store.block_states[a_root], pq.Slot(1))
    message = spec.PayloadAttestationMessage(
        validator_index=ptc[0],
        data=spec.PayloadAttestationData(
            beacon_block_root=a_root, slot=spec.Slot(1), payload_present=True
        ),
    )
    with pytest.raises(AssertionError):
        spec.on_payload_attestation_message(store, message)
    assert not store.ptc_ballots


def test_block_schema_follows_the_fork_slot(spec, pq, chain):
    store, _, _, signed_a, signed_b, fork_slot = chain
    a_root = signed_a.message.hash_tree_root()
    # A valid PQ block at the fork slot
    pq_state = store.block_states[a_root].copy()
    pq_at_fork = state_transition_and_sign_block(
        pq, pq_state, build_empty_block(pq, pq_state, fork_slot)
    )
    with pytest.raises(AssertionError):
        spec.on_block(store, pq_at_fork)
    assert pq_at_fork.message.hash_tree_root() not in store.blocks
    # An EIP-8453 block before the fork
    eip8453_before_fork = post_fork_block(spec, store, a_root, fork_slot)
    eip8453_before_fork.message.slot = fork_slot - 1
    with pytest.raises(AssertionError):
        spec.on_block(store, eip8453_before_fork)
    assert eip8453_before_fork.message.hash_tree_root() not in store.blocks
    # Each schema at its own slot is imported
    spec.on_block(store, signed_b)
    signed_c = post_fork_block(spec, store, a_root, fork_slot)
    spec.on_block(store, signed_c)
    assert signed_b.message.hash_tree_root() in store.blocks
    assert signed_c.message.hash_tree_root() in store.blocks


def test_first_post_fork_block_passes_gossip_from_genesis_finality(spec, chain):
    store, _, genesis_block, signed_a, _, fork_slot = chain
    # Casper has not finalized past genesis, so the state's finalized root is
    # the zero root
    a_root = signed_a.message.hash_tree_root()
    assert spec.get_block_state(store, a_root).finalized_checkpoint.root == spec.Root()
    # AC seats need an EIP8453 state; import a crossing block on another branch
    genesis_root = genesis_block.hash_tree_root()
    spec.on_block(store, post_fork_block(spec, store, genesis_root, fork_slot))
    signed_c = post_fork_block(spec, store, a_root, fork_slot)
    spec.validate_beacon_block_gossip(make_seen(spec), store, signed_c, store.time_ms)


def test_pre_fork_block_is_ignored_on_gossip(spec, chain):
    store, _, _, signed_a, _, fork_slot = chain
    signed = post_fork_block(spec, store, signed_a.message.hash_tree_root(), fork_slot)
    signed.message.slot = fork_slot - 1
    with pytest.raises(spec.GossipIgnore, match="before the eip8453 fork"):
        spec.validate_beacon_block_gossip(make_seen(spec), store, signed, store.time_ms)


def test_head_vote_with_pq_head(spec, chain):
    store, _, _, signed_a, _, fork_slot = chain
    a_root = signed_a.message.hash_tree_root()
    upgraded = spec.get_block_state(store, a_root)
    # AC seats need an EIP8453 state; the first post-fork block crosses from a
    signed_c = post_fork_block(spec, store, a_root, fork_slot)
    spec.on_block(store, signed_c)
    c_state = store.block_states[signed_c.message.hash_tree_root()]
    validator, opening = next(
        (index, proof)
        for index in range(len(c_state.validators))
        if spec.get_head_vote_seat_count(
            c_state,
            fork_slot,
            spec.ValidatorIndex(index),
            proof := spec.VRFProof(data=get_vrf_proof(index, fork_slot)),
        )
    )
    data = spec.HeadVoteData(
        slot=fork_slot, beacon_block_root=a_root, payload_status=spec.PAYLOAD_STATUS_EMPTY
    )
    message = spec.HeadVoteMessage(
        validator_index=validator,
        data=data,
        signature=spec.get_head_vote_signature(upgraded, data, privkeys[validator]),
        proof=opening,
    )
    # The voted pre-fork head is read through its EIP-8453 upgrade.
    spec.validate_head_vote_gossip(make_seen(spec), store, message, store.time_ms, {})


def test_upgraded_state_follows_config_and_is_not_shared(spec, monkeypatch, chain):
    store, _, _, signed_a, _, _ = chain
    pq_state = store.block_states[signed_a.message.hash_tree_root()]
    upgraded = spec.get_upgraded_state(pq_state)
    assert upgraded.fork.epoch == FORK_EPOCH
    # A change to the returned state does not reach later calls
    upgraded.slot += 1
    assert spec.get_upgraded_state(pq_state).slot == spec.compute_start_slot_at_epoch(FORK_EPOCH)
    # Another fork epoch gives another upgraded state
    activate_pre_forks_at_genesis(spec, monkeypatch, EIP8453_FORK_EPOCH=spec.Epoch(2))
    later = spec.get_upgraded_state(pq_state)
    assert later.fork.epoch == 2
    assert later.slot == spec.compute_start_slot_at_epoch(2)


def test_upgraded_state_follows_pq_config(spec, pq, monkeypatch, chain):
    store, _, _, signed_a, _, _ = chain
    pq_state = store.block_states[signed_a.message.hash_tree_root()]
    assert spec.get_upgraded_state(pq_state).validators[0].exit_epoch == spec.FAR_FUTURE_EPOCH
    # With the ejection threshold at the full balance, the epoch transition the
    # upgrade replays ejects every validator
    activate_pre_forks_at_genesis(pq, monkeypatch, EJECTION_BALANCE=pq.MAX_EFFECTIVE_BALANCE)
    assert spec.get_upgraded_state(pq_state).validators[0].exit_epoch != spec.FAR_FUTURE_EPOCH
