"""The EIP-8453 upgrade, and fork choice started from an anchor after the fork."""

from dataclasses import fields
from importlib import import_module
from typing import get_origin

import pytest

from eth_consensus_specs.test import context
from eth_consensus_specs.test.eip8453.unittests.test_height_events import full_attestation
from eth_consensus_specs.test.helpers.block import (
    build_empty_block,
    build_empty_block_for_next_slot,
    sign_block,
)
from eth_consensus_specs.test.helpers.genesis import create_genesis_state
from eth_consensus_specs.test.helpers.gloas.proposer_preferences import (
    build_signed_proposer_preferences,
)
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block

from .test_locks import patch_synthetic_seats, vote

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
    # The bootstrap snapshot has no weight to draw the next lookahead epoch from
    with pytest.raises(AssertionError):
        spec.process_slots(upgraded, spec.Slot(upgraded.slot + spec.SLOTS_PER_EPOCH))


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
    assert spec.get_ac_snapshots_and_dynasty(store, state.slot) == (state.ac_snapshots, 0)
    # Catch up directly to the wall-clock slot, without replaying old duties.
    current_slot = block.slot + 1 + missed_slots
    spec.on_tick(store, slot_time(spec, current_slot))
    assert store.prepared_head_vote is None
    assert not store.saved_confirmations
    assert not store.locks
    head, declarations, bits = spec.get_ac_proposal(store)
    assert head == spec.ForkChoiceNode(root=root, payload_status=spec.PAYLOAD_STATUS_EMPTY)
    assert not declarations
    assert not bits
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


def checkpoint_anchor(spec, upgraded, parent_root, height_entries):
    """
    A store anchored at a later block whose state has finalized an earlier block, as
    after checkpoint sync: a chain of ``height_entries`` blocks from the fork slot.
    """
    signed, state = build_block(spec, upgraded, upgraded.slot, parent_root)
    first = signed.message.hash_tree_root()
    for _ in range(height_entries):
        parent = signed.message.hash_tree_root()
        signed, state = build_block(spec, state, spec.Slot(state.slot + 1), parent)
    spec.advance_height(state)
    # The finalized block of the anchor's state is not in the store
    state.finalized_checkpoint = spec.HeightCheckpoint(height=1, root=first)
    state.finalized_slot = upgraded.slot
    block = signed.message.copy()
    block.state_root = state.hash_tree_root()
    return spec.get_forkchoice_store(state, block), block, state


@pytest.mark.parametrize("start", ["upgrade", "checkpoint"])
def test_fork_choice_in_the_anchor_slot(spec, fork, anchor, start):
    if start == "upgrade":
        store, block, state = anchor
    else:
        _, signed_a, upgraded = fork
        store, block, state = checkpoint_anchor(
            spec, upgraded, signed_a.message.hash_tree_root(), 3
        )
    root = block.hash_tree_root()
    # The anchor is a block of the current slot whose parent the store does not hold
    assert store.blocks[root].parent_root not in store.blocks
    # The node does not propose a second block in the anchor's slot
    assert store.time_ms == slot_time(spec, block.slot)
    with pytest.raises(AssertionError):
        spec.get_ac_proposal(store)
    store.time_ms = slot_time(spec, block.slot) + 1
    assert spec.get_head(store).root == root
    assert spec.get_proposal_head(store, block.slot).root == root
    spec.on_tick(store, slot_time(spec, block.slot) + spec.get_head_vote_due_ms())
    assert store.prepared_head_vote[0] == block.slot
    assert store.prepared_head_vote[1].root == root
    spec.on_tick(store, slot_time(spec, block.slot) + spec.get_support_cutoff_ms())
    assert spec.get_head(store).root == root
    # A child in the next slot passes gossip validation and imports
    next_slot = spec.Slot(block.slot + 1)
    spec.on_tick(store, slot_time(spec, next_slot))
    child, _ = build_block(spec, state, next_slot, root)
    spec.validate_beacon_block_gossip(make_seen(spec), store, child, store.time_ms)
    spec.on_block(store, child)
    assert (
        spec.get_proposal_head(store, spec.Slot(next_slot + 1)).root
        == child.message.hash_tree_root()
    )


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


