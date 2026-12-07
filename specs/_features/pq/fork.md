# PQ -- Fork Logic

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Configs](#configs)
- [Helpers](#helpers)
  - [New `compute_validators`](#new-compute_validators)
- [Fork to PQ](#fork-to-pq)
  - [Fork trigger](#fork-trigger)
  - [Upgrading the state](#upgrading-the-state)

<!-- mdformat-toc end -->

## Introduction

This document describes the process of the PQ upgrade.

Validators and builders registered their XMSS public keys in Heze. Those
registrations stay in the state, and from the upgrade on every validator and
builder signature is verified against the registered key. Validators and
builders keep their indices and their BLS public keys, which name them in
execution layer requests.

A validator that did not register has no key to sign with. It is exited at the
upgrade and becomes withdrawable `UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY`
epochs later, unless it was already due to become withdrawable sooner. This
includes every validator with `0x00` withdrawal credentials, which cannot
register. A slashed validator keeps its withdrawable epoch, so
`process_slashings` still applies its slashing penalty before the sweep. A
validator with `0x00` withdrawal credentials has no withdrawal address, so its
balance stays locked until a later upgrade adds a quantum-safe way to set one.
An exited validator stays active in the epoch before the upgrade. That epoch is
weighed by the PQ rules at the first epoch boundary after the upgrade: only the
votes of the first committee of each slot count for justification, and the other
active validators count as having every flag.

Every validator that registered stays as it is: active, or pending activation,
in which case it is activated as before. No registered validator is exiting or
slashed, since Heze removes the registration of a validator that initiates an
exit or a consolidation, and slashing initiates an exit.

A builder that did not register has no key to bid with. It keeps its balance and
leaves with a builder exit request, which names it by its BLS public key.

Pending deposits are kept. A top-up for a validator that did not register and is
exited is postponed until the validator is withdrawable, as for any exiting
validator, and is then applied without consuming churn, so the validator sweep
withdraws it. Every other pending deposit is applied as a deposit made after the
upgrade is.

The proposer lookahead and the PTC window are kept, so the slots and votes they
assign to validators that did not register are missed. Each committee in the PTC
window keeps only its first `PTC_SIZE_PQ` members, which are the members that
`compute_ptc` selects for the smaller committee.

## Configs

Warning: this configuration is not definitive.

| Name              | Value                                 |
| ----------------- | ------------------------------------- |
| `PQ_FORK_VERSION` | `Version("0xef000000")`               |
| `PQ_FORK_EPOCH`   | `Epoch(18446744073709551615)` **TBD** |

## Helpers

### New `compute_validators`

*[New in PQ]*

```python
def compute_validators(pre: heze.BeaconState) -> Validators:
    """
    Return the validators, with those that did not register exited.
    """
    epoch = heze.get_current_epoch(pre)
    registered = {registration.validator_index for registration in pre.validator_pq_registrations}
    validators = Validators()
    for index, validator in enumerate(pre.validators):
        validator = validator.copy()
        # A validator that did not register is exited
        if ValidatorIndex(index) not in registered:
            validator.exit_epoch = min(validator.exit_epoch, epoch)
            if not validator.slashed:
                validator.withdrawable_epoch = min(
                    validator.withdrawable_epoch,
                    Epoch(epoch + UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY),
                )
        validators.append(validator)
    return validators
```

## Fork to PQ

### Fork trigger

The fork is triggered at epoch `PQ_FORK_EPOCH`.

### Upgrading the state

If `state.slot % SLOTS_PER_EPOCH == 0` and
`compute_epoch_at_slot(state.slot) == PQ_FORK_EPOCH`, an irregular state change
is made to upgrade to PQ.

```python
def upgrade_to_pq(pre: heze.BeaconState) -> BeaconState:
    epoch = heze.get_current_epoch(pre)

    post = BeaconState(
        genesis_time=pre.genesis_time,
        genesis_validators_root=pre.genesis_validators_root,
        slot=pre.slot,
        fork=Fork(
            previous_version=pre.fork.current_version,
            # [Modified in PQ]
            current_version=PQ_FORK_VERSION,
            epoch=epoch,
        ),
        latest_block_header=pre.latest_block_header,
        block_roots=pre.block_roots,
        state_roots=pre.state_roots,
        historical_roots=pre.historical_roots,
        # [Modified in PQ]
        validators=compute_validators(pre),
        balances=pre.balances,
        randao_mixes=pre.randao_mixes,
        slashings=pre.slashings,
        previous_epoch_participation=pre.previous_epoch_participation,
        current_epoch_participation=pre.current_epoch_participation,
        justification_bits=pre.justification_bits,
        previous_justified_checkpoint=pre.previous_justified_checkpoint,
        current_justified_checkpoint=pre.current_justified_checkpoint,
        finalized_checkpoint=pre.finalized_checkpoint,
        inactivity_scores=pre.inactivity_scores,
        # [Modified in PQ]
        # Removed `current_sync_committee`
        # [Modified in PQ]
        # Removed `next_sync_committee`
        latest_block_hash=pre.latest_block_hash,
        next_withdrawal_index=pre.next_withdrawal_index,
        next_withdrawal_validator_index=pre.next_withdrawal_validator_index,
        historical_summaries=pre.historical_summaries,
        deposit_balance_to_consume=pre.deposit_balance_to_consume,
        exit_balance_to_consume=pre.exit_balance_to_consume,
        earliest_exit_epoch=pre.earliest_exit_epoch,
        consolidation_balance_to_consume=pre.consolidation_balance_to_consume,
        earliest_consolidation_epoch=pre.earliest_consolidation_epoch,
        pending_deposits=pre.pending_deposits,
        pending_partial_withdrawals=pre.pending_partial_withdrawals,
        pending_consolidations=pre.pending_consolidations,
        proposer_lookahead=pre.proposer_lookahead,
        builders=pre.builders,
        next_withdrawal_builder_index=pre.next_withdrawal_builder_index,
        execution_payload_availability=pre.execution_payload_availability,
        builder_pending_payments=pre.builder_pending_payments,
        builder_pending_withdrawals=pre.builder_pending_withdrawals,
        latest_execution_payload_bid=pre.latest_execution_payload_bid,
        payload_expected_withdrawals=pre.payload_expected_withdrawals,
        # [Modified in PQ]
        ptc_window=PayloadTimelinessCommitteeWindow(
            data=[PayloadTimelinessCommittee(data=ptc[:PTC_SIZE_PQ]) for ptc in pre.ptc_window]
        ),
        validator_pq_registrations=pre.validator_pq_registrations,
        builder_pq_registrations=pre.builder_pq_registrations,
        # [New in PQ:EIP8205]
        validator_preregistrations=ValidatorPreregistrations(),
    )

    return post
```
