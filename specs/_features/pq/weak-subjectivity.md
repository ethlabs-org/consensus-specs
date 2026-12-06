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

## Weak Subjectivity Period

### Calculating the Weak Subjectivity Period

#### Modified `compute_weak_subjectivity_period`

*[Modified in PQ]*

*Note*: Justification counts seats, not stake, and the seat holders whose
departure would let a third of the seats sign a conflicting history can hold far
less than a third of the stake, so the churn-based period of earlier forks
overstates how long a checkpoint stays safe. A validator that exits, or a
balance that is withdrawn, stays slashable until it is withdrawable, so the
period is `MIN_VALIDATOR_WITHDRAWABILITY_DELAY_PQ`, whatever leaves.

```python
def compute_weak_subjectivity_period(state: BeaconState) -> Epoch:  # noqa: ARG001
    """
    Returns the weak subjectivity period for the current ``state``.
    """
    return MIN_VALIDATOR_WITHDRAWABILITY_DELAY_PQ
```