def test_upgrade_keeps_the_announced_proposers(spec, fork, pq):
    pq_state, signed_a, upgraded = fork
    pre = pq_state.copy()
    pq.process_slots(pre, upgraded.slot)
    assert list(upgraded.proposer_lookahead) == list(pre.proposer_lookahead)
    # The epoch after the lookahead is drawn from the bootstrap snapshot
    bootstrap = upgraded.ac_snapshots[0]
    assert upgraded.ac_snapshots[1] == bootstrap
    slots_per_epoch = int(spec.SLOTS_PER_EPOCH)
    state = upgraded.copy()
    spec.process_slots(state, spec.Slot(upgraded.slot + slots_per_epoch))
    first_drawn_slot = int(upgraded.slot) + 2 * slots_per_epoch
    for offset in range(slots_per_epoch):
        slot = spec.Slot(first_drawn_slot + offset)
        drawn = spec.compute_snapshot_proposer_index(bootstrap, slot)
        assert state.proposer_lookahead[slots_per_epoch + offset] == drawn
        assert spec.get_proposer_index_at_slot(upgraded, slot) == drawn
    # The first block after the upgrade is valid for the announced proposer only
    block = build_empty_block(spec, upgraded, upgraded.slot)
    block.parent_root = signed_a.message.hash_tree_root()
    assert block.proposer_index == pre.proposer_lookahead[0]
    spec.process_block_header(upgraded.copy(), block)
    block.proposer_index = spec.ValidatorIndex(
        (int(block.proposer_index) + 1) % len(upgraded.validators)
    )
    with pytest.raises(AssertionError):
        spec.process_block_header(upgraded.copy(), block)


def test_preferences_for_the_upgrade_epoch_on_a_pre_upgrade_dependent_block(spec, fork, pq, anchor):
    _, signed_a, upgraded = fork
    store, _, _ = anchor
    # The dependent block of the upgrade epoch is the genesis block. Fork choice
    # reads its state upgraded at the fork slot, past the lookahead start slot.
    genesis = create_genesis_state(pq, [pq.MAX_EFFECTIVE_BALANCE] * 64, pq.MAX_EFFECTIVE_BALANCE)
    genesis_root = signed_a.message.parent_root
    store.blocks[genesis_root] = spec.BeaconBlock(slot=spec.GENESIS_SLOT)
    store.block_states[genesis_root] = upgrade_at_fork(spec, pq, genesis)
    store.blocks[signed_a.message.hash_tree_root()] = signed_a.message
    slot = spec.Slot(upgraded.slot + 3)
    proposer = upgraded.proposer_lookahead[3]
    # The entry of the next epoch at the same offset names another validator
    assert upgraded.proposer_lookahead[spec.SLOTS_PER_EPOCH + 3] != proposer
    signed = build_signed_proposer_preferences(
        spec, upgraded, proposal_slot=slot, validator_index=proposer, dependent_root=genesis_root
    )
    seen = make_seen(spec)
    spec.validate_proposer_preferences_gossip(seen, store, signed, store.time_ms)
    assert (slot, proposer) in seen.proposer_preferences


def test_state_root_of_the_first_block_on_a_pre_upgrade_parent(spec, fork):
    _, signed_a, upgraded = fork
    # The parent's state is read upgraded, already at the block's slot
    signed, post = build_block(spec, upgraded, upgraded.slot, signed_a.message.hash_tree_root())
    assert spec.compute_new_state_root(upgraded, signed.message) == post.hash_tree_root()
    # A later block still advances the state first
    later, later_post = build_block(
        spec, upgraded, spec.Slot(upgraded.slot + 1), signed_a.message.hash_tree_root()
    )
    assert spec.compute_new_state_root(upgraded, later.message) == later_post.hash_tree_root()


