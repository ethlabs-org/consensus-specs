"""The EIP-8453 upgrade, and fork choice started from an anchor after the fork."""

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
from eth_consensus_specs.test.helpers.genesis import create_genesis_state
from eth_consensus_specs.test.helpers.keys import get_vrf_proof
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


def upgrade_at_fork(spec, pq, pq_state):
    pre = pq_state.copy()
    pq.process_slots(pre, spec.compute_start_slot_at_epoch(spec.Epoch(FORK_EPOCH)))
    return spec.upgrade_to_eip8453(pre)


def build_block(spec, state, slot, parent_root=None):
    """
    Return a signed block at ``slot`` on ``state`` and its post-state. A state
    at ``slot`` already, such as the upgraded state at the fork slot, is not
    advanced.
    """
    block = build_empty_block(spec, state, slot)
    if parent_root is not None:
        block.parent_root = parent_root
    post = state.copy()
    if post.slot < slot:
        spec.process_slots(post, slot)
    spec.process_block(post, block)
    block.state_root = post.hash_tree_root()
    return sign_block(spec, state, block, proposer_index=block.proposer_index), post


@pytest.fixture
def fork(spec, pq):
    """
    A PQ chain with a block at slot 1, upgraded at the fork slot.
    """
    pq_state = create_genesis_state(pq, [pq.MAX_EFFECTIVE_BALANCE] * 64, pq.MAX_EFFECTIVE_BALANCE)
    signed_a = state_transition_and_sign_block(
        pq, pq_state, build_empty_block_for_next_slot(pq, pq_state)
    )
    return pq_state, signed_a, upgrade_at_fork(spec, pq, pq_state)


@pytest.fixture
def anchor(spec, fork):
    """
    A fork choice store anchored at a block after the fork that enters a new
    height, as after checkpoint sync.
    """
    _, signed_a, upgraded = fork
    fork_slot = upgraded.slot
    signed_c, state = build_block(spec, upgraded, fork_slot, signed_a.message.hash_tree_root())
    # Anchor at a height-entry block, whose target root is filled by process_slot.
    spec.advance_height(state)
    block = signed_c.message.copy()
    block.state_root = state.hash_tree_root()
    return spec.get_forkchoice_store(state, block), block, state


def make_seen(spec):
    return spec.Seen(
        **{field.name: (get_origin(field.type) or field.type)() for field in fields(spec.Seen)}
    )


def test_upgrade_starts_finality_at_casper_finality(spec, fork):
    pq_state, signed_a, upgraded = fork
    a_root = signed_a.message.hash_tree_root()
    assert upgraded.target_checkpoint == spec.HeightCheckpoint(height=1, root=a_root)
    casper = spec.HeightCheckpoint(height=0, root=pq_state.finalized_checkpoint.root)
    assert upgraded.justified_checkpoint == casper
    assert upgraded.finalized_checkpoint == casper


def test_upgraded_state_with_no_eligible_ac_weight(spec, pq):
    state = create_genesis_state(pq, [pq.MAX_EFFECTIVE_BALANCE] * 64, pq.MAX_EFFECTIVE_BALANCE)
    # Nobody is active at the fork, but PQ can still compute its committee
    # and proposer lookahead for the epoch after the fork.
    for index, validator in enumerate(state.validators):
        if index < len(state.validators) // 2:
            validator.exit_epoch = pq.Epoch(FORK_EPOCH)
        else:
            validator.activation_epoch = pq.Epoch(FORK_EPOCH + 1)
    upgraded = upgrade_at_fork(spec, pq, state)
    slot = upgraded.slot

    index = spec.ValidatorIndex(0)
    proof = spec.VRFProof(data=get_vrf_proof(index, slot))
    assert not any(upgraded.ac_snapshots[0].weights)
    assert spec.is_valid_vrf_proof(upgraded, index, slot, proof)
    assert spec.get_head_vote_seat_count(upgraded, slot, index, proof) == 0


def test_finality_advances_at_the_same_anchor_root(spec, anchor):
    store, _, state = anchor
    checkpoint = spec.HeightCheckpoint(
        height=store.finalized_checkpoint.height + 1, root=store.finalized_checkpoint.root
    )
    state = state.copy()
    state.target_checkpoint = checkpoint
    state.justified_checkpoint = checkpoint
    state.finalized_checkpoint = checkpoint

    spec.update_finality(store, state)

    assert store.finalized_checkpoint == checkpoint


@pytest.mark.parametrize("missed_slots", [0, 4])
def test_anchor_start_performs_current_slot_duties(spec, anchor, missed_slots):
    store, block, state = anchor
    root = block.hash_tree_root()
    checkpoint = spec.HeightCheckpoint(height=state.target_checkpoint.height, root=root)
    assert store.justified_checkpoint == checkpoint
    assert store.finalized_checkpoint == checkpoint
    assert store.time_ms == slot_time(spec, state.slot)
    assert store.block_receipt_times == {root: store.time_ms}
    assert spec.get_ac_snapshots_and_dynasty(store) == (state.ac_snapshots, 0)
    # Catch up directly to the wall-clock slot, without replaying old duties.
    current_slot = block.slot + 1 + missed_slots
    spec.on_tick(store, slot_time(spec, current_slot))
    assert store.prepared_head_vote is None
    assert not store.saved_confirmations
    assert not store.locks
    head, declarations, bits, ptc_declarations = spec.get_ac_proposal(store)
    assert head == spec.ForkChoiceNode(root=root, payload_status=spec.PAYLOAD_STATUS_EMPTY)
    assert not declarations
    assert not bits
    assert not ptc_declarations
    child, _ = build_block(spec, state, current_slot, root)
    spec.on_block(store, child)
    spec.on_tick(store, slot_time(spec, current_slot) + spec.get_head_vote_due_ms())
    prepared = spec.get_ac_vote_head(store)
    assert prepared == spec.ForkChoiceNode(
        root=child.message.hash_tree_root(), payload_status=spec.PAYLOAD_STATUS_PENDING
    )
    assert store.prepared_head_vote == (current_slot, prepared)
    assert not store.saved_confirmations
    assert store.time_ms == slot_time(spec, current_slot) + spec.get_head_vote_due_ms()


def test_block_after_anchor_passes_gossip(spec, anchor):
    store, block, state = anchor
    slot = block.slot + 1
    spec.on_tick(store, slot_time(spec, slot))
    child, _ = build_block(spec, state, slot, block.hash_tree_root())
    spec.validate_beacon_block_gossip(make_seen(spec), store, child, store.time_ms)


def test_pre_fork_block_is_ignored_on_gossip(spec, anchor):
    store, block, state = anchor
    signed, _ = build_block(spec, state, block.slot + 1, block.hash_tree_root())
    signed.message.slot = spec.compute_start_slot_at_epoch(spec.Epoch(FORK_EPOCH)) - 1
    with pytest.raises(spec.GossipIgnore, match="before the eip8453 fork"):
        spec.validate_beacon_block_gossip(make_seen(spec), store, signed, store.time_ms)
