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
forks from the canonical chain at some epoch `f >= a`. A checkpoint finalized on
each chain has 2/3 of the seats of its epoch behind it. A seat whose holder is
the same at both votes' epochs has, if both quorums include it, a holder that
voted on both chains, and is slashable. Seats change hands only when the cursor
re-draws them: a holder cannot exit before its seats are re-drawn, and a new
holder has no exit pending. Both chains move their cursors by the same counts in
the same epochs, so between `f` and an epoch `b` both re-draw the same seats, at
most a fraction `(b - f + SEAT_ROTATION_INTERVAL) / SEAT_ROTATION_PERIOD` of
them. Seats re-drawn on an attack chain go to validators chosen by its RANDAO,
which may never have voted on the canonical chain, so they add nothing to the
slashable set. The holders of at least
`1/3 - (b - f + SEAT_ROTATION_INTERVAL) / SEAT_ROTATION_PERIOD` of the seats are
therefore slashable.

A holder whose seat is re-drawn on the canonical chain after `b` can exit and,
`MIN_VALIDATOR_WITHDRAWABILITY_DELAY` epochs later, withdraw before evidence is
included, but the cursor reaches those seats at the same rate, so counting
re-draws up to the epoch the node comes online covers them. Validators without a
seat do not vote, so neither their exits nor activations affect the bound, and
the Gloas churn term does not apply. The period is the largest `s` for which
`(s + SEAT_ROTATION_INTERVAL) / SEAT_ROTATION_PERIOD` stays within
`SAFETY_DECAY / 100`.

*Note*: The bound counts seats, not stake. A seat holder can lower the stake
behind its seats, by partial withdrawals or by being a small validator, without
changing the bound, so the stake a safety violation burns can be much smaller
than the seats' share of the total active balance.

## Weak Subjectivity Period

### Calculating the Weak Subjectivity Period

#### Modified `compute_weak_subjectivity_period`

*[Modified in PQ:Seats]*

```python
def compute_weak_subjectivity_period(state: BeaconState) -> Epoch:  # noqa: ARG001
    """
    Returns the weak subjectivity period for the current ``state``.
    This computation takes into account the effect of seat rotation, the only
    way that seats change hands.
    """
    rotation_epochs = SAFETY_DECAY * Uint64(SEAT_ROTATION_PERIOD) // 100
    return Epoch(saturating_sub(rotation_epochs, Uint64(SEAT_ROTATION_INTERVAL)))
```

A brief reference for what these values look like with `SAFETY_DECAY` of 10 and
`SEAT_ROTATION_INTERVAL` of 100:

| Rotation period (epochs) | Seats re-drawn per day | Weak Sub. Period (Epochs) | Days |
| -----------------------: | ---------------------: | ------------------------: | ---: |
|                    2,250 |                    10% |                       125 | 0.56 |
|                    3,250 |                     7% |                       225 | 1.00 |
|                    4,500 |                     5% |                       350 | 1.56 |
|                    5,500 |                     4% |                       450 | 2.00 |
|                    9,000 |                   2.5% |                       800 | 3.56 |