def test_bid_at_the_upgrade_slot_on_a_pre_upgrade_parent(spec, fork, anchor, monkeypatch):
    _, signed_a, upgraded = fork
    store, _, _ = anchor
    # Fork choice reads the parent's state upgraded, already at the upgrade slot
    parent_root = signed_a.message.hash_tree_root()
    store.blocks[parent_root] = signed_a.message
    store.block_states[parent_root] = upgraded
    slot = upgraded.slot
    store.time_ms = slot_time(spec, slot)
    bid = spec.ExecutionPayloadBid(
        slot=slot,
        parent_block_root=parent_root,
        parent_block_hash=upgraded.latest_block_hash,
        block_hash=spec.Hash32(b"\x01" * 32),
        prev_randao=spec.get_randao_mix(upgraded, spec.get_current_epoch(upgraded)),
        builder_index=spec.BuilderIndex(2**40),
    )
    seen = make_seen(spec)
    proposer = spec.get_proposer_index_at_slot(upgraded, slot)
    seen.proposer_preferences[(slot, proposer)] = spec.ProposerPreferences(
        target_gas_limit=bid.gas_limit
    )
    seen.execution_payloads[bid.parent_block_hash] = spec.ExecutionPayload(gas_limit=bid.gas_limit)
    monkeypatch.setattr(spec, "is_bid_compatible_with_head", lambda store, bid: True)
    signed = spec.SignedExecutionPayloadBid(message=bid)
    # The bid reaches the builder checks after the slot processing
    with pytest.raises(spec.GossipReject, match="builder index out of range"):
        spec.validate_execution_payload_bid_gossip(seen, store, signed, store.time_ms)


def build_voted_block(spec, state, slot, record=None, proposer_index=None):
    """
    Return a signed block at ``slot`` on ``state`` and its post-state, or
    ``None`` as post-state if the block is invalid. With ``record``, the block
    carries every validator's FG vote. With ``proposer_index``, that validator
    signs it.
    """
    post = state.copy()
    spec.process_slots(post, slot)
    block = build_empty_block(spec, post, slot)
    if proposer_index is not None:
        block.proposer_index = proposer_index
    if record is not None:
        data = spec.get_finality_attestation_data(record, post.target_checkpoint, state)
        block.body.attestations.append(full_attestation(spec, post, data))
    signer_index = block.proposer_index
    try:
        spec.process_block(post, block)
        block.state_root = post.hash_tree_root()
    except AssertionError:
        post = None
    return sign_block(spec, state, block, proposer_index=signer_index), post


