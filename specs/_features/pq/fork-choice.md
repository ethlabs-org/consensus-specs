# PQ -- Fork Choice

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Helpers](#helpers)
  - [Modified `get_checkpoint_state`](#modified-get_checkpoint_state)
  - [Modified `validate_on_attestation`](#modified-validate_on_attestation)
  - [New `has_payload_vote_margin`](#new-has_payload_vote_margin)
  - [Modified `should_extend_payload`](#modified-should_extend_payload)
  - [Modified `get_slot_committee`](#modified-get_slot_committee)

<!-- mdformat-toc end -->

## Introduction

This is the modification of the fork choice accompanying the PQ upgrade.

Fork choice and fast confirmation count the votes of the core only. Pre-upgrade
blocks and checkpoints keep their pre-upgrade states; for a checkpoint from
before the upgrade, `get_checkpoint_state` advances its block state to the
upgrade epoch and caches it there.

## Helpers

### Modified `get_checkpoint_state`

*[Modified in PQ:EIP8558]*

*Note*: If `checkpoint` is from before the upgrade, its state is obtained by
advancing `checkpoint.root` to `PQ_FORK_EPOCH` (crossing the upgrade inside
`process_slots`) and cached under `(PQ_FORK_EPOCH, checkpoint.root)`.

```python
def get_checkpoint_state(store: Store, checkpoint: Checkpoint) -> BeaconState:
    # [New in PQ:EIP8558]
    if checkpoint.epoch < PQ_FORK_EPOCH:
        checkpoint = Checkpoint(epoch=PQ_FORK_EPOCH, root=checkpoint.root)
        store_target_checkpoint_state(store, checkpoint)
    return store.checkpoint_states[checkpoint]
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def get_checkpoint_state(store: Store, checkpoint: Checkpoint) -> BeaconState:
+    if checkpoint.epoch < PQ_FORK_EPOCH:
+        checkpoint = Checkpoint(epoch=PQ_FORK_EPOCH, root=checkpoint.root)
+        store_target_checkpoint_state(store, checkpoint)
     return store.checkpoint_states[checkpoint]
```

</details>

### Modified `validate_on_attestation`

*[Modified in PQ:EIP8558]*

```python
def validate_on_attestation(store: Store, attestation: Attestation, is_from_block: bool) -> None:
    target = attestation.data.target

    # [New in PQ:EIP8558]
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

<details>
<summary>Diff from Gloas</summary>

```diff
 def validate_on_attestation(store: Store, attestation: Attestation, is_from_block: bool) -> None:
     target = attestation.data.target
+
+    assert target.epoch >= PQ_FORK_EPOCH

     if not is_from_block:
         validate_target_epoch_against_current_time(store, attestation)

     assert target.epoch == compute_epoch_at_slot(attestation.data.slot)

     assert target.root in store.blocks

     assert attestation.data.beacon_block_root in store.blocks
     block_slot = store.blocks[attestation.data.beacon_block_root].slot
     assert block_slot <= attestation.data.slot

     assert attestation.data.index in [0, 1]
     if block_slot == attestation.data.slot:
         assert attestation.data.index == 0
     if attestation.data.index == 1:
         assert is_payload_verified(store, attestation.data.beacon_block_root)

     assert target.root == get_checkpoint_block(
         store, attestation.data.beacon_block_root, target.epoch
     )

     assert get_current_slot(store) >= attestation.data.slot + 1
```

</details>

### New `has_payload_vote_margin`

*[New in PQ:EIP8558]*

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

*[Modified in PQ:EIP8558]*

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
        # [New in PQ:EIP8558]
        and has_payload_vote_margin(store.payload_timeliness_vote[root])
    )
    payload_data_is_available = (
        payload_data_availability(store, root, available=True)
        # [New in PQ:EIP8558]
        and has_payload_vote_margin(store.payload_data_availability_vote[root])
    )
    return (
        (payload_is_timely and payload_data_is_available)
        or proposer_root == Root()
        or store.blocks[proposer_root].parent_root != root
        or is_parent_node_full(store, store.blocks[proposer_root])
    )
```

<details>
<summary>Diff from Gloas</summary>

```diff
 def should_extend_payload(store: Store, root: Root) -> bool:
     assert store.blocks[root].slot + 1 == get_current_slot(store)
     if not is_payload_verified(store, root):
         return False
     proposer_root = store.proposer_boost_root
-    payload_is_timely = payload_timeliness(store, root, timely=True)
-    payload_data_is_available = payload_data_availability(store, root, available=True)
+    payload_is_timely = (
+        payload_timeliness(store, root, timely=True)
+        and has_payload_vote_margin(store.payload_timeliness_vote[root])
+    )
+    payload_data_is_available = (
+        payload_data_availability(store, root, available=True)
+        and has_payload_vote_margin(store.payload_data_availability_vote[root])
+    )
     return (
         (payload_is_timely and payload_data_is_available)
         or proposer_root == Root()
         or store.blocks[proposer_root].parent_root != root
         or is_parent_node_full(store, store.blocks[proposer_root])
     )
```

</details>

### Modified `get_slot_committee`

*[Modified in PQ:EIP8558]*

*Note*: A state holds only three epochs of attesting sets, so the committees of
a slot are read from the head's ancestor at that slot, processed to the slot's
epoch if needed.

```python
def get_slot_committee(store: Store, slot: Slot) -> set[ValidatorIndex]:
    """
    Return participants of all committees in ``slot``.
    """
    # [Modified in PQ:EIP8558]
    epoch = compute_epoch_at_slot(slot)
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

<details>
<summary>Diff from Phase0</summary>

```diff
 def get_slot_committee(store: Store, slot: Slot) -> set[ValidatorIndex]:
     """
     Return participants of all committees in ``slot``.
     """
-    head = get_head(store).root
-    shuffling_source = store.block_states[head]
-    committees_count = get_committee_count_per_slot(shuffling_source, compute_epoch_at_slot(slot))
+    epoch = compute_epoch_at_slot(slot)
+    ancestor = get_ancestor(store, get_head(store), slot)
+    shuffling_source = store.block_states[ancestor.root]
+    if get_current_epoch(shuffling_source) < epoch:
+        shuffling_source = shuffling_source.copy()
+        process_slots(shuffling_source, compute_start_slot_at_epoch(epoch))
+    committees_count = get_committee_count_per_slot(shuffling_source, epoch)
     participants: set[ValidatorIndex] = set()
     for i in range(committees_count):
         participants.update(get_beacon_committee(shuffling_source, slot, CommitteeIndex(i)))
     return participants
```

</details>
