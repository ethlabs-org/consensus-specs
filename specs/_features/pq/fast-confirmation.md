# PQ -- Fast Confirmation

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Fast Confirmation Rule](#fast-confirmation-rule)
  - [LMD-GHOST helpers](#lmd-ghost-helpers)
    - [Modified `get_node_support_between_slots`](#modified-get_node_support_between_slots)
    - [Modified `compute_committee_weight_between_slots`](#modified-compute_committee_weight_between_slots)
    - [Modified `get_equivocation_score`](#modified-get_equivocation_score)
    - [Modified `compute_adversarial_weight`](#modified-compute_adversarial_weight)
  - [FFG helpers](#ffg-helpers)
    - [Modified `get_current_target_score`](#modified-get_current_target_score)
    - [Modified `compute_honest_ffg_support_for_current_target`](#modified-compute_honest_ffg_support_for_current_target)
    - [Modified `will_no_conflicting_checkpoint_be_justified`](#modified-will_no_conflicting_checkpoint_be_justified)
    - [Modified `will_current_target_be_justified`](#modified-will_current_target_be_justified)

<!-- mdformat-toc end -->

## Introduction

This is the modification of the fast confirmation rule specification
accompanying PQ.

Votes weigh their validators' seat weight in the balance source, as they do in
fork choice, and the weight of a span of committees is the seat weight of their
members. Each seat holder is in one committee per epoch, so the committees of a
whole epoch hold the total seat weight.

*Note*: The balance source weighs votes by the seats of the dynasty in effect at
its own epoch, as fork choice weighs latest messages by the justified state's.
When a dynasty takes effect between that epoch and the slots of a span, the
span's committees hold the new dynasty's holders, of which entrants weigh
nothing in the balance source and leavers are absent. The weight of a span is
therefore the sum over its members, never the balance source's total seat
weight, so that it matches the support those committees can give. The two differ
by at most `max(1, SEAT_COUNT // SEAT_ROTATION_QUOTIENT)` seats, as activations
and exits make them differ today.

*Note*: Committees come from the head state, which can be asked about slots up
to two epochs before its own, for empty slots during reconfirmation. A state
holds a dynasty from at most four epochs before it starts, and a dynasty starts
at least six epochs after the one before it, except the first after a PQ
genesis. So those epochs are never before the start of the dynasty before, and
the two stored seat lists answer them exactly.

## Fast Confirmation Rule

### LMD-GHOST helpers

#### Modified `get_node_support_between_slots`

*[Modified in PQ]*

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

    # [New in PQ]
    epoch = get_current_epoch(balance_source)
    seat_weights = get_seat_weights(balance_source, get_seats(balance_source, epoch), epoch)
    unslashed_indices = [
        index for index in participants if not balance_source.validators[index].slashed
    ]

    return Gwei(
        sum(
            # [Modified in PQ]
            seat_weights[index]
            for index in unslashed_indices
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

*[Modified in PQ]*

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
    # Removed the shortcut to the total weight when an entire epoch is covered,
    # since a dynasty that takes effect within the range changes its members

    # Get indices of validators assigned to committees between the slots
    participants: set[ValidatorIndex] = set()
    for slot in range(start_slot, end_slot + 1):
        participants.update(get_slot_committee(store, Slot(slot)))

    # [Modified in PQ]
    epoch = get_current_epoch(balance_source)
    seat_weights = get_seat_weights(balance_source, get_seats(balance_source, epoch), epoch)
    return Gwei(sum(seat_weights[index] for index in participants))
```

#### Modified `get_equivocation_score`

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
    epoch = get_current_epoch(balance_source)
    seat_weights = get_seat_weights(balance_source, get_seats(balance_source, epoch), epoch)
    return Gwei(
        sum(
            seat_weights[index]
            for index in committee_indices.intersection(store.equivocating_indices)
        )
    )
```

#### Modified `compute_adversarial_weight`

*[Modified in PQ]*

*Note*: Seat weights are small numbers, so the share is taken after multiplying,
not before.

```python
def compute_adversarial_weight(
    store: Store,
    balance_source: BeaconState,
    start_slot: Slot,
    end_slot: Slot,
) -> Gwei:
    """
    Return maximum possible adversarial weight in the committees of the slots
    between ``start_slot`` and ``end_slot`` (inclusive of both).
    """
    maximum_weight = compute_committee_weight_between_slots(
        store, balance_source, start_slot, end_slot
    )
    # [Modified in PQ]
    max_adversarial_weight = maximum_weight * CONFIRMATION_BYZANTINE_THRESHOLD // 100

    # Discount total weight of equivocating validators
    equivocation_score = get_equivocation_score(store, balance_source, start_slot, end_slot)
    if max_adversarial_weight > equivocation_score:
        return max_adversarial_weight - equivocation_score
    else:
        return Gwei(0)
```

### FFG helpers

#### Modified `get_current_target_score`

*[Modified in PQ]*

```python
def get_current_target_score(store: Store) -> Gwei:
    """
    Return the estimate of FFG support of the current epoch target by using LMD-GHOST votes.
    """
    target = get_current_target(store)
    state = get_pulled_up_head_state(store)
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

*[Modified in PQ]*

```python
def compute_honest_ffg_support_for_current_target(store: Store) -> Gwei:
    """
    Compute honest FFG support of the current epoch target.
    """
    current_slot = get_current_slot(store)
    current_epoch = compute_epoch_at_slot(current_slot)
    balance_source = get_pulled_up_head_state(store)
    # [Modified in PQ]
    total_weight = get_total_seat_weight(balance_source, get_current_epoch(balance_source))

    # Compute FFG support for the target
    ffg_support_for_checkpoint = get_current_target_score(store)

    # Compute the total FFG weight up to, but excluding, the current slot
    ffg_weight_till_now = compute_committee_weight_between_slots(
        store, balance_source, compute_start_slot_at_epoch(current_epoch), current_slot - 1
    )

    # Compute remaining honest FFG weight
    remaining_ffg_weight = saturating_sub(total_weight, ffg_weight_till_now)
    # [Modified in PQ]
    remaining_honest_ffg_weight = (
        remaining_ffg_weight * (100 - CONFIRMATION_BYZANTINE_THRESHOLD) // 100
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
    total_weight = get_total_seat_weight(state, get_current_epoch(state))
    honest_ffg_support = compute_honest_ffg_support_for_current_target(store)
    return 3 * honest_ffg_support > 1 * total_weight
```

#### Modified `will_current_target_be_justified`

*[Modified in PQ]*

```python
def will_current_target_be_justified(store: Store) -> bool:
    """
    Return ``True`` if and only if the current target will eventually be justified.
    """
    state = get_pulled_up_head_state(store)
    # [Modified in PQ]
    total_weight = get_total_seat_weight(state, get_current_epoch(state))
    honest_ffg_support = compute_honest_ffg_support_for_current_target(store)
    return 3 * honest_ffg_support >= 2 * total_weight
```
