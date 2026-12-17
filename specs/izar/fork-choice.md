# Izar -- Fork Choice

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Handlers](#handlers)
  - [Modified `on_block`](#modified-on_block)
  - [Modified `on_payload_attestation_message`](#modified-on_payload_attestation_message)
- [Helpers](#helpers)
  - [Modified `get_forkchoice_store`](#modified-get_forkchoice_store)
  - [Modified `get_checkpoint_state`](#modified-get_checkpoint_state)
  - [Modified `get_attestation_score`](#modified-get_attestation_score)
  - [Modified `update_latest_messages`](#modified-update_latest_messages)

<!-- mdformat-toc end -->

## Introduction

This is the modification of the fork-choice accompanying the Izar upgrade.

Blocks no longer carry payload attestations, so the votes of the payload
timeliness committee reach fork choice only from the wire.

## Handlers

### Modified `on_block`

*[Modified in Izar:EIP8530]*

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

    # Make a copy of the state to avoid mutability issues
    state = store.block_states[block.parent_root].copy()

    # Check the block is valid and compute the post-state
    state_transition(state, signed_block, validate_result=True)

    # Compute head before applying the block
    head = get_head(store)
    # Add new block to the store
    store.blocks[block_root] = block
    # Add new state for this block to the store
    store.block_states[block_root] = state
    # Add a new PTC voting for this block to the store
    # [Modified in Izar]
    store.payload_timeliness_vote[block_root] = [None] * PTC_SIZE_IZAR
    # [Modified in Izar]
    store.payload_data_availability_vote[block_root] = [None] * PTC_SIZE_IZAR

    # [Modified in Izar:EIP8530]
    # Removed `notify_ptc_messages`

    record_block_timeliness(store, block_root)
    update_proposer_boost_root(store, head.root, block_root)

    # Update checkpoints in store if necessary
    update_checkpoints(store, state.current_justified_checkpoint, state.finalized_checkpoint)

    # Eagerly compute unrealized justification and finality.
    compute_pulled_up_tip(store, block_root)
```

### Modified `on_payload_attestation_message`

*[Modified in Izar:EIP8530]*

*Note*: The signature is checked with `xmss_verify`, since
`IndexedPayloadAttestation` is deprecated.

```python
def on_payload_attestation_message(
    store: Store,
    ptc_message: PayloadAttestationMessage,
    # [Modified in Izar:EIP8530]
    # Removed `is_from_block`
) -> None:
    """
    Run ``on_payload_attestation_message`` upon receiving a new payload
    attestation message directly on the wire.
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

    # Check that the attestation is for the current slot
    assert data.slot == get_current_slot(store)
    # Verify the signature
    # [Modified in Izar:EIP8530]
    domain = get_domain(state, DOMAIN_PTC_ATTESTER, compute_epoch_at_slot(data.slot))
    signing_root = compute_signing_root(data, domain)
    pubkey = get_validator_xmss_pubkey(state.validators[ptc_message.validator_index])
    assert xmss_verify(pubkey, signing_root, ptc_message.signature)

    # Update the votes for the block
    payload_timeliness_vote = store.payload_timeliness_vote[data.beacon_block_root]
    payload_data_availability_vote = store.payload_data_availability_vote[data.beacon_block_root]
    for ptc_index in ptc_indices:
        payload_timeliness_vote[ptc_index] = data.payload_present
        payload_data_availability_vote[ptc_index] = data.blob_data_available
```

## Helpers

### Modified `get_forkchoice_store`

*[Modified in Izar]*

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
        # [Modified in Izar]
        payload_timeliness_vote={anchor_root: [None] * PTC_SIZE_IZAR},
        # [Modified in Izar]
        payload_data_availability_vote={anchor_root: [None] * PTC_SIZE_IZAR},
    )
```

### Modified `get_checkpoint_state`

*[Modified in Izar:V-early]*

*Note*: Until a checkpoint at or after the upgrade is justified, the justified
checkpoint state is a Heze state, in which every frozen validator is still
active. Fork choice reads it through `get_checkpoint_state` for the weights of
votes, the proposer boost, the re-org thresholds of `is_head_weak` and
`is_parent_strong`, and the keys of `on_attester_slashing`. For a checkpoint
from before the upgrade, the state is therefore its block state advanced across
the upgrade to `IZAR_FORK_EPOCH`, in which only live validators are active, and
cached under `(IZAR_FORK_EPOCH, checkpoint.root)`, as `get_head_state` does. The
proposer boost is then `PROPOSER_SCORE_BOOST` percent of a slot's share of the
live stake, as after the first justification after the upgrade, rather than of
the Heze stake, which can exceed the stake of all live validators.

*Note*: The live set of the advanced state is the one that the justified block's
own chain would select. It differs from that of a branch of the head only by
validators whose registration was finalized, or that exited or were slashed,
between the justified block and the upgrade.

```python
def get_checkpoint_state(store: Store, checkpoint: Checkpoint) -> BeaconState:
    # [New in Izar:V-early]
    if checkpoint.epoch < IZAR_FORK_EPOCH:
        checkpoint = Checkpoint(epoch=IZAR_FORK_EPOCH, root=checkpoint.root)
        store_target_checkpoint_state(store, checkpoint)
    return store.checkpoint_states[checkpoint]
```

### Modified `get_attestation_score`

*[Modified in Izar:V-early]*

*Note*: A latest message from before the upgrade is signed with BLS, so it does
not count, even from a live validator. The state that fork choice passes is from
the upgrade epoch or later, see `get_checkpoint_state`, so frozen validators are
not active in it and carry no weight.

```python
def get_attestation_score(store: Store, node: ForkChoiceNode, state: BeaconState) -> Gwei:
    # [New in Izar:V-early]
    upgrade_slot = compute_start_slot_at_epoch(IZAR_FORK_EPOCH)
    unslashed_and_active_indices = [
        index
        for index in get_active_validator_indices(state, get_current_epoch(state))
        if not state.validators[index].slashed
    ]
    return Gwei(
        sum(
            state.validators[index].effective_balance
            for index in unslashed_and_active_indices
            if (
                index in store.latest_messages
                and index not in store.equivocating_indices
                # [New in Izar:V-early]
                and store.latest_messages[index].slot >= upgrade_slot
                and is_ancestor(
                    store, get_supported_node(store, store.latest_messages[index]), node
                )
            )
        )
    )
```

### Modified `update_latest_messages`

*[Modified in Izar:V-early]*

*Note*: An attestation for a slot before the upgrade can still be included in a
block after it, with XMSS signatures from live validators, but it never becomes
a latest message.

```python
def update_latest_messages(
    store: Store, attesting_indices: Sequence[ValidatorIndex], attestation: Attestation
) -> None:
    slot = attestation.data.slot
    # [New in Izar:V-early]
    if slot < compute_start_slot_at_epoch(IZAR_FORK_EPOCH):
        return
    beacon_block_root = attestation.data.beacon_block_root
    payload_present = attestation.data.index == 1
    non_equivocating_attesting_indices = [
        index for index in attesting_indices if index not in store.equivocating_indices
    ]
    for i in non_equivocating_attesting_indices:
        if i not in store.latest_messages or slot > store.latest_messages[i].slot:
            store.latest_messages[i] = LatestMessage(
                slot=slot,
                root=beacon_block_root,
                payload_present=payload_present,
            )
```