def test_store_elects_the_proposer_of_its_proposal_head_on_real_blocks(spec, anchor, monkeypatch):
    """
    Real blocks through gossip validation and fork choice, from the anchor into
    the second snapshot cycle, then two branches one dynasty apart. At every
    slot the store elects the proposer whose block the chain accepts. On the two
    branches it elects the proposer of the branch that its votes put the
    proposal head on, each branch accepts its own proposer and no other, and a
    block of the slot on the other branch is not a proposal.
    """
    if spec.AC_SNAPSHOT_CYCLE_LENGTH > 16:
        pytest.skip("a cycle of the mainnet preset takes over five hundred blocks")
    monkeypatch.setattr(spec.stark, "VerifyAggregates", lambda statements, proof: True)
    patch_synthetic_seats(spec, monkeypatch)
    store, anchor_block, state = anchor
    record = spec.FinalitySigningRecord(targets={}, timeouts={}, finality_locks={}, rounds=set())
    seen = make_seen(spec)
    cycle_length = int(spec.AC_SNAPSHOT_CYCLE_LENGTH)
    slots_per_epoch = int(spec.SLOTS_PER_EPOCH)

    def deliver(signed):
        spec.validate_beacon_block_gossip(seen, store, signed, store.time_ms)
        spec.on_block(store, signed)

    # One chain: every block carries the FG votes, so finality and dynasties advance
    slot = int(anchor_block.slot)
    while True:
        slot += 1
        assert slot < 40 * cycle_length
        spec.on_tick(store, slot_time(spec, slot))
        signed, post = build_voted_block(spec, state, slot, record)
        # From the blocks of earlier slots, the store elects the proposer that the chain accepts
        elected = spec.get_elected_proposer_index(store, spec.Slot(slot))
        assert elected == signed.message.proposer_index
        dynasty_position = int(state.dynasty) % cycle_length
        if (
            state.dynasty > cycle_length
            and dynasty_position < slots_per_epoch
            and post.dynasty > state.dynasty
        ):
            # Stop before the block that enters the next dynasty
            fork_state, entering_block = state, signed
            break
        deliver(signed)
        state = post
    assert store.finalized_checkpoint.height > 0

    # Branch "ahead" takes the entering block, branch "behind" a block without
    # votes a slot later. Both go on without votes, so they stay one dynasty apart.
    deliver(entering_block)
    ahead = fork_state.copy()
    spec.process_slots(ahead, spec.Slot(slot))
    spec.process_block(ahead, entering_block.message)
    behind = fork_state
    tips = {}
    last_slot = (slot // slots_per_epoch + 4) * slots_per_epoch
    for branch_slot in range(slot + 1, last_slot):
        spec.on_tick(store, slot_time(spec, branch_slot))
        if branch_slot % 2 == 0:
            signed, ahead = build_voted_block(spec, ahead, branch_slot)
            tips["ahead"] = signed.message
        else:
            signed, behind = build_voted_block(spec, behind, branch_slot)
            tips["behind"] = signed.message
        deliver(signed)
    assert ahead.dynasty == behind.dynasty + 1

    # The slot whose proposer the entered dynasty moved, in an epoch that both
    # branches filled after the fork
    moved_slot = last_slot + dynasty_position
    states = {}
    for name, branch_state in (("ahead", ahead), ("behind", behind)):
        states[name] = branch_state.copy()
        spec.process_slots(states[name], spec.Slot(moved_slot))
    proposers = {name: spec.get_beacon_proposer_index(states[name]) for name in states}
    assert proposers["ahead"] != proposers["behind"]
    for index in range(slots_per_epoch):
        if index != dynasty_position:
            ahead_proposer = states["ahead"].proposer_lookahead[index]
            assert ahead_proposer == states["behind"].proposer_lookahead[index]

    def empty_node(block):
        return spec.ForkChoiceNode(
            root=block.hash_tree_root(), payload_status=spec.PAYLOAD_STATUS_EMPTY
        )

    # The store elects the proposer of the branch that the previous slot's votes support
    spec.on_tick(store, slot_time(spec, moved_slot - 1))
    for name, validators in (("ahead", (0, 1, 2)), ("behind", (3, 4))):
        for validator in validators:
            vote(spec, store, empty_node(tips[name]), validator, slot=moved_slot - 1)
    spec.on_tick(store, slot_time(spec, moved_slot))
    proposal_head = spec.get_proposal_head(store, spec.Slot(moved_slot))
    assert proposal_head.root == tips["ahead"].hash_tree_root()
    assert spec.get_elected_proposer_index(store, spec.Slot(moved_slot)) == proposers["ahead"]

    # Each branch accepts its own proposer at that slot, and not the other branch's
    own_blocks = {}
    for name, branch_state in (("ahead", ahead), ("behind", behind)):
        other = "behind" if name == "ahead" else "ahead"
        wrong, post = build_voted_block(
            spec, branch_state, moved_slot, proposer_index=proposers[other]
        )
        assert post is None
        with pytest.raises(spec.GossipReject, match="does not match expected proposer"):
            spec.validate_beacon_block_gossip(make_seen(spec), store, wrong, store.time_ms)
        with pytest.raises(AssertionError):
            spec.on_block(store, wrong)
        own_blocks[name], post = build_voted_block(spec, branch_state, moved_slot)
        assert post is not None
        assert own_blocks[name].message.proposer_index == proposers[name]
        deliver(own_blocks[name])

    # Both blocks are in the store. Only the elected proposer's is a proposal of the slot.
    frame = spec.get_fg_frame(store)
    elected_roots = {
        node.root for node in spec.get_elected_tree(store, frame.tree, spec.Slot(moved_slot))
    }
    assert own_blocks["ahead"].message.hash_tree_root() in elected_roots
    assert own_blocks["behind"].message.hash_tree_root() not in elected_roots
    assert spec.get_ac_vote_head(store).root == own_blocks["ahead"].message.hash_tree_root()

    # A node whose votes put its proposal head on the other branch elects that branch's proposer
    for validator in (5, 6, 7):
        vote(spec, store, empty_node(tips["behind"]), validator, slot=moved_slot - 1)
    assert spec.get_elected_proposer_index(store, spec.Slot(moved_slot)) == proposers["behind"]
