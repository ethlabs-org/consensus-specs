# PQ -- Fork Choice

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Handlers](#handlers)
  - [Modified `on_tick_per_slot`](#modified-on_tick_per_slot)
  - [Modified `on_block`](#modified-on_block)
  - [Modified `on_execution_payload_envelope`](#modified-on_execution_payload_envelope)
  - [Modified `on_payload_attestation_message`](#modified-on_payload_attestation_message)
  - [Modified `on_fast_confirmation`](#modified-on_fast_confirmation)
- [Helpers](#helpers)
  - [Modified `Store`](#modified-store)
  - [Modified `get_forkchoice_store`](#modified-get_forkchoice_store)
  - [New `upgrade_state_for_fork_choice`](#new-upgrade_state_for_fork_choice)
  - [New `upgrade_store_states`](#new-upgrade_store_states)
  - [New `process_pre_upgrade_block`](#new-process_pre_upgrade_block)
  - [Modified `update_checkpoints`](#modified-update_checkpoints)
  - [Modified `compute_shuffling_lookahead_start_slot`](#modified-compute_shuffling_lookahead_start_slot)
  - [Modified `get_proposer_head`](#modified-get_proposer_head)
  - [Modified `validate_on_attestation`](#modified-validate_on_attestation)
  - [New `has_payload_vote_margin`](#new-has_payload_vote_margin)
  - [Modified `should_extend_payload`](#modified-should_extend_payload)
  - [New `get_fork_choice_indices`](#new-get_fork_choice_indices)
  - [New `is_after_upgrade_first_slot`](#new-is_after_upgrade_first_slot)
  - [New `is_message_before_upgrade`](#new-is_message_before_upgrade)
  - [New `get_attestation_score_by_target`](#new-get_attestation_score_by_target)
  - [Modified `get_attestation_score`](#modified-get_attestation_score)
  - [Modified `calculate_committee_fraction`](#modified-calculate_committee_fraction)
  - [Modified `is_head_weak`](#modified-is_head_weak)
  - [Modified `get_slot_committee`](#modified-get_slot_committee)
  - [Modified `get_node_support_between_slots`](#modified-get_node_support_between_slots)
  - [Modified `compute_committee_weight_between_slots`](#modified-compute_committee_weight_between_slots)
  - [Modified `get_equivocation_score`](#modified-get_equivocation_score)
  - [Modified `get_current_target_score`](#modified-get_current_target_score)
  - [New `get_core_participants_till_now`](#new-get_core_participants_till_now)
  - [Modified `compute_honest_ffg_support_for_current_target`](#modified-compute_honest_ffg_support_for_current_target)
  - [Modified `will_no_conflicting_checkpoint_be_justified`](#modified-will_no_conflicting_checkpoint_be_justified)
  - [Modified `will_current_target_be_justified`](#modified-will_current_target_be_justified)

<!-- mdformat-toc end -->

## Introduction

This is the modification of the fork choice accompanying the PQ upgrade.

Blocks no longer carry payload attestations, so the votes of the payload
timeliness committee reach fork choice only from the wire. Fork choice and fast
confirmation count the votes of the core only. From the upgrade epoch on, the
store upgrades its states from before the upgrade, see `upgrade_store_states`. A
checkpoint state of an epoch before the upgrade is its block's state upgraded at
the upgrade, so until the justified checkpoint reaches the upgrade epoch, fork
choice counts the core formed from the registrations up to the justified block.

## Handlers

### Modified `on_tick_per_slot`

*[Modified in PQ]*

```python
def on_tick_per_slot(store: Store, time_ms: Uint64) -> None:
    previous_slot = get_current_slot(store)

    # Update store time
    store.time_ms = time_ms

    current_slot = get_current_slot(store)

    # If this is a new slot, reset store.proposer_boost_root
    if current_slot > previous_slot:
        store.proposer_boost_root = Root()

    # [New in PQ]
    if compute_epoch_at_slot(current_slot) >= PQ_FORK_EPOCH:
        upgrade_store_states(store)

    # If a new epoch, pull-up justification and finalization from previous epoch
    if current_slot > previous_slot and compute_slots_since_epoch_start(current_slot) == 0:
        update_checkpoints(
            store, store.unrealized_justified_checkpoint, store.unrealized_finalized_checkpoint
        )
```

### Modified `on_block`

*[Modified in PQ:EIP8530]*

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

    # Check that block is later than the finalized epoch slot (optimization to reduce calls to get_ancestor)
    finalized_slot = compute_start_slot_at_epoch(store.finalized_checkpoint.epoch)
    assert block.slot > finalized_slot
    # Check block is a descendant of the finalized block at the checkpoint finalized slot
    finalized_checkpoint_block = get_checkpoint_block(
        store,
        block.parent_root,
        store.finalized_checkpoint.epoch,
    )
    assert store.finalized_checkpoint.root == finalized_checkpoint_block

    # [Modified in PQ]
    if block.slot < compute_start_slot_at_epoch(PQ_FORK_EPOCH):
        state = process_pre_upgrade_block(store, signed_block)
    else:
        # Make a copy of the state to avoid mutability issues
        state = store.block_states[block.parent_root].copy()

        # Check the block is valid and compute the post-state
        # [Modified in PQ]
        # The upgrade of a block state from before the upgrade is already at the
        # first slot of the upgrade epoch, where a block can follow it
        if state.slot < block.slot:
            process_slots(state, block.slot)
        assert verify_block_signature(state, signed_block)
        process_block(state, block)
        assert block.state_root == hash_tree_root(state)

    # Compute head before applying the block
    head = get_head(store)
    # Add new block to the store
    store.blocks[block_root] = block
    # Add new state for this block to the store
    store.block_states[block_root] = state
    # Add a new PTC voting for this block to the store
    # [Modified in PQ:EIP8530]
    store.payload_timeliness_vote[block_root] = [None] * PTC_SIZE_PQ
    # [Modified in PQ:EIP8530]
    store.payload_data_availability_vote[block_root] = [None] * PTC_SIZE_PQ

    # [Modified in PQ:EIP8530]
    # Removed `notify_ptc_messages`

    record_block_timeliness(store, block_root)
    update_proposer_boost_root(store, head.root, block_root)

    # Update checkpoints in store if necessary
    update_checkpoints(store, state.current_justified_checkpoint, state.finalized_checkpoint)

    # Eagerly compute unrealized justification and finality.
    compute_pulled_up_tip(store, block_root)
```

### Modified `on_execution_payload_envelope`

*[Modified in PQ]*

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

    # Check if blob data is available
    # If not, this payload MAY be queued and subsequently considered when blob data becomes available
    assert is_data_available(envelope.beacon_block_root)

    # [Modified in PQ]
    if envelope.beacon_block_root in store.pre_upgrade_block_states:
        # The envelope of a block from before the upgrade is verified by Heze
        heze.verify_execution_payload_envelope(
            store.pre_upgrade_block_states[envelope.beacon_block_root],
            heze.SignedExecutionPayloadEnvelope.decode_bytes(signed_envelope.encode_bytes()),
            heze.EXECUTION_ENGINE,
        )
    else:
        state = store.block_states[envelope.beacon_block_root]

        # Verify the execution payload envelope
        verify_execution_payload_envelope(state, signed_envelope, EXECUTION_ENGINE)

    # Add execution payload envelope to the store
    store.payloads[envelope.beacon_block_root] = envelope
```

### Modified `on_payload_attestation_message`

*[Modified in PQ:EIP8530]*

*Note*: A slashed validator keeps its payload timeliness committee seats until
it exits; its votes are verified but not counted.

A position that holds a vote and receives a different one is cleared. Gossip
forwards at most two different votes from a member on a block, so the position
stays clear, and every node that receives both counts the member as absent
whatever their order. An equivocating member thus has the power of one that
withholds its vote. Once every node has both votes of each equivocating member,
no node counts more than half of the committee in favor of a payload that an
honest proposer saw more than half vote against.

```python
def on_payload_attestation_message(
    store: Store,
    ptc_message: PayloadAttestationMessage,
    # [Modified in PQ:EIP8530]
    # Removed `is_from_block`
) -> None:
    """
    Run ``on_payload_attestation_message`` upon receiving a new payload attestation message
    directly on the wire.
    """
    data = ptc_message.data

    # PTC attestation must be for a known block. If block is unknown, delay consideration until the block is found
    assert data.beacon_block_root in store.block_states
    state = store.block_states[data.beacon_block_root]

    # PTC votes can only change the vote for their assigned beacon block, return early otherwise
    if data.slot != state.slot:
        return

    # Get all positions of the attester in the PTC
    ptc_indices = []
    ptc = get_ptc(state, data.slot)
    for ptc_index, validator_index in enumerate(ptc):
        if validator_index == ptc_message.validator_index:
            ptc_indices.append(ptc_index)

    # Check that the attester is from the PTC
    assert len(ptc_indices) > 0

    # [Modified in PQ:EIP8530]
    # Check that the attestation is for the current slot
    assert data.slot == get_current_slot(store)
    # Verify the signature
    domain = get_domain(state, DOMAIN_PTC_ATTESTER, compute_epoch_at_slot(data.slot))
    signing_root = compute_signing_root(data, domain)
    pubkey = state.validators[ptc_message.validator_index].pubkey
    assert xmss_verify(pubkey, signing_root, ptc_message.signature)

    # [New in PQ]
    # A slashed member's vote is not counted, as its LMD weight is not
    if state.validators[ptc_message.validator_index].slashed:
        return

    # Update the votes for the block
    payload_timeliness_vote = store.payload_timeliness_vote[data.beacon_block_root]
    payload_data_availability_vote = store.payload_data_availability_vote[data.beacon_block_root]
    for ptc_index in ptc_indices:
        # [New in PQ]
        # A member that sends two different votes counts as absent
        if payload_timeliness_vote[ptc_index] is not None and (
            payload_timeliness_vote[ptc_index] != data.payload_present
            or payload_data_availability_vote[ptc_index] != data.blob_data_available
        ):
            payload_timeliness_vote[ptc_index] = None
            payload_data_availability_vote[ptc_index] = None
            continue
        payload_timeliness_vote[ptc_index] = data.payload_present
        payload_data_availability_vote[ptc_index] = data.blob_data_available
```

### Modified `on_fast_confirmation`

*[Modified in PQ]*

*Note*: Fast confirmation confirms only the finalized block while the justified
checkpoint is before the upgrade.

```python
def on_fast_confirmation(fcr_store: FastConfirmationStore) -> None:
    update_fast_confirmation_variables(fcr_store)
    # [New in PQ]
    store = fcr_store.store
    if store.justified_checkpoint.epoch < PQ_FORK_EPOCH:
        fcr_store.confirmed_root = store.finalized_checkpoint.root
        return
    fcr_store.confirmed_root = get_latest_confirmed(fcr_store)
```

## Helpers

### Modified `Store`

*[Modified in PQ]*

*Note*: `pre_upgrade_block_states` is needed only while a block from before the
upgrade can still be imported or built on. Once the block of the finalized
checkpoint is from the upgrade epoch or later, a store can drop it.

```python
@dataclass
class Store:
    time_ms: Uint64
    genesis_time_ms: Uint64
    justified_checkpoint: Checkpoint
    finalized_checkpoint: Checkpoint
    unrealized_justified_checkpoint: Checkpoint
    unrealized_finalized_checkpoint: Checkpoint
    proposer_boost_root: Root
    equivocating_indices: set[ValidatorIndex]
    blocks: dict[Root, BeaconBlock]
    block_states: dict[Root, BeaconState]
    block_timeliness: dict[Root, list[bool]]
    checkpoint_states: dict[Checkpoint, BeaconState]
    latest_messages: dict[ValidatorIndex, LatestMessage]
    unrealized_justifications: dict[Root, Checkpoint]
    payloads: dict[Root, ExecutionPayloadEnvelope]
    payload_timeliness_vote: dict[Root, list[Boolean | None]]
    payload_data_availability_vote: dict[Root, list[Boolean | None]]
    # [New in PQ]
    pre_upgrade_block_states: dict[Root, heze.BeaconState]
```

### Modified `get_forkchoice_store`

*[Modified in PQ:EIP8530]*

```python
def get_forkchoice_store(anchor_state: BeaconState, anchor_block: BeaconBlock) -> Store:
    assert anchor_block.state_root == hash_tree_root(anchor_state)
    anchor_root = hash_tree_root(anchor_block)
    anchor_epoch = get_current_epoch(anchor_state)
    justified_checkpoint = Checkpoint(epoch=anchor_epoch, root=anchor_root)
    finalized_checkpoint = Checkpoint(epoch=anchor_epoch, root=anchor_root)
    genesis_time_ms = seconds_to_milliseconds(anchor_state.genesis_time)
    return Store(
        time_ms=compute_time_at_slot_ms(genesis_time_ms, anchor_state.slot),
        genesis_time_ms=genesis_time_ms,
        justified_checkpoint=justified_checkpoint,
        finalized_checkpoint=finalized_checkpoint,
        unrealized_justified_checkpoint=justified_checkpoint,
        unrealized_finalized_checkpoint=finalized_checkpoint,
        proposer_boost_root=Root(),
        equivocating_indices=set(),
        blocks={anchor_root: anchor_block.copy()},
        block_states={anchor_root: anchor_state.copy()},
        block_timeliness={anchor_root: [True, True]},
        checkpoint_states={justified_checkpoint: anchor_state.copy()},
        latest_messages={},
        unrealized_justifications={anchor_root: justified_checkpoint},
        payloads={},
        # [Modified in PQ:EIP8530]
        payload_timeliness_vote={anchor_root: [None] * PTC_SIZE_PQ},
        # [Modified in PQ:EIP8530]
        payload_data_availability_vote={anchor_root: [None] * PTC_SIZE_PQ},
        # [New in PQ]
        pre_upgrade_block_states={},
    )
```

### New `upgrade_state_for_fork_choice`

*[New in PQ]*

*Note*: A Heze state is processed by Heze up to the start of the upgrade epoch,
as a node processes slots across the upgrade, and upgraded there.

```python
def upgrade_state_for_fork_choice(pre: heze.BeaconState) -> BeaconState:
    """
    Return the upgrade of ``pre``, a state from before the upgrade.
    """
    state = pre.copy()
    slot = compute_start_slot_at_epoch(PQ_FORK_EPOCH)
    if state.slot < slot:
        heze.process_slots(state, slot)
    return upgrade_to_pq(state)
```

### New `upgrade_store_states`

*[New in PQ]*

*Note*: Checkpoint and block states from before the upgrade are upgraded in the
upgrade epoch, and a block state's Heze state is kept in
`pre_upgrade_block_states`.

```python
def upgrade_store_states(store: Store) -> None:
    """
    Replace each state of ``store`` from before the upgrade with its upgrade.
    """
    for checkpoint, state in store.checkpoint_states.items():
        if state.fork.current_version != PQ_FORK_VERSION:
            pre = heze.BeaconState.decode_bytes(state.encode_bytes())
            store.checkpoint_states[checkpoint] = upgrade_state_for_fork_choice(pre)
    for root, state in store.block_states.items():
        if state.fork.current_version != PQ_FORK_VERSION:
            pre = heze.BeaconState.decode_bytes(state.encode_bytes())
            store.pre_upgrade_block_states[root] = pre
            store.block_states[root] = upgrade_state_for_fork_choice(pre)
```

### New `process_pre_upgrade_block`

*[New in PQ]*

```python
def process_pre_upgrade_block(store: Store, signed_block: SignedBeaconBlock) -> BeaconState:
    """
    Process ``signed_block``, a block from before the upgrade, with Heze, store
    its Heze post-state, and return that post-state upgraded.
    """
    block = signed_block.message
    pre = store.pre_upgrade_block_states[block.parent_root].copy()
    heze_block = heze.SignedBeaconBlock.decode_bytes(signed_block.encode_bytes())
    heze.state_transition(pre, heze_block, validate_result=True)
    store.pre_upgrade_block_states[hash_tree_root(block)] = pre
    return upgrade_state_for_fork_choice(pre)
```

### Modified `update_checkpoints`

*[Modified in PQ]*

```python
def update_checkpoints(
    store: Store, justified_checkpoint: Checkpoint, finalized_checkpoint: Checkpoint
) -> None:
    """
    Update checkpoints in store if necessary
    """
    # Update justified checkpoint
    if justified_checkpoint.epoch > store.justified_checkpoint.epoch:
        store.justified_checkpoint = justified_checkpoint
        # [New in PQ]
        # Attestations with a target before the upgrade are rejected, so they
        # cannot store the state of a justified checkpoint before it
        store_target_checkpoint_state(store, justified_checkpoint)

    # Update finalized checkpoint
    if finalized_checkpoint.epoch > store.finalized_checkpoint.epoch:
        store.finalized_checkpoint = finalized_checkpoint
```

### Modified `compute_shuffling_lookahead_start_slot`

*[Modified in PQ]*

*Note*: The upgrade draws the proposers and attesting set of its epoch from the
state at its start, so their dependent block is the last block before the
upgrade.

```python
def compute_shuffling_lookahead_start_slot(epoch: Epoch) -> Slot:
    # [New in PQ]
    if epoch == PQ_FORK_EPOCH and PQ_FORK_EPOCH != GENESIS_EPOCH:
        return compute_start_slot_at_epoch(epoch)
    lookahead_epoch = saturating_sub(epoch, MIN_SEED_LOOKAHEAD)
    return compute_start_slot_at_epoch(lookahead_epoch)
```

### Modified `get_proposer_head`

*[Modified in PQ]*

*Note*: The proposer of the first slot of the upgrade epoch builds on the head,
since `update_proposer_boost_root` would not boost a block on its parent.

```python
def get_proposer_head(store: Store, head_node: ForkChoiceNode, slot: Slot) -> ForkChoiceNode:
    # [New in PQ]
    # A block of the upgrade epoch's first slot on the head's parent
    # would not be boosted, see `compute_shuffling_lookahead_start_slot`
    if slot == compute_start_slot_at_epoch(PQ_FORK_EPOCH) and PQ_FORK_EPOCH != GENESIS_EPOCH:
        return head_node
    head_block = store.blocks[head_node.root]
    parent_root = head_block.parent_root
    parent_block = store.blocks[parent_root]
    # [Modified in Gloas:EIP7732]
    parent_payload_status = get_parent_payload_status(store, head_block)
    parent_node = ForkChoiceNode(root=parent_root, payload_status=parent_payload_status)

    # Only re-org the head block if it arrived later than the attestation deadline.
    head_late = is_head_late(store, head_node.root)

    # Ensure that the FFG information of the new head will be competitive with the current head.
    ffg_competitive = is_ffg_competitive(store, head_node.root, parent_root)

    # Do not re-org if the chain is not finalizing with acceptable frequency.
    finalization_ok = is_finalization_ok(store, slot)

    # Only re-org if we are proposing on-time.
    proposing_on_time = is_proposing_on_time(store)

    # Only re-org a single slot at most.
    parent_slot_ok = parent_block.slot + 1 == head_block.slot
    current_time_ok = head_block.slot + 1 == slot
    single_slot_reorg = parent_slot_ok and current_time_ok

    # Check that the head has few enough votes to be overpowered by our proposer boost.
    assert store.proposer_boost_root != head_node.root  # ensure boost has worn off
    head_weak = is_head_weak(store, head_node.root)

    # Check that the missing votes are assigned to the parent and not being hoarded.
    parent_strong = is_parent_strong(store, head_node.root)

    # Re-org more aggressively if there is a proposer equivocation in the previous slot.
    proposer_equivocation = is_proposer_equivocation(store, head_node.root)

    if all([
        head_late,
        ffg_competitive,
        finalization_ok,
        proposing_on_time,
        single_slot_reorg,
        head_weak,
        parent_strong,
    ]):
        # We can re-org the current head by building upon its parent node.
        return parent_node
    elif all([head_weak, current_time_ok, proposer_equivocation]):
        return parent_node
    else:
        return head_node
```

### Modified `validate_on_attestation`

*[Modified in PQ]*

```python
def validate_on_attestation(store: Store, attestation: Attestation, is_from_block: bool) -> None:
    target = attestation.data.target

    # [New in PQ]
    # Attestations with a target before the upgrade are not considered
    assert target.epoch >= PQ_FORK_EPOCH

    # If the given attestation is not from a beacon block message,
    # we have to check the target epoch scope.
    if not is_from_block:
        validate_target_epoch_against_current_time(store, attestation)

    # Check that the epoch number and slot number are matching.
    assert target.epoch == compute_epoch_at_slot(attestation.data.slot)

    # Attestation target must be for a known block. If target block
    # is unknown, delay consideration until block is found.
    assert target.root in store.blocks

    # Attestations must be for a known block. If block
    # is unknown, delay consideration until the block is found.
    assert attestation.data.beacon_block_root in store.blocks
    # Attestations must not be for blocks in the future.
    # If not, the attestation should not be considered.
    block_slot = store.blocks[attestation.data.beacon_block_root].slot
    assert block_slot <= attestation.data.slot

    assert attestation.data.index in [0, 1]
    if block_slot == attestation.data.slot:
        assert attestation.data.index == 0
    # If attesting for a full node, the payload must be known
    if attestation.data.index == 1:
        assert is_payload_verified(store, attestation.data.beacon_block_root)

    # LMD vote must be consistent with FFG vote target
    assert target.root == get_checkpoint_block(
        store, attestation.data.beacon_block_root, target.epoch
    )

    # Attestations can only affect the fork-choice of subsequent slots.
    # Delay consideration in the fork-choice until their slot is in the past.
    assert get_current_slot(store) >= attestation.data.slot + 1
```

### New `has_payload_vote_margin`

*[New in PQ]*

```python
def has_payload_vote_margin(votes: Sequence[Boolean | None]) -> bool:
    """
    Return whether the votes in favor exceed those against by more than
    ``PROPOSER_SCORE_BOOST`` percent of ``votes``.
    """
    score = 0
    for vote in votes:
        if vote is None:
            continue
        if vote:
            score += 1
        else:
            score -= 1
    return score > len(votes) * PROPOSER_SCORE_BOOST // 100
```

### Modified `should_extend_payload`

*[Modified in PQ]*

*Note*: Blocks no longer carry PTC votes, so a PTC member can equivocate to
overrule a proposer that built on the empty payload. The PTC view therefore
overrules the proposer only with a margin, see `has_payload_vote_margin`.

```python
def should_extend_payload(store: Store, root: Root) -> bool:
    assert store.blocks[root].slot + 1 == get_current_slot(store)
    if not is_payload_verified(store, root):
        return False
    proposer_root = store.proposer_boost_root
    payload_is_timely = (
        payload_timeliness(store, root, timely=True)
        # [New in PQ]
        and has_payload_vote_margin(store.payload_timeliness_vote[root])
    )
    payload_data_is_available = (
        payload_data_availability(store, root, available=True)
        # [New in PQ]
        and has_payload_vote_margin(store.payload_data_availability_vote[root])
    )
    return (
        (payload_is_timely and payload_data_is_available)
        or proposer_root == Root()
        or store.blocks[proposer_root].parent_root != root
        or is_parent_node_full(store, store.blocks[proposer_root])
    )
```

### New `get_fork_choice_indices`

*[New in PQ]*

*Note*: Fork choice counts the latest messages of the core only.

```python
def get_fork_choice_indices(state: BeaconState) -> set[ValidatorIndex]:
    """
    Return the validators whose latest messages fork choice counts: the core of
    the epoch of ``state``.
    """
    return set(get_attesting_set(state, get_current_epoch(state)).core)
```

### New `is_after_upgrade_first_slot`

*[New in PQ]*

```python
def is_after_upgrade_first_slot(store: Store) -> bool:
    """
    Return whether the store is past the first slot of the upgrade epoch.
    """
    return get_current_slot(store) > compute_start_slot_at_epoch(PQ_FORK_EPOCH)
```

### New `is_message_before_upgrade`

*[New in PQ]*

*Note*: From the second slot of the upgrade epoch, a latest message whose target
epoch is before the upgrade carries no weight; `validate_on_attestation` refuses
such votes from the first. Its validator may have left the chain's sets in the
blocks after the justified block, and it has no vote of the upgrade epoch yet to
replace the message. In the first slot no vote of the upgrade epoch exists, so
dropping them then would leave every block without weight and let the tie-break
pick among the branches of the epoch before; they count until then, as the votes
of the upgrade epoch's first slot arrive.

```python
def is_message_before_upgrade(store: Store, index: ValidatorIndex) -> bool:
    """
    Return whether the latest message of ``index`` has a target epoch before
    the upgrade while the store is past the upgrade epoch's first slot.
    """
    return (
        is_after_upgrade_first_slot(store)
        and get_latest_message_epoch(store.latest_messages[index]) < PQ_FORK_EPOCH
    )
```

### New `get_attestation_score_by_target`

*[New in PQ]*

*Note*: From the second slot of the upgrade epoch until the justified checkpoint
reaches it, the justified state holds the sets of a state from before the
upgrade, which can miss everything the blocks after the justified block changed.
A vote of the upgrade epoch or later is then weighed by its own target
checkpoint state, which `on_attestation` stored when it took the vote: the vote
counts if fork choice counts its validator in that state, the core of the vote's
epoch, and it is not slashed there, at its effective balance there.

```python
def get_attestation_score_by_target(store: Store, node: ForkChoiceNode) -> Gwei:
    """
    Return the weight of the votes of the upgrade epoch or later that support
    ``node``, each weighed by its target checkpoint state.
    """
    score = Gwei(0)
    for index, message in store.latest_messages.items():
        epoch = get_latest_message_epoch(message)
        if epoch < PQ_FORK_EPOCH or index in store.equivocating_indices:
            continue
        if not is_ancestor(store, get_supported_node(store, message), node):
            continue
        target_state = store.checkpoint_states[get_checkpoint_for_block(store, message.root, epoch)]
        validator = target_state.validators[index]
        if index in get_fork_choice_indices(target_state) and not validator.slashed:
            score += validator.effective_balance
    return score
```

### Modified `get_attestation_score`

*[Modified in PQ]*

```python
def get_attestation_score(store: Store, node: ForkChoiceNode, state: BeaconState) -> Gwei:
    # [New in PQ]
    if is_after_upgrade_first_slot(store) and store.justified_checkpoint.epoch < PQ_FORK_EPOCH:
        return get_attestation_score_by_target(store, node)
    unslashed_and_active_indices = [
        index
        # [Modified in PQ]
        for index in get_fork_choice_indices(state)
        if not state.validators[index].slashed
    ]
    return Gwei(
        sum(
            state.validators[index].effective_balance
            for index in unslashed_and_active_indices
            if (
                index in store.latest_messages
                and index not in store.equivocating_indices
                # [New in PQ]
                and not is_message_before_upgrade(store, index)
                and is_ancestor(
                    store, get_supported_node(store, store.latest_messages[index]), node
                )
            )
        )
    )
```

### Modified `calculate_committee_fraction`

*[Modified in PQ]*

*Note*: The fraction is of the stake of the core, whose votes fork choice
counts.

```python
def calculate_committee_fraction(state: BeaconState, committee_percent: Uint64) -> Gwei:
    unslashed_and_active_indices: set[ValidatorIndex] = set()
    # [Modified in PQ]
    for index in get_fork_choice_indices(state):
        if not state.validators[index].slashed:
            unslashed_and_active_indices.add(index)
    total_balance = get_total_balance(state, unslashed_and_active_indices)
    committee_weight = total_balance // Uint64(SLOTS_PER_EPOCH)
    return (committee_weight * committee_percent) // 100
```

### Modified `is_head_weak`

*[Modified in PQ]*

```python
def is_head_weak(store: Store, head_root: Root) -> bool:
    # Calculate weight threshold for weak head
    justified_state = store.checkpoint_states[store.justified_checkpoint]
    reorg_threshold = calculate_committee_fraction(justified_state, REORG_HEAD_WEIGHT_THRESHOLD)

    # Compute head weight including equivocations
    head_state = store.block_states[head_root]
    head_block = store.blocks[head_root]
    epoch = compute_epoch_at_slot(head_block.slot)
    head_node = ForkChoiceNode(root=head_root, payload_status=PAYLOAD_STATUS_PENDING)
    head_weight = get_attestation_score(store, head_node, justified_state)
    # [New in PQ]
    voters = get_fork_choice_indices(justified_state)
    # No validator attests before the upgrade
    committee_count = (
        0 if epoch < PQ_FORK_EPOCH else get_committee_count_per_slot(head_state, epoch)
    )
    for index in range(committee_count):
        committee = get_beacon_committee(head_state, head_block.slot, CommitteeIndex(index))
        head_weight += Gwei(
            sum(
                justified_state.validators[index].effective_balance
                for index in committee
                # [Modified in PQ]
                if index in store.equivocating_indices and index in voters
            )
        )

    return head_weight < reorg_threshold
```

### Modified `get_slot_committee`

*[Modified in PQ]*

*Note*: A state holds only three epochs of attesting sets, so the committees of
a slot are read from the head's ancestor at that slot, processed to the slot's
epoch if needed. Slots before the upgrade read as empty from upgraded states, so
a client should not fast-confirm a block across the upgrade until the justified
checkpoint reaches the upgrade epoch.

```python
def get_slot_committee(store: Store, slot: Slot) -> set[ValidatorIndex]:
    """
    Return participants of all committees in ``slot``.
    """
    # [Modified in PQ]
    epoch = compute_epoch_at_slot(slot)
    # No validator attests before the upgrade
    if epoch < PQ_FORK_EPOCH:
        return set()
    ancestor = get_ancestor(store, get_head(store), slot)
    shuffling_source = store.block_states[ancestor.root]
    if get_current_epoch(shuffling_source) < epoch:
        shuffling_source = shuffling_source.copy()
        process_slots(shuffling_source, compute_start_slot_at_epoch(epoch))
    committees_count = get_committee_count_per_slot(shuffling_source, epoch)
    participants: set[ValidatorIndex] = set()
    for i in range(committees_count):
        participants.update(get_beacon_committee(shuffling_source, slot, CommitteeIndex(i)))
    return participants
```

### Modified `get_node_support_between_slots`

*[Modified in PQ]*

*Note*: Only validators whose votes fork choice counts are included.

```python
def get_node_support_between_slots(
    store: Store,
    balance_source: BeaconState,
    nodes: set[ForkChoiceNode],
    start_slot: Slot,
    end_slot: Slot,
) -> Gwei:
    """
    Return support of any of the ``nodes`` by validators assigned to slots
    between ``start_slot`` and ``end_slot`` (inclusive of both).
    """
    participants: set[ValidatorIndex] = set()
    for slot in range(start_slot, end_slot + 1):
        participants.update(get_slot_committee(store, Slot(slot)))

    # [Modified in PQ]
    # Keep validators whose votes fork choice counts, also filter out slashed validators
    voters = get_fork_choice_indices(balance_source)
    unslashed_and_active_indices = [
        index
        for index in participants
        if not balance_source.validators[index].slashed and index in voters
    ]

    return Gwei(
        sum(
            balance_source.validators[index].effective_balance
            for index in unslashed_and_active_indices
            # Check that validator has voted in the support of any of the nodes
            # and has not been slashed
            if (
                index in store.latest_messages
                # [New in PQ]
                and not is_message_before_upgrade(store, index)
                and get_supported_node(store, store.latest_messages[index]) in nodes
                and index not in store.equivocating_indices
            )
        )
    )
```

### Modified `compute_committee_weight_between_slots`

*[Modified in PQ]*

*Note*: The shortcut for a whole epoch is removed, since the epoch's total
includes the orbit.

```python
def compute_committee_weight_between_slots(
    store: Store, balance_source: BeaconState, start_slot: Slot, end_slot: Slot
) -> Gwei:
    """
    Compute total weight of committees
    between ``start_slot`` and ``end_slot`` (inclusive of both).
    """

    # Sanity check
    if start_slot > end_slot:
        return Gwei(0)

    # [Modified in PQ]
    # Removed the shortcut for a range that covers an entire epoch

    # Get indices of validators assigned to committees between the slots
    participants: set[ValidatorIndex] = set()
    for slot in range(start_slot, end_slot + 1):
        participants.update(get_slot_committee(store, Slot(slot)))

    # [Modified in PQ]
    # Keep the validators whose votes fork choice counts
    voters = get_fork_choice_indices(balance_source)
    active_participants = participants & voters

    # Return total balance of the participants
    return get_total_balance(balance_source, active_participants)
```

### Modified `get_equivocation_score`

*[Modified in PQ]*

```python
def get_equivocation_score(
    store: Store,
    balance_source: BeaconState,
    start_slot: Slot,
    end_slot: Slot,
) -> Gwei:
    """
    Return total weight of equivocating participants of all committees
    in the slots between ``start_slot`` and ``end_slot`` (inclusive of both).
    """
    committee_indices: set[ValidatorIndex] = set()
    for slot in range(start_slot, end_slot + 1):
        committee_indices.update(get_slot_committee(store, Slot(slot)))

    # [Modified in PQ]
    # Keep equivocating validators whose votes fork choice counts
    voters = get_fork_choice_indices(balance_source)
    active_equivocating_indices = [
        index
        for index in committee_indices.intersection(store.equivocating_indices)
        if index in voters
    ]

    return Gwei(
        sum(
            balance_source.validators[index].effective_balance
            for index in active_equivocating_indices
        )
    )
```

### Modified `get_current_target_score`

*[Modified in PQ]*

*Note*: Justification counts the core only, so fast confirmation's FFG estimates
count the core only.

```python
def get_current_target_score(store: Store) -> Gwei:
    """
    Return the estimate of FFG support of the current epoch target by using LMD-GHOST votes.
    """
    target = get_current_target(store)
    state = get_pulled_up_head_state(store)
    unslashed_and_active_indices = [
        index
        # [Modified in PQ]
        for index in get_attesting_set(state, get_current_epoch(state)).core
        if not state.validators[index].slashed
    ]
    return Gwei(
        sum(
            state.validators[index].effective_balance
            for index in unslashed_and_active_indices
            if (
                index in store.latest_messages
                and index not in store.equivocating_indices
                and target
                == get_checkpoint_for_block(
                    store,
                    store.latest_messages[index].root,
                    get_latest_message_epoch(store.latest_messages[index]),
                )
            )
        )
    )
```

### New `get_core_participants_till_now`

*[New in PQ]*

```python
def get_core_participants_till_now(
    store: Store, balance_source: BeaconState
) -> set[ValidatorIndex]:
    """
    Return the core validators of the committees of the current epoch up to,
    but excluding, the current slot.
    """
    current_slot = get_current_slot(store)
    current_epoch = compute_epoch_at_slot(current_slot)
    participants: set[ValidatorIndex] = set()
    for slot in range(compute_start_slot_at_epoch(current_epoch), current_slot):
        participants.update(get_slot_committee(store, Slot(slot)))
    return participants & set(get_attesting_set(balance_source, current_epoch).core)
```

### Modified `compute_honest_ffg_support_for_current_target`

*[Modified in PQ]*

```python
def compute_honest_ffg_support_for_current_target(store: Store) -> Gwei:
    """
    Compute honest FFG support of the current epoch target.
    """
    balance_source = get_pulled_up_head_state(store)
    # [Modified in PQ]
    total_core_balance = get_total_core_balance(balance_source)

    # Compute FFG support for the target
    ffg_support_for_checkpoint = get_current_target_score(store)

    # [Modified in PQ]
    core_participants = get_core_participants_till_now(store, balance_source)

    # Compute the total FFG weight up to, but excluding, the current slot
    ffg_weight_till_now = Gwei(
        sum(balance_source.validators[index].effective_balance for index in core_participants)
    )

    # Compute remaining honest FFG weight
    remaining_ffg_weight = total_core_balance - ffg_weight_till_now
    remaining_honest_ffg_weight = (
        remaining_ffg_weight // 100 * (100 - CONFIRMATION_BYZANTINE_THRESHOLD)
    )

    # [Modified in PQ]
    # Compute potential adversarial weight, discounting equivocating validators
    equivocation_score = Gwei(
        sum(
            balance_source.validators[index].effective_balance
            for index in core_participants & store.equivocating_indices
        )
    )
    adversarial_weight = saturating_sub(
        ffg_weight_till_now // 100 * CONFIRMATION_BYZANTINE_THRESHOLD, equivocation_score
    )

    # Compute min honest FFG support
    min_honest_ffg_support = saturating_sub(ffg_support_for_checkpoint, adversarial_weight)

    return min_honest_ffg_support + remaining_honest_ffg_weight
```

### Modified `will_no_conflicting_checkpoint_be_justified`

*[Modified in PQ]*

```python
def will_no_conflicting_checkpoint_be_justified(store: Store) -> bool:
    """
    Return ``True`` if and only if no checkpoint conflicting with the current target can ever be justified.
    """

    # If the target is unrealized justified then no conflicting checkpoint can be justified
    if get_current_target(store) == store.unrealized_justified_checkpoint:
        return True

    state = get_pulled_up_head_state(store)
    # [Modified in PQ]
    total_core_balance = get_total_core_balance(state)
    honest_ffg_support = compute_honest_ffg_support_for_current_target(store)
    return 3 * honest_ffg_support > 1 * total_core_balance
```

### Modified `will_current_target_be_justified`

*[Modified in PQ]*

```python
def will_current_target_be_justified(store: Store) -> bool:
    """
    Return ``True`` if and only if the current target will eventually be justified.
    """
    state = get_pulled_up_head_state(store)
    # [Modified in PQ]
    total_core_balance = get_total_core_balance(state)
    honest_ffg_support = compute_honest_ffg_support_for_current_target(store)
    return 3 * honest_ffg_support >= 2 * total_core_balance
```
