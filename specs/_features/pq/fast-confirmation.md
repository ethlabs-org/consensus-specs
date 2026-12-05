# PQ -- Fast Confirmation

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Fast Confirmation Rule](#fast-confirmation-rule)
  - [LMD-GHOST helpers](#lmd-ghost-helpers)
    - [Modified `get_node_support_between_slots`](#modified-get_node_support_between_slots)
    - [Modified `compute_committee_weight_between_slots`](#modified-compute_committee_weight_between_slots)
    - [Modified `get_equivocation_score`](#modified-get_equivocation_score)
  - [FFG helpers](#ffg-helpers)
    - [Modified `get_current_target_score`](#modified-get_current_target_score)
    - [Modified `compute_honest_ffg_support_for_current_target`](#modified-compute_honest_ffg_support_for_current_target)
    - [Modified `will_no_conflicting_checkpoint_be_justified`](#modified-will_no_conflicting_checkpoint_be_justified)
    - [Modified `will_current_target_be_justified`](#modified-will_current_target_be_justified)

<!-- mdformat-toc end -->

## Introduction

This is the modification of the fast confirmation rule accompanying the PQ
upgrade.

*[New in PQ:FastPath]* Only the signer set attests, so the committees of a full
epoch hold its balance rather than the total active balance, and FFG support is
measured against it.

## Fast Confirmation Rule

### LMD-GHOST helpers

*Note*: The participants of the committees of a span of slots are counted only
if they are signers in the view of `balance_source`, so that no sum exceeds the
balance of a full epoch. A balance source that lags behind a seat change, or
sits in the fork epoch with committees from before it, would otherwise also
count validators outside its signer set.

#### Modified `get_node_support_between_slots`

*[Modified in PQ:FastPath]*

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

    # [Modified in PQ:FastPath]
    # Keep validators that are signers at the balance_source epoch to be consistent
    # with get_total_signer_balance() computation, also filter out slashed validators
    signer_indices = set(get_signer_indices(balance_source, get_current_epoch(balance_source)))
    unslashed_signer_indices = [
        index
        for index in participants
        if index in signer_indices and not balance_source.validators[index].slashed
    ]

    return Gwei(
        sum(
            balance_source.validators[index].effective_balance
            for index in unslashed_signer_indices
            # Check that validator has voted in the support of any of the nodes
            # and has not been slashed
            if (
                index in store.latest_messages
                and get_supported_node(store, store.latest_messages[index]) in nodes
                and index not in store.equivocating_indices
            )
        )
    )
```

#### Modified `compute_committee_weight_between_slots`

*[Modified in PQ:FastPath]*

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

    # [Modified in PQ:FastPath]
    # If an entire epoch is covered by the range, return the total signer balance
    if is_full_validator_set_covered(start_slot, end_slot):
        return get_total_signer_balance(balance_source, get_current_epoch(balance_source))

    # Get indices of validators assigned to committees between the slots
    participants: set[ValidatorIndex] = set()
    for slot in range(start_slot, end_slot + 1):
        participants.update(get_slot_committee(store, Slot(slot)))

    # [Modified in PQ:FastPath]
    # Sort out validators that are not signers in the view of a balance source
    signer_indices = set(get_signer_indices(balance_source, get_current_epoch(balance_source)))
    signer_participants = participants.intersection(signer_indices)

    # Return total balance of the participants
    return get_total_balance(balance_source, signer_participants)
```

#### Modified `get_equivocation_score`

*[Modified in PQ:FastPath]*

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

    # [Modified in PQ:FastPath]
    # Keep equivocating validators that are signers at the balance_source epoch to be
    # consistent with get_total_signer_balance() computation
    signer_indices = set(get_signer_indices(balance_source, get_current_epoch(balance_source)))
    signer_equivocating_indices = committee_indices.intersection(
        store.equivocating_indices
    ).intersection(signer_indices)

    return Gwei(
        sum(
            balance_source.validators[index].effective_balance
            for index in signer_equivocating_indices
        )
    )
```

### FFG helpers

#### Modified `get_current_target_score`

*[Modified in PQ:FastPath]*

```python
def get_current_target_score(store: Store) -> Gwei:
    """
    Return the estimate of FFG support of the current epoch target by using LMD-GHOST votes.
    """
    target = get_current_target(store)
    state = get_pulled_up_head_state(store)
    unslashed_signer_indices = [
        index
        # [Modified in PQ:FastPath]
        for index in get_signer_indices(state, get_current_epoch(state))
        if not state.validators[index].slashed
    ]
    return Gwei(
        sum(
            state.validators[index].effective_balance
            for index in unslashed_signer_indices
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

#### Modified `compute_honest_ffg_support_for_current_target`

*[Modified in PQ:FastPath]*

```python
def compute_honest_ffg_support_for_current_target(store: Store) -> Gwei:
    """
    Compute honest FFG support of the current epoch target.
    """
    current_slot = get_current_slot(store)
    current_epoch = compute_epoch_at_slot(current_slot)
    balance_source = get_pulled_up_head_state(store)
    # [Modified in PQ:FastPath]
    total_signer_balance = get_total_signer_balance(
        balance_source, get_current_epoch(balance_source)
    )

    # Compute FFG support for the target
    ffg_support_for_checkpoint = get_current_target_score(store)

    # Compute the total FFG weight up to, but excluding, the current slot
    ffg_weight_till_now = compute_committee_weight_between_slots(
        store, balance_source, compute_start_slot_at_epoch(current_epoch), current_slot - 1
    )

    # Compute remaining honest FFG weight
    remaining_ffg_weight = total_signer_balance - ffg_weight_till_now
    remaining_honest_ffg_weight = (
        remaining_ffg_weight // 100 * (100 - CONFIRMATION_BYZANTINE_THRESHOLD)
    )

    # Compute potential adversarial weight
    adversarial_weight = compute_adversarial_weight(
        store, balance_source, compute_start_slot_at_epoch(current_epoch), current_slot - 1
    )

    # Compute min honest FFG support
    min_honest_ffg_support = saturating_sub(ffg_support_for_checkpoint, adversarial_weight)

    return min_honest_ffg_support + remaining_honest_ffg_weight
```

#### Modified `will_no_conflicting_checkpoint_be_justified`

*[Modified in PQ:FastPath]*

```python
def will_no_conflicting_checkpoint_be_justified(store: Store) -> bool:
    """
    Return ``True`` if and only if no checkpoint conflicting with the current target can ever be justified.
    """

    # If the target is unrealized justified then no conflicting checkpoint can be justified
    if get_current_target(store) == store.unrealized_justified_checkpoint:
        return True

    state = get_pulled_up_head_state(store)
    # [Modified in PQ:FastPath]
    total_signer_balance = get_total_signer_balance(state, get_current_epoch(state))
    honest_ffg_support = compute_honest_ffg_support_for_current_target(store)
    return 3 * honest_ffg_support > 1 * total_signer_balance
```

#### Modified `will_current_target_be_justified`

*[Modified in PQ:FastPath]*

```python
def will_current_target_be_justified(store: Store) -> bool:
    """
    Return ``True`` if and only if the current target will eventually be justified.
    """
    state = get_pulled_up_head_state(store)
    # [Modified in PQ:FastPath]
    total_signer_balance = get_total_signer_balance(state, get_current_epoch(state))
    honest_ffg_support = compute_honest_ffg_support_for_current_target(store)
    return 3 * honest_ffg_support >= 2 * total_signer_balance
```
