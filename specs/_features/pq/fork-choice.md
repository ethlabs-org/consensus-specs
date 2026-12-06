# PQ -- Fork Choice

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Protocols](#protocols)
  - [`ExecutionEngine`](#executionengine)
    - [Modified `notify_forkchoice_updated`](#modified-notify_forkchoice_updated)
- [Handlers](#handlers)
  - [Modified `on_block`](#modified-on_block)
  - [Modified `on_attestation`](#modified-on_attestation)
  - [Modified `on_payload_attestation_message`](#modified-on_payload_attestation_message)
- [Helpers](#helpers)
  - [Modified `calculate_committee_fraction`](#modified-calculate_committee_fraction)
  - [Modified `get_attestation_score`](#modified-get_attestation_score)
  - [Modified `is_head_weak`](#modified-is_head_weak)

<!-- mdformat-toc end -->

## Introduction

This is the modification of the fork-choice accompanying the PQ upgrade.

Blocks no longer carry payload attestations, so the votes of the payload
timeliness committee reach fork choice only from the wire. Attestations no
longer carry a signature, so `on_attestation` no longer checks one.

A latest message weighs its validator's seat weight in the justified checkpoint
state, and proposer boost and the re-org thresholds are fractions of that
state's total seat weight. A validator that enters a seat weighs nothing until
the justified checkpoint reaches its dynasty, and one that leaves keeps its
weight until then, as a new or exiting validator does with its balance.

Attestations are not aggregated, so no topic carries every vote of a slot. A
node sees a slot's votes from the attestation subnets it subscribes to, and the
rest from the next block, which includes them. Fork choice itself is unchanged.
Proposer boost assumes that an honest node weighs all of the previous slot's
votes against the boost, so that a proposer cannot reorg a timely block that the
previous slot's committees voted for. A node that weighs only a fraction `q` of
those votes keeps that protection only while `q` times the honest share of the
committees exceeds `PROPOSER_SCORE_BOOST / 100`: a share of 0.8 needs `q` above
0.5. The bound tightens to `q` times the honest share exceeding
`PROPOSER_SCORE_BOOST / 100` plus the adversarial share when the adversary
withholds its own votes from the subnets and releases them in its block, which
every node sees in full: `q` above 0.75 for a share of 0.8. A node on 2 of 16
subnets sees 1/8 of the votes on average, and none in a slot whose committees
all map to other subnets, which with seats is most slots, since a slot's seat
holders fill only one or two committees. The shares here are of seat weight, and
a vote weighs every seat its validator holds. Honest attesters therefore
subscribe to every attestation subnet, see the
[honest validator guide](./validator.md#attestation-subnet-subscription), which
restores `q` close to 1. The votes in the next block are processed as before, so
a node that misses some on the wire still counts them once the block arrives.

## Protocols

### `ExecutionEngine`

#### Modified `notify_forkchoice_updated`

*[Modified in PQ]*

PQ does not specify the fast confirmation rule, so `safe_block_hash` follows the
justified checkpoint until a later upgrade specifies the rule again. In PQ,
`safe_block_hash` **MUST** be computed as the following. All other semantics of
`notify_forkchoice_updated` and its invocation are inherited from prior forks.

- `safe_block_hash = justified_block_bid.parent_block_hash`.

Where:

- `justified_block = store.blocks[store.justified_checkpoint.root]`,
- `justified_block_bid = justified_block.body.signed_execution_payload_bid.message`.

## Handlers

### Modified `on_block`

*[Modified in PQ:EIP8530]*

```python
def on_block(store: Store, signed_block: SignedBeaconBlock) -> None:
    """
    Run ``on_block`` upon receiving a new block.
    """
    block = signed_block.message
    block_root = hash_tree_root(block)

    if block_root in store.blocks:
        return

    assert block.parent_root in store.block_states

    if is_parent_node_full(store, block):
        assert is_payload_verified(store, block.parent_root)

    current_slot = get_current_slot(store)
    assert current_slot >= block.slot

    finalized_slot = compute_start_slot_at_epoch(store.finalized_checkpoint.epoch)
    assert block.slot > finalized_slot
    finalized_checkpoint_block = get_checkpoint_block(
        store,
        block.parent_root,
        store.finalized_checkpoint.epoch,
    )
    assert store.finalized_checkpoint.root == finalized_checkpoint_block

    state = store.block_states[block.parent_root].copy()

    state_transition(state, signed_block, validate_result=True)

    head = get_head(store)
    store.blocks[block_root] = block
    store.block_states[block_root] = state
    store.payload_timeliness_vote[block_root] = [None] * PTC_SIZE
    store.payload_data_availability_vote[block_root] = [None] * PTC_SIZE

    # [Modified in PQ:EIP8530]
    # Removed `notify_ptc_messages`

    record_block_timeliness(store, block_root)
    update_proposer_boost_root(store, head.root, block_root)

    update_checkpoints(store, state.current_justified_checkpoint, state.finalized_checkpoint)

    compute_pulled_up_tip(store, block_root)
```

### Modified `on_attestation`

*[Modified in PQ:EIP8530]*

*Note*: An attestation carries no signature, so `on_attestation` does not check
one. Gossip validation checks the signature of an attestation from the wire
against the committees of the block it votes for, which are those of its target.
`process_attestation_signatures` verifies the signatures of the attestations in
a block against the committees of that block, so an attestation from a block,
whose root is given as `block_root`, only counts if that block and the target
have the same shuffling for the target epoch. Otherwise, its votes would go to
the target's committee members, who did not sign it.

```python
def on_attestation(
    store: Store,
    attestation: Attestation,
    # [Modified in PQ:EIP8530]
    # Removed `is_from_block`
    # [New in PQ:EIP8530]
    block_root: Root | None = None,
) -> None:
    """
    Run ``on_attestation`` upon receiving a new attestation from either within
    a block or directly on the wire. ``block_root`` is the root of the block
    that includes the attestation, if any.

    An ``attestation`` that is asserted as invalid may be valid at a later time,
    consider scheduling it for later processing in such case.
    """
    # [Modified in PQ:EIP8530]
    validate_on_attestation(store, attestation, block_root is not None)

    # [New in PQ:EIP8530]
    if block_root is not None:
        target = attestation.data.target
        block_dependent_root = get_shuffling_dependent_root(store, block_root, target.epoch)
        target_dependent_root = get_shuffling_dependent_root(store, target.root, target.epoch)
        assert block_dependent_root == target_dependent_root

    store_target_checkpoint_state(store, attestation.data.target)

    target_state = store.checkpoint_states[attestation.data.target]
    # [Modified in PQ:EIP8530]
    attesting_indices = sorted(get_attesting_indices(target_state, attestation))
    assert len(attesting_indices) > 0

    # [Modified in PQ:EIP8530]
    update_latest_messages(store, attesting_indices, attestation)
```

### Modified `on_payload_attestation_message`

*[Modified in PQ:EIP8530]*

*Note*: A payload attestation message now always comes from the wire, so its
slot and signature are always checked. The signature is checked with
`xmss_verify`, since `IndexedPayloadAttestation` is deprecated.

```python
def on_payload_attestation_message(
    store: Store,
    ptc_message: PayloadAttestationMessage,
    # [Modified in PQ:EIP8530]
    # Removed `is_from_block`
) -> None:
    """
    Run ``on_payload_attestation_message`` upon receiving a new payload
    attestation message.
    """
    data = ptc_message.data

    assert data.beacon_block_root in store.block_states
    state = store.block_states[data.beacon_block_root]

    if data.slot != state.slot:
        return

    ptc_indices = []
    ptc = get_ptc(state, data.slot)
    for ptc_index, validator_index in enumerate(ptc):
        if validator_index == ptc_message.validator_index:
            ptc_indices.append(ptc_index)

    assert len(ptc_indices) > 0

    # [Modified in PQ:EIP8530]
    assert data.slot == get_current_slot(store)
    # [New in PQ:EIP8530]
    domain = get_domain(state, DOMAIN_PTC_ATTESTER, compute_epoch_at_slot(data.slot))
    signing_root = compute_signing_root(data, domain)
    pubkey = state.validators[ptc_message.validator_index].pubkey
    # [Modified in PQ:EIP8530]
    assert xmss_verify(pubkey, signing_root, ptc_message.signature)

    payload_timeliness_vote = store.payload_timeliness_vote[data.beacon_block_root]
    payload_data_availability_vote = store.payload_data_availability_vote[data.beacon_block_root]
    for ptc_index in ptc_indices:
        payload_timeliness_vote[ptc_index] = data.payload_present
        payload_data_availability_vote[ptc_index] = data.blob_data_available
```

## Helpers

### Modified `calculate_committee_fraction`

*[Modified in PQ]*

```python
def calculate_committee_fraction(state: BeaconState, committee_percent: Uint64) -> Gwei:
    # [Modified in PQ]
    epoch = get_current_epoch(state)
    seat_weights = get_seat_weights(state, get_seats(state, epoch), epoch)
    total_weight = sum(
        seat_weights[index]
        for index in get_active_validator_indices(state, epoch)
        if not state.validators[index].slashed
    )
    committee_weight = total_weight // Uint64(SLOTS_PER_EPOCH)
    return Gwei((committee_weight * committee_percent) // 100)
```

### Modified `get_attestation_score`

*[Modified in PQ]*

```python
def get_attestation_score(store: Store, node: ForkChoiceNode, state: BeaconState) -> Gwei:
    # [New in PQ]
    epoch = get_current_epoch(state)
    seat_weights = get_seat_weights(state, get_seats(state, epoch), epoch)
    unslashed_and_active_indices = [
        index
        for index in get_active_validator_indices(state, epoch)
        if not state.validators[index].slashed
    ]
    return Gwei(
        sum(
            # [Modified in PQ]
            seat_weights[index]
            for index in unslashed_and_active_indices
            if (
                index in store.latest_messages
                and index not in store.equivocating_indices
                and is_ancestor(
                    store, get_supported_node(store, store.latest_messages[index]), node
                )
            )
        )
    )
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
    justified_epoch = get_current_epoch(justified_state)
    seat_weights = get_seat_weights(
        justified_state, get_seats(justified_state, justified_epoch), justified_epoch
    )
    for index in range(get_committee_count_per_slot(head_state, epoch)):
        committee = get_beacon_committee(head_state, head_block.slot, CommitteeIndex(index))
        head_weight += Gwei(
            sum(
                # [Modified in PQ]
                seat_weights[index]
                for index in committee
                if index in store.equivocating_indices
            )
        )

    return head_weight < reorg_threshold
```
