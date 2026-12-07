# EIP8453 -- Fork Choice Local Store

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Configs](#configs)
  - [Time parameters](#time-parameters)
- [Helpers](#helpers)
  - [New `get_head_vote_due_ms`](#new-get_head_vote_due_ms)
  - [New `get_support_cutoff_ms`](#new-get_support_cutoff_ms)
  - [New `get_view_freeze_ms`](#new-get_view_freeze_ms)
  - [Modified `Store`](#modified-store)
  - [Modified `get_forkchoice_store`](#modified-get_forkchoice_store)
  - [New `is_ancestor_root`](#new-is_ancestor_root)
  - [New `get_highest_node`](#new-get_highest_node)
  - [New `is_compatible`](#new-is_compatible)
  - [New `get_subtree`](#new-get_subtree)
  - [Store mutators](#store-mutators)
    - [New `record_ptc_message`](#new-record_ptc_message)
    - [New `record_block_receipt_time`](#new-record_block_receipt_time)
    - [New `record_payload_receipt_time`](#new-record_payload_receipt_time)
- [Handlers](#handlers)
  - [Modified `on_tick`](#modified-on_tick)
  - [Modified `on_block`](#modified-on_block)
  - [Modified `on_execution_payload_envelope`](#modified-on_execution_payload_envelope)
  - [Modified `on_payload_attestation_message`](#modified-on_payload_attestation_message)
  - [New `on_head_vote_message`](#new-on_head_vote_message)

<!-- mdformat-toc end -->

## Introduction

The fork choice of PQ is replaced by that of EIP-8453. The store follows the
finality gadget (FG) through the beacon state and runs the available chain (AC)
on head votes.

Blocks no longer carry payload attestations, so the votes of the payload
timeliness committee reach fork choice only from the wire. Gossip validation
checks the XMSS signature of a head vote message from the wire. Head vote
aggregates in a block carry no signature, and `process_stark` proves their
signatures; they count only for builder payments. Head vote declarations carry
no signature and are used only if the store holds the signed vote.

Joining and restart handling are left to clients, outside these handlers. Before
serving duties after joining or restarting, set `deep_since_ms` to the current
wall-clock time in milliseconds, even when restoring a saved store.

- [Available chain](./available-chain.md): head voting, confirmation and locks.
- [Finality gadget](./finality-gadget.md): fork-choice viability and FG source
  selection.

## Configs

### Time parameters

| Name                 | Value          | Duration                  |
| -------------------- | -------------- | ------------------------- |
| `HEAD_VOTE_DUE_BPS`  | `Uint64(2500)` | 25% of `SLOT_DURATION_MS` |
| `SUPPORT_CUTOFF_BPS` | `Uint64(5000)` | 50% of `SLOT_DURATION_MS` |
| `VIEW_FREEZE_BPS`    | `Uint64(7500)` | 75% of `SLOT_DURATION_MS` |

## Helpers

### New `get_head_vote_due_ms`

```python
def get_head_vote_due_ms() -> Uint64:
    return get_slot_component_duration_ms(HEAD_VOTE_DUE_BPS)
```

### New `get_support_cutoff_ms`

```python
def get_support_cutoff_ms() -> Uint64:
    return get_slot_component_duration_ms(SUPPORT_CUTOFF_BPS)
```

### New `get_view_freeze_ms`

```python
def get_view_freeze_ms() -> Uint64:
    return get_slot_component_duration_ms(VIEW_FREEZE_BPS)
```

### Modified `Store`

```python
@dataclass
class Store:
    time_ms: Uint64
    genesis_time_ms: Uint64
    # [Modified in EIP8453]
    justified_checkpoint: HeightCheckpoint
    finalized_checkpoint: HeightCheckpoint
    # [Modified in EIP8453]
    # Removed `unrealized_justified_checkpoint`
    # [Modified in EIP8453]
    # Removed `unrealized_finalized_checkpoint`
    # [Modified in EIP8453]
    # Removed `proposer_boost_root`
    # [Modified in EIP8453]
    # Removed `equivocating_indices`
    blocks: dict[Root, BeaconBlock]
    block_states: dict[Root, BeaconState]
    # [Modified in EIP8453]
    # Removed `block_timeliness`
    # [Modified in EIP8453]
    # Removed `checkpoint_states`
    # [Modified in EIP8453]
    # Removed `latest_messages`
    # [Modified in EIP8453]
    # Removed `unrealized_justifications`
    payloads: dict[Root, ExecutionPayloadEnvelope]
    # [Modified in EIP8453]
    # Removed `payload_timeliness_vote`
    # [Modified in EIP8453]
    # Removed `payload_data_availability_vote`
    # [New in EIP8453]
    max_height: Height
    deep_since_ms: Uint64
    block_receipt_times: dict[Root, Uint64]
    payload_receipt_times: dict[Root, Uint64]
    latest_confirmed: ForkChoiceNode
    saved_confirmations: dict[Slot, ForkChoiceNode]
    locks: set[ACLock]
    head_votes: dict[Slot, list[ACVote]]
    head_vote_receipt_times: dict[ACVote, Uint64]
    prepared_head_vote: tuple[Slot, ForkChoiceNode] | None = None
    # Set only on a copy, which then reads the dynasty from the blocks
    # received before this time
    dynasty_cutoff_ms: Uint64 | None = None
    pending_head_votes: list[ACVote] = field(default_factory=list)
    ptc_votes: dict[Slot, list[PTCVote]] = field(default_factory=dict)
    ptc_vote_receipt_times: dict[PTCVote, Uint64] = field(default_factory=dict)
```

### Modified `get_forkchoice_store`

*Note*: The caller trusts the anchor block as justified and finalized at its
post-state’s target height. The store's clock starts at the anchor state's slot.

```python
def get_forkchoice_store(anchor_state: BeaconState, anchor_block: BeaconBlock) -> Store:
    assert anchor_block.state_root == hash_tree_root(anchor_state)
    anchor_root = hash_tree_root(anchor_block)
    # [New in EIP8453]
    advanced_anchor_state = anchor_state.copy()
    process_slot(advanced_anchor_state)
    assert advanced_anchor_state.target_checkpoint.root == anchor_root
    # [Modified in EIP8453]
    anchor_height = anchor_state.target_checkpoint.height
    justified_checkpoint = HeightCheckpoint(height=anchor_height, root=anchor_root)
    finalized_checkpoint = HeightCheckpoint(height=anchor_height, root=anchor_root)
    genesis_time_ms = seconds_to_milliseconds(anchor_state.genesis_time)
    time_ms = compute_time_at_slot_ms(genesis_time_ms, anchor_state.slot)
    return Store(
        time_ms=time_ms,
        genesis_time_ms=genesis_time_ms,
        # [Modified in EIP8453]
        justified_checkpoint=justified_checkpoint,
        finalized_checkpoint=finalized_checkpoint,
        blocks={anchor_root: anchor_block.copy()},
        block_states={anchor_root: anchor_state.copy()},
        payloads={},
        # [New in EIP8453]
        max_height=anchor_height,
        deep_since_ms=time_ms,
        block_receipt_times={anchor_root: time_ms},
        payload_receipt_times={},
        latest_confirmed=ForkChoiceNode(
            root=finalized_checkpoint.root, payload_status=PAYLOAD_STATUS_PENDING
        ),
        saved_confirmations={},
        locks=set(),
        head_votes={},
        head_vote_receipt_times={},
    )
```

### New `is_ancestor_root`

```python
def is_ancestor_root(store: Store, root: Root, ancestor: Root) -> bool:
    """
    Return ``True`` if ``ancestor`` is an ancestor of ``root``
    in the tree of beacon blocks ignoring payload status.
    """
    node = ForkChoiceNode(root=root, payload_status=PAYLOAD_STATUS_PENDING)
    ancestor_node = ForkChoiceNode(root=ancestor, payload_status=PAYLOAD_STATUS_PENDING)
    return is_ancestor(store, node, ancestor_node)
```

### New `get_highest_node`

*Note*: This helper has no root tie-break. Use it to select a node only from a
chain or a compatible set. Callers comparing conflicting nodes must be
independent of which tied node is returned, as in `is_compatible`.

```python
def get_highest_node(store: Store, nodes: set[ForkChoiceNode]) -> ForkChoiceNode:
    """
    Return the node in ``nodes`` with the highest slot and payload status.
    """
    assert len(nodes) > 0
    return max(
        nodes,
        key=lambda node: (
            store.blocks[node.root].slot,
            # Precedence of full/empty over pending
            0 if node.payload_status == PAYLOAD_STATUS_PENDING else 1,
        ),
    )
```

### New `is_compatible`

```python
def is_compatible(store: Store, node_1: ForkChoiceNode, node_2: ForkChoiceNode) -> bool:
    """
    Return ``True`` if ``node_1`` and ``node_2`` belong to the same chain.
    """
    if get_highest_node(store, {node_1, node_2}) == node_1:
        return is_ancestor(store, node_1, node_2)
    else:
        return is_ancestor(store, node_2, node_1)
```

### New `get_subtree`

```python
def get_subtree(store: Store, subtree_root: ForkChoiceNode) -> Sequence[ForkChoiceNode]:
    """
    Return the nodes in a subtree rooted at ``subtree_root``, including ``subtree_root``.
    """
    subtree = [subtree_root]
    for child in get_node_children(store, subtree_root):
        subtree.extend(get_subtree(store, child))
    return subtree
```

### Store mutators

#### New `record_ptc_message`

*Note*: Keeps at most two distinct votes per PTC member and slot, enough to
prove an equivocation, with the time each was first received.

```python
def record_ptc_message(store: Store, message: PayloadAttestationMessage) -> None:
    if message.data.slot not in store.ptc_votes:
        store.ptc_votes[message.data.slot] = []
    pool = store.ptc_votes[message.data.slot]
    vote = get_ptc_vote_from_message(message)
    previous = [prior for prior in pool if prior.validator_index == vote.validator_index]
    if len(previous) < 2 and vote not in pool:
        pool.append(vote)
        store.ptc_vote_receipt_times[vote] = store.time_ms
```

#### New `record_block_receipt_time`

```python
def record_block_receipt_time(store: Store, root: Root) -> None:
    """
    Store block receipt time.
    """
    store.block_receipt_times[root] = store.time_ms
```

#### New `record_payload_receipt_time`

```python
def record_payload_receipt_time(store: Store, root: Root) -> None:
    """
    Record when the payload was first verified.
    """
    if root not in store.payload_receipt_times:
        store.payload_receipt_times[root] = store.time_ms
```

## Handlers

### Modified `on_tick`

*Note*: Updates the store time, then prepares the head vote or runs confirmation
when scheduled at `time_ms`. Every node prepares the head vote, including nodes
without a validator on the committee. Callers must process this tick before
other events at the same timestamp. A delayed client timer dispatches crossed
duty timestamps only from its current wall-clock slot, in order, before
advancing to its wall time. It skips all duties in earlier slots, including when
catching up from an old anchor: it must not call this handler for those
historical duty timestamps. Within the current slot, the first physical tick at
or after a deadline dispatches that duty with its scheduled timestamp. Callers
must not dispatch the same scheduled timestamp more than once. Queued early
votes carry their authenticated data into the slot and are weighed at use.

```python
def on_tick(store: Store, time_ms: Uint64) -> None:
    # Lock expiry reads must use the time of this tick.
    store.time_ms = time_ms
    time_into_slot_ms = (time_ms - store.genesis_time_ms) % SLOT_DURATION_MS
    slot = compute_slot_at_time_ms(store.genesis_time_ms, time_ms)
    previous_slot = saturating_sub(slot, 1)
    store.head_votes = {s: votes for s, votes in store.head_votes.items() if s >= previous_slot}
    store.head_vote_receipt_times = {
        vote: time
        for vote, time in store.head_vote_receipt_times.items()
        if vote.slot >= previous_slot
    }
    store.ptc_votes = {s: votes for s, votes in store.ptc_votes.items() if s >= previous_slot}
    store.ptc_vote_receipt_times = {
        vote: time
        for vote, time in store.ptc_vote_receipt_times.items()
        if vote.slot >= previous_slot
    }
    store.saved_confirmations = {
        s: node
        for s, node in store.saved_confirmations.items()
        if s >= saturating_sub(slot, SLOW_LOCK_WINDOW)
    }

    pending = store.pending_head_votes
    store.pending_head_votes = []
    for vote in pending:
        if vote.slot > slot:
            store.pending_head_votes.append(vote)
        elif vote.slot >= previous_slot:
            record_head_vote(store, vote)
            get_ac_vote_head(store)

    if time_into_slot_ms == get_head_vote_due_ms():
        get_ac_vote_head(store)

    if slot > GENESIS_SLOT and time_into_slot_ms == get_support_cutoff_ms():
        update_confirmation(store, slot - 1)
```

### Modified `on_block`

*Note*: On importing a block, update finality, record its receipt time and
re-evaluate head vote preparation.

```python
def on_block(store: Store, signed_block: SignedBeaconBlock) -> None:
    """
    Run ``on_block`` upon receiving a new block.
    """
    block = signed_block.message
    block_root = hash_tree_root(block)

    # Return early if the block is already known
    if block_root in store.blocks:
        return

    # Parent block must be known
    assert block.parent_root in store.block_states

    # If this block builds on the parent's full payload, that payload must
    # have been verified by on_execution_payload_envelope
    if is_parent_node_full(store, block):
        assert is_payload_verified(store, block.parent_root)

    # Blocks cannot be in the future. If they are, their consideration must be delayed until they are in the past.
    current_slot = get_current_slot(store)
    assert current_slot >= block.slot

    # [Modified in EIP8453]
    # Run finalized check over the parent to avoid circular dependency.
    assert is_ancestor_root(store, block.parent_root, store.finalized_checkpoint.root)

    # Make a copy of the state to avoid mutability issues
    state = store.block_states[block.parent_root].copy()

    # Check the block is valid and compute the post-state
    state_transition(state, signed_block, validate_result=True)

    # Add new block to the store
    store.blocks[block_root] = block
    # Add new state for this block to the store
    store.block_states[block_root] = state

    # [Modified in EIP8453]
    update_finality(store, state)

    # [New in EIP8453]
    # Record block receipt time
    record_block_receipt_time(store, block_root)

    # [Modified in PQ]
    # Removed `notify_ptc_messages`
    get_ac_vote_head(store)
```

### Modified `on_execution_payload_envelope`

*Note*: This function is modified to record payload receipt time, and to ignore
an envelope for the genesis block, which has no payload, so the walk always
takes the genesis block's empty node. This matches
[the Lean `receive`](https://github.com/ethlabs-org/verified-consensus/blob/61845a0afe701c8d3f5d3b76272dc15360b0070f/ConsensusLean/Instances/EpbsGoldilocks/Spec/AC.lean#L273-L274).

```python
def on_execution_payload_envelope(
    store: Store, signed_envelope: SignedExecutionPayloadEnvelope
) -> None:
    """
    Run ``on_execution_payload_envelope`` upon receiving a new execution payload envelope.
    """
    envelope = signed_envelope.message
    # The corresponding beacon block root needs to be known
    assert envelope.beacon_block_root in store.block_states

    # [New in EIP8453]
    # The genesis block has no payload
    if store.blocks[envelope.beacon_block_root].slot == GENESIS_SLOT:
        return

    # Check if blob data is available
    # If not, this payload MAY be queued and subsequently considered when blob data becomes available
    assert is_data_available(envelope.beacon_block_root)

    state = store.block_states[envelope.beacon_block_root]

    # Verify the execution payload envelope
    verify_execution_payload_envelope(state, signed_envelope, EXECUTION_ENGINE)

    # [New in EIP8453]
    # Record payload receipt time
    record_payload_receipt_time(store, envelope.beacon_block_root)

    # Add execution payload envelope to the store
    store.payloads[envelope.beacon_block_root] = envelope
    get_ac_vote_head(store)
```

### Modified `on_payload_attestation_message`

```python
def on_payload_attestation_message(
    store: Store,
    ptc_message: PayloadAttestationMessage,
    # [Modified in PQ]
    # Removed `is_from_block`
) -> None:
    """
    Run ``on_payload_attestation_message`` upon receiving a new payload attestation message.
    """
    data = ptc_message.data

    # [Modified in EIP8453]
    # Check that the attestation is for the current or previous slot. A
    # previous-slot vote counts only if it was received before the view freeze
    # or the next proposer declares it.
    current_slot = get_current_slot(store)
    assert data.slot in (current_slot, saturating_sub(current_slot, 1))

    # [Modified in EIP8453]
    # The attested block may be unknown. Registrations are final before use, so
    # the finalized state checks the opening and the signature.
    state = store.block_states[store.finalized_checkpoint.root]
    assert ptc_message.validator_index < len(state.validators)
    assert is_valid_ptc_vrf_proof(state, ptc_message.validator_index, data.slot, ptc_message.proof)

    # [Modified in EIP8453]
    # Check that the attester has a PTC seat in the node's highest dynasty, the
    # one before or the one after
    vote = get_ptc_vote_from_message(ptc_message)
    dynasty_state = get_ac_dynasty_state(store)
    if not has_ptc_seat(dynasty_state.ac_snapshots, dynasty_state.dynasty, vote):
        return

    # Verify the signature
    domain = get_domain(state, DOMAIN_PTC_ATTESTER, compute_epoch_at_slot(data.slot))
    signing_root = compute_signing_root(data, domain)
    leaf_index = compute_xmss_leaf_index(data.slot, LEAF_OFFSET_PTC_ATTESTER)
    pubkey = state.validators[ptc_message.validator_index].pubkey
    assert xmss_verify(pubkey, leaf_index, signing_root, ptc_message.signature)

    # [Modified in EIP8453]
    record_ptc_message(store, ptc_message)
```

### New `on_head_vote_message`

*Note*: Validates and stores a head vote on receipt, whatever its head. The
vote's own slot, not its head's, must be the current slot or the one before; a
vote for the next slot waits for that slot. Registrations are final before use,
so the finalized state checks the opening and the signature, and the seat is
checked in the node's highest dynasty, the one before or the one after, see
[`has_ac_seat`](./available-chain.md#new-has_ac_seat). The vote counts toward
participation and equivocation at once, and toward support only once its head
resolves, see
[`get_vote_resolution_time`](./available-chain.md#new-get_vote_resolution_time).

```python
def on_head_vote_message(store: Store, message: HeadVoteMessage) -> None:
    current_slot = get_current_slot(store)
    previous_slot = saturating_sub(current_slot, 1)
    data = message.data
    # The vote's own slot, not its head's, is the current slot or the one before
    early = data.slot == current_slot + 1
    if early:
        slot_start = compute_time_at_slot_ms(store.genesis_time_ms, message.data.slot)
        if store.time_ms + MAXIMUM_GOSSIP_CLOCK_DISPARITY < slot_start:
            return
    elif data.slot not in [previous_slot, current_slot]:
        return

    # The head may be unknown
    state = store.block_states[store.finalized_checkpoint.root]
    assert message.validator_index < len(state.validators)
    vote = get_ac_vote_from_message(state, message)
    if early:
        pool = store.pending_head_votes
    elif data.slot in store.head_votes:
        pool = store.head_votes[data.slot]
    else:
        pool = []
    previous = [prior for prior in pool if prior.pubkey == vote.pubkey and prior.slot == vote.slot]
    if vote in previous or len(previous) >= 2:
        return
    assert is_valid_head_vote_opening(state, message)
    dynasty_state = get_ac_dynasty_state(store)
    if not has_ac_seat(dynasty_state.ac_snapshots, dynasty_state.dynasty, vote):
        return
    assert is_valid_head_vote_signature(state, message)
    if early:
        store.pending_head_votes.append(vote)
        return

    record_head_vote(store, vote)
    get_ac_vote_head(store)
```
