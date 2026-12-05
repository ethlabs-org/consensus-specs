# PQ -- Fork Choice

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Handlers](#handlers)
  - [Modified `on_block`](#modified-on_block)
  - [Modified `on_attestation`](#modified-on_attestation)
  - [Modified `on_payload_attestation_message`](#modified-on_payload_attestation_message)
- [Helpers](#helpers)
  - [Modified `get_aggregate_due_ms`](#modified-get_aggregate_due_ms)
  - [New `get_aggregation_cutoff_ms`](#new-get_aggregation_cutoff_ms)
  - [New `get_validator_weights`](#new-get_validator_weights)
  - [New `get_total_weight`](#new-get_total_weight)
  - [Modified `calculate_committee_fraction`](#modified-calculate_committee_fraction)
  - [Modified `get_attestation_score`](#modified-get_attestation_score)
  - [Modified `is_head_weak`](#modified-is_head_weak)

<!-- mdformat-toc end -->

## Introduction

This is the modification of the fork-choice accompanying the PQ upgrade.

Blocks no longer carry payload attestations, so the votes of the payload
timeliness committee reach fork choice only from the wire. Attestations no
longer carry a signature, so `on_attestation` no longer checks one.

Only seat holders attest, so fork choice weighs each validator by the seats it
holds in the current epoch of the justified checkpoint state, at one
`EFFECTIVE_BALANCE_INCREMENT` per seat, instead of by its effective balance. The
committee fraction behind proposer boost and the re-org thresholds is measured
against the seats in the same way. A validator that gains a seat weighs nothing
until the justified checkpoint reaches the epoch its seat starts, and one that
loses a seat keeps its weight until then, as activations and exits do today.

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

*[Modified in PQ:EIP8530:Seats]*

*Note*: An attestation carries no signature, so `on_attestation` does not check
one. Gossip validation checks the signature or `proof` of an attestation from
the wire against the committees of the block it votes for, which are those of
its target. `process_stark` proves the signatures of the attestations in a block
against the committees of that block, so an attestation from a block, whose root
is given as `block_root`, only counts if that block and the target have the same
shuffling for the target epoch. Otherwise, its votes would go to the target's
committee members, who did not sign it. The committees of `PQ_FORK_EPOCH` also
depend on the seats drawn at the upgrade, from the state at the end of the epoch
before, which the shuffling dependent root does not fix. For that epoch the
block must also descend from the target.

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
        # [New in PQ:Seats]
        if target.epoch == PQ_FORK_EPOCH:
            assert get_checkpoint_block(store, block_root, target.epoch) == target.root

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

### Modified `get_aggregate_due_ms`

*[Modified in PQ:EIP8530]*

```python
def get_aggregate_due_ms(
    # [New in PQ:EIP8530]
    position: Uint64,
) -> Uint64:
    """
    Return how many milliseconds into the slot the aggregator at ``position``
    in its aggregation committee broadcasts its aggregate.
    """
    # [New in PQ:EIP8530]
    delay_ms = position * get_slot_component_duration_ms(AGGREGATOR_DELAY_BPS)
    # [Modified in PQ:EIP8530]
    return get_slot_component_duration_ms(AGGREGATE_DUE_BPS_PQ) + delay_ms
```

### New `get_aggregation_cutoff_ms`

*[New in PQ:EIP8530]*

```python
def get_aggregation_cutoff_ms(position: Uint64) -> Uint64:
    """
    Return how many milliseconds into the slot the aggregator at ``position``
    in its aggregation committee stops collecting attestations.
    """
    delay_ms = position * get_slot_component_duration_ms(AGGREGATOR_DELAY_BPS)
    return get_slot_component_duration_ms(AGGREGATION_CUTOFF_BPS) + delay_ms
```

### New `get_validator_weights`

*[New in PQ:Seats]*

```python
def get_validator_weights(state: BeaconState) -> dict[ValidatorIndex, Gwei]:
    """
    Return the fork-choice weight of each seat holder in the current epoch of
    ``state``, one ``EFFECTIVE_BALANCE_INCREMENT`` per seat.
    """
    seat_counts = get_seat_counts(state, get_current_epoch(state))
    return {
        index: Gwei(seats * EFFECTIVE_BALANCE_INCREMENT) for index, seats in seat_counts.items()
    }
```

### New `get_total_weight`

*[New in PQ:Seats]*

```python
def get_total_weight(state: BeaconState) -> Gwei:
    """
    Return the fork-choice weight of all seats in the current epoch of
    ``state``.
    """
    return Gwei(get_total_seats(state, get_current_epoch(state)) * EFFECTIVE_BALANCE_INCREMENT)
```

### Modified `calculate_committee_fraction`

*[Modified in PQ:Seats]*

```python
def calculate_committee_fraction(state: BeaconState, committee_percent: Uint64) -> Gwei:
    # [Modified in PQ:Seats]
    total_weight = Gwei(
        sum(
            weight
            for index, weight in get_validator_weights(state).items()
            if not state.validators[index].slashed
        )
    )
    committee_weight = total_weight // Uint64(SLOTS_PER_EPOCH)
    return (committee_weight * committee_percent) // 100
```

### Modified `get_attestation_score`

*[Modified in PQ:Seats]*

```python
def get_attestation_score(store: Store, node: ForkChoiceNode, state: BeaconState) -> Gwei:
    # [Modified in PQ:Seats]
    weights = get_validator_weights(state)
    return Gwei(
        sum(
            # [Modified in PQ:Seats]
            weight
            for index, weight in weights.items()
            if (
                not state.validators[index].slashed
                and index in store.latest_messages
                and index not in store.equivocating_indices
                and is_ancestor(
                    store, get_supported_node(store, store.latest_messages[index]), node
                )
            )
        )
    )
```

### Modified `is_head_weak`

*[Modified in PQ:Seats]*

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
    # [New in PQ:Seats]
    weights = get_validator_weights(justified_state)
    for index in range(get_committee_count_per_slot(head_state, epoch)):
        committee = get_beacon_committee(head_state, head_block.slot, CommitteeIndex(index))
        head_weight += Gwei(
            sum(
                # [Modified in PQ:Seats]
                weights.get(index, Gwei(0))
                for index in committee
                if index in store.equivocating_indices
            )
        )

    return head_weight < reorg_threshold
```
