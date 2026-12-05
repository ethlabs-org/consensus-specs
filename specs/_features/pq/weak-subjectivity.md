# PQ -- Weak Subjectivity Guide

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Weak Subjectivity Period](#weak-subjectivity-period)
  - [Calculating the Weak Subjectivity Period](#calculating-the-weak-subjectivity-period)
    - [Modified `compute_weak_subjectivity_period`](#modified-compute_weak_subjectivity_period)

<!-- mdformat-toc end -->

## Introduction

This document is an extension of the
[Gloas -- Weak Subjectivity Guide](../../gloas/weak-subjectivity.md). All
behaviors and definitions defined in this document, and documents it extends,
carry over unless explicitly noted or overridden.

Seat rotation shortens the weak subjectivity period. A node that syncs from a
checkpoint at epoch `a` accepts only chains that contain it, so an attack chain
forks from the canonical chain at some epoch `f >= a`. Both chains move their
seat cursors by the same counts in the same epochs, so between `f` and an epoch
`b` both re-draw the same seats, a fraction `(b - f) / SEAT_ROTATION_PERIOD` of
them. The other seats have the same holders on both chains. A checkpoint
finalized on each chain has 2/3 of the seats of its epoch behind it, so the
holders of at least `1/3 - (b - f) / SEAT_ROTATION_PERIOD` of the seats voted on
both chains and are slashable. Seats re-drawn on an attack chain go to
validators chosen by its RANDAO, which may never have voted on the canonical
chain, so they add nothing to the slashable set.

The Gloas formula bounds the loss from validator set churn by
`2 * delta * (s - MIN_VALIDATOR_WITHDRAWABILITY_DELAY) / T` after `s` epochs,
counting churn on both chains. Rotation adds `s / SEAT_ROTATION_PERIOD`, counted
once since both chains re-draw the same seats, and from the start, since a
rotated-out holder loses its seat on both chains at once. The period is the
largest `s` for which the two together stay within `SAFETY_DECAY / 100`.

*Note*: The churn term measures exits in effective balance. A seat holder's exit
removes its seats, which can stand for much more stake than its effective
balance: a 32 ETH validator with one seat of 10,000 stands for about 4,400 ETH
when 44M ETH is active. If exiting validators hold more seats per ETH than
average, the churn term underestimates the loss in seats.

## Weak Subjectivity Period

### Calculating the Weak Subjectivity Period

#### Modified `compute_weak_subjectivity_period`

*[Modified in PQ:Seats]*

```python
def compute_weak_subjectivity_period(state: BeaconState) -> Epoch:
    """
    Returns the weak subjectivity period for the current ``state``.
    This computation takes into account the effect of:
        - seat rotation (weighted 1, counted once)
        - exit churn (weighted 2/3)
        - activation churn (weighted 1/3)
        - consolidation churn (weighted 1)
    """
    t = Uint64(get_total_active_balance(state) // EFFECTIVE_BALANCE_INCREMENT)
    delta = Uint64(
        (
            2 * get_exit_churn_limit(state) // 3
            + get_activation_churn_limit(state) // 3
            + get_consolidation_churn_limit(state)
        )
        // EFFECTIVE_BALANCE_INCREMENT
    )
    # [New in PQ:Seats]
    rotation_period = Uint64(SEAT_ROTATION_PERIOD)
    withdrawability_delay = Uint64(MIN_VALIDATOR_WITHDRAWABILITY_DELAY)
    epochs_for_seat_rotation = SAFETY_DECAY * rotation_period // 100
    if epochs_for_seat_rotation <= withdrawability_delay:
        return Epoch(epochs_for_seat_rotation)
    # [Modified in PQ:Seats]
    # Largest s with s / SEAT_ROTATION_PERIOD
    # + 2 * delta * (s - MIN_VALIDATOR_WITHDRAWABILITY_DELAY) / t <= SAFETY_DECAY / 100
    return Epoch(
        rotation_period
        * (SAFETY_DECAY * t + 200 * delta * withdrawability_delay)
        // (100 * (t + 2 * rotation_period * delta))
    )
```

A brief reference for what these values look like with 44,390,106 ETH active and
`SAFETY_DECAY` of 10:

| Rotation period (epochs) | Seats re-drawn per day | Weak Sub. Period (Epochs) | Days |
| -----------------------: | ---------------------: | ------------------------: | ---: |
|                    1,125 |                    20% |                       112 | 0.50 |
|                    2,250 |                    10% |                       225 | 1.00 |
|                    4,500 |                     5% |                       401 | 1.78 |
|                    9,000 |                   2.5% |                       640 | 2.84 |
|                   22,500 |                     1% |                       998 | 4.44 |
|            (no rotation) |                     0% |                     1,589 | 7.06 |
