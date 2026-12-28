# Izar -- Fork Logic

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Configs](#configs)
- [Helpers](#helpers)
  - [Validators](#validators)
    - [New `get_upgrade_sweep_threshold`](#new-get_upgrade_sweep_threshold)
    - [New `get_settled_exit_epoch`](#new-get_settled_exit_epoch)
    - [New `get_legacy_validator`](#new-get_legacy_validator)
    - [New `upgrade_validators_to_izar`](#new-upgrade_validators_to_izar)
    - [New `is_legacy_validator`](#new-is_legacy_validator)
    - [New `is_valid_consolidation`](#new-is_valid_consolidation)
    - [New `apply_consolidation`](#new-apply_consolidation)
    - [New `get_registered_consolidations`](#new-get_registered_consolidations)
    - [New `process_consolidations`](#new-process_consolidations)
    - [New `consolidate_effective_balances`](#new-consolidate_effective_balances)
    - [New `initiate_legacy_validator_exits`](#new-initiate_legacy_validator_exits)
    - [New `process_legacy_deposits`](#new-process_legacy_deposits)
    - [New `process_legacy_partial_withdrawals`](#new-process_legacy_partial_withdrawals)
    - [New `initialize_attesting_set`](#new-initialize_attesting_set)
    - [New `initialize_duties`](#new-initialize_duties)
  - [Builders](#builders)
    - [New `get_eligible_builder_pq_registrations`](#new-get_eligible_builder_pq_registrations)
    - [New `upgrade_builders_to_izar`](#new-upgrade_builders_to_izar)
    - [New `compute_builder_pending_withdrawals`](#new-compute_builder_pending_withdrawals)
    - [New `compute_builder_pending_payments`](#new-compute_builder_pending_payments)
    - [New `process_builder_payments`](#new-process_builder_payments)
- [Fork to Izar](#fork-to-izar)
  - [Fork trigger](#fork-trigger)
  - [Last epoch transition of Heze](#last-epoch-transition-of-heze)
    - [New `process_last_heze_epoch`](#new-process_last_heze_epoch)
  - [Upgrading the state](#upgrading-the-state)
    - [New `prepare_izar_upgrade`](#new-prepare_izar_upgrade)
    - [New `complete_izar_upgrade`](#new-complete_izar_upgrade)

<!-- mdformat-toc end -->

## Introduction

Let `F` be `IZAR_FORK_EPOCH`. The upgrade has two steps:

1. `prepare_izar_upgrade` uses finalized validator registrations and effective
   balances at the end of `F - 2` to draw the core, orbit, proposers and payload
   timeliness committees of `F`. A client can run this step one epoch early if
   the eligible registrations stay the same.
2. `complete_izar_upgrade` uses the state at the fork to draw the duties of
   `F + 1` and apply the changes from `F - 1`, including those to balances,
   withdrawals, deposits and builders.

## Configs

Warning: this configuration is not definitive.

| Name                | Value                                 |
| ------------------- | ------------------------------------- |
| `IZAR_FORK_VERSION` | `Version("0x09000000")`               |
| `IZAR_FORK_EPOCH`   | `Epoch(18446744073709551615)` **TBD** |

## Helpers

### Validators

#### New `get_upgrade_sweep_threshold`

*Note*: A sweep threshold below the effective balance is raised to it, so that a
registration cannot be used to withdraw counted stake without consuming churn.
The default does not depend on the withdrawal credentials, which the last epoch
of Heze can switch to compounding.

```python
def get_upgrade_sweep_threshold(
    pre: heze.BeaconState,
    registration: heze.ValidatorPQRegistration,
) -> Gwei:
    """
    Return the sweep threshold for the validator of ``registration``: the one
    it registered, or ``MAX_EFFECTIVE_BALANCE_ELECTRA`` when that is out of
    range, raised to its effective balance when below it.
    """
    validator = pre.validators[registration.validator_index]
    sweep_threshold = Gwei(registration.sweep_threshold) * EFFECTIVE_BALANCE_INCREMENT
    if sweep_threshold < MIN_ACTIVATION_BALANCE or sweep_threshold > MAX_EFFECTIVE_BALANCE_IZAR:
        sweep_threshold = MAX_EFFECTIVE_BALANCE_ELECTRA
    return max(sweep_threshold, validator.effective_balance)
```

#### New `get_settled_exit_epoch`

*Note*: The state cannot tell when an exit was initiated. An exit that the last
epoch of Heze initiates has an exit epoch of `compute_activation_exit_epoch` of
that epoch or later, whoever initiated it, so every such exit is left out.

```python
def get_settled_exit_epoch(pre: heze.BeaconState, validator_index: ValidatorIndex) -> Epoch:
    """
    Return the exit epoch of a validator, or ``FAR_FUTURE_EPOCH`` if the last
    epoch before the upgrade could have assigned it.
    """
    exit_epoch = pre.validators[validator_index].exit_epoch
    if exit_epoch >= heze.compute_activation_exit_epoch(heze.get_current_epoch(pre)) - 1:
        return FAR_FUTURE_EPOCH
    return exit_epoch
```

#### New `get_legacy_validator`

```python
def get_legacy_validator(validator: heze.Validator, epoch: Epoch) -> Validator:
    upgraded = Validator.empty()
    upgraded.pubkey = compute_legacy_xmss_pubkey(validator.pubkey)
    upgraded.effective_balance = validator.effective_balance
    upgraded.activation_epoch = min(validator.activation_epoch, epoch + MIN_SEED_LOOKAHEAD + 1)
    upgraded.exit_epoch = epoch
    return upgraded
```

#### New `upgrade_validators_to_izar`

*Note*: A validator's registration for itself is eligible only if its latest
write occurred at or before the finalized slot. An update after that slot
overwrites the earlier registration, even if it was finalized.

*Note*: A validator keeps its eligible registration even if it has initiated an
exit. This ensures that an exit alone cannot change the public key assigned to
the validator at the upgrade.

*Note*: A validator with BLS withdrawal credentials cannot hold a PQ
registration and receives no execution address at the upgrade. Since withdrawal
credentials can no longer be changed after the upgrade, its balance remains
locked. To avoid this, the validator must switch to execution withdrawal
credentials with a nonzero execution address before the upgrade.

*Note*: The draw ignores slashings and unsettled exits so that a proposer
slashing or an exit in `F - 1` cannot change who serves in `F`. It uses the
effective balances from the end of `F - 2` because rewards and penalties in
`F - 1` can change the next effective balance update.

*Note*: The draw needs validators only through the highest index named by a
finalized registration and treats activations after the two draws alike. Heze
can still append validators in its last epoch, but these cannot have a
registration from an earlier epoch. The upgrade fills in the remaining
validators and their withdrawal details at the fork.

*Note*: An unregistered validator never proposes after the upgrade, as it is
exited or slashed, so its VRF root is never checked and is left zero.

```python
def upgrade_validators_to_izar(pre: heze.BeaconState) -> Validators:
    """
    Return the validators needed to draw the first two epochs of duties.
    """
    epoch = heze.get_current_epoch(pre)
    validators = Validators()
    finalized_slot = compute_start_slot_at_epoch(pre.finalized_checkpoint.epoch)
    registrations = [r for r in pre.validator_pq_registrations if r.slot <= finalized_slot]
    count = max((max(r.validator_index, r.target_index) + 1 for r in registrations), default=0)
    for index in range(count):
        validators.append(get_legacy_validator(pre.validators[index], epoch))

    for registration in registrations:
        if registration.validator_index != registration.target_index:
            continue

        validator = validators[registration.validator_index]
        validator.pubkey = XMSSPubkey(registration.pq_data[:40])
        validator.vrf_root = VRFRoot(registration.pq_data[40:])
        validator.max_effective_balance = get_upgrade_sweep_threshold(pre, registration)
        validator.exit_epoch = get_settled_exit_epoch(pre, registration.validator_index)

    return validators
```

#### New `is_legacy_validator`

*Note*: A validator without an eligible registration for itself is assigned the
XMSS public key derived from its BLS public key. Legacy validators are
identified by checking for that derived key. This works only because a
registered XMSS public key can never be a derived one. The PQ registration
system contract checks a proof of possession for each registered XMSS public
key. Producing one for a derived XMSS public key would require an XMSS secret
key whose public key equals the first 40 bytes of a BLS public key. Finding such
a key is computationally infeasible.

```python
def is_legacy_validator(
    pre: heze.BeaconState,
    post: BeaconState,
    validator_index: ValidatorIndex,
) -> bool:
    legacy_pubkey = compute_legacy_xmss_pubkey(pre.validators[validator_index].pubkey)
    return post.validators[validator_index].pubkey == legacy_pubkey
```

#### New `is_valid_consolidation`

```python
def is_valid_consolidation(
    pre: heze.BeaconState,
    post: BeaconState,
    source_index: ValidatorIndex,
    target_index: ValidatorIndex,
) -> bool:
    source_validator = post.validators[source_index]
    target_validator = post.validators[target_index]

    if source_validator.activation_epoch > get_current_epoch(post):
        return False
    if target_validator.exit_epoch != FAR_FUTURE_EPOCH:
        return False
    if is_legacy_validator(pre, post, target_index):
        return False

    return True
```

#### New `apply_consolidation`

```python
def apply_consolidation(
    pre: heze.BeaconState,
    post: BeaconState,
    source_index: ValidatorIndex,
    target_index: ValidatorIndex,
) -> None:
    if pre.validators[source_index].slashed or pre.validators[target_index].slashed:
        return
    target_validator = post.validators[target_index]
    target_balance = post.balances[target_index]
    target_capacity = saturating_sub(target_validator.max_effective_balance, target_balance)
    locked_balance = heze.get_pending_balance_to_withdraw(pre, source_index)
    unlocked_balance = saturating_sub(post.balances[source_index], locked_balance)
    amount = min(target_capacity, unlocked_balance)
    decrease_balance(post, source_index, amount)
    increase_balance(post, target_index, amount)

    # Delay the withdrawal of an exiting target that receives stake
    if amount > 0:
        target_validator.withdrawable_epoch = max(
            target_validator.withdrawable_epoch,
            Epoch(get_current_epoch(post) + UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY),
        )
```

#### New `get_registered_consolidations`

*Note*: Pending consolidations are considered first, in queue order, followed by
consolidations via PQ registration in registration order. Consolidations consume
no additional churn. Consolidation churn already consumed is not released.

*Note*: A consolidation via PQ registration is eligible only if the source's
latest registration was written at or before the finalized slot. An update after
that slot overwrites the earlier registration, even if it was finalized.

*Note*: A source with a settled exit is ineligible for consolidation via PQ
registration, see `get_settled_exit_epoch`. This restriction does not apply to
pending consolidations.

*Note*: A consolidation source must have reached its activation epoch so that
consolidation cannot bypass the activation delay. The activation epoch may equal
the fork epoch. A slashed source retains its balance so that it remains subject
to slashing penalties. A consolidation target must hold a PQ registration for
itself and must not have a settled exit. See `is_valid_consolidation` and
`apply_consolidation`.

*Note*: Sweep thresholds are fixed by `upgrade_validators_to_izar` before
consolidations are applied, so that no one can raise the threshold of another
validator by consolidating into it.

*Note*: A source transfers as much of its balance as fits below the sweep
threshold of its target, excluding the balance committed to pending partial
withdrawals before the upgrade. The remaining balance stays with the source.
This ensures that consolidations cannot increase the excess balance of the
target. See `apply_consolidation`.

*Note*: Exits that the last epoch of Heze could have initiated are ignored,
since no block of that epoch may change the draw. A target that has initiated
such an exit and receives stake keeps its exit epoch, and becomes withdrawable
no earlier than legacy validators do, as the stake it receives consumed no exit
churn. A target without an exit is unaffected, as its withdrawable epoch is
`FAR_FUTURE_EPOCH`. A slashed target receives no stake, as it keeps its
withdrawable epoch so that `process_slashings` applies its penalty on schedule.

*Note*: Only a consolidation via PQ registration also moves the effective
balance, from which the duties are drawn, as blocks of the last epoch of Heze
can add pending ones. `process_effective_balance_updates` applies all of them
after the draw, and restores the effective balances if the source or the target
is slashed.

*Note*: Applying a pending consolidation at the upgrade allows its balance to
contribute to the effective balance of the target without waiting for the source
to become withdrawable. No pending consolidation survives the upgrade, including
those that cannot be applied or can only be applied partially.

```python
def get_registered_consolidations(
    pre: heze.BeaconState, post: BeaconState
) -> Sequence[tuple[ValidatorIndex, ValidatorIndex]]:
    consolidations = []
    finalized_slot = compute_start_slot_at_epoch(pre.finalized_checkpoint.epoch)
    for registration in pre.validator_pq_registrations:
        source_index, target_index = registration.validator_index, registration.target_index
        if registration.slot > finalized_slot:
            continue
        if source_index == target_index:
            continue
        if get_settled_exit_epoch(pre, source_index) != FAR_FUTURE_EPOCH:
            continue
        if is_valid_consolidation(pre, post, source_index, target_index):
            consolidations.append((source_index, target_index))
    return consolidations
```

#### New `process_consolidations`

```python
def process_consolidations(pre: heze.BeaconState, post: BeaconState) -> None:
    for consolidation in pre.pending_consolidations:
        source_index, target_index = consolidation.source_index, consolidation.target_index
        if is_valid_consolidation(pre, post, source_index, target_index):
            apply_consolidation(pre, post, source_index, target_index)

    for source_index, target_index in get_registered_consolidations(pre, post):
        apply_consolidation(pre, post, source_index, target_index)
```

#### New `consolidate_effective_balances`

```python
def consolidate_effective_balances(pre: heze.BeaconState, post: BeaconState) -> None:
    for source_index, target_index in get_registered_consolidations(pre, post):
        source_validator = post.validators[source_index]
        target_validator = post.validators[target_index]
        amount = min(
            source_validator.effective_balance,
            target_validator.max_effective_balance - target_validator.effective_balance,
        )
        source_validator.effective_balance -= amount
        target_validator.effective_balance += amount
```

#### New `initiate_legacy_validator_exits`

*Note*: A non-slashed legacy validator that has not initiated an exit exits at
the upgrade epoch and becomes withdrawable
`UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY` epochs later.

*Note*: If a non-slashed legacy validator has already initiated an exit, the
upgrade brings any later exit forward to the upgrade epoch without releasing
exit churn already consumed. The same withdrawal delay applies unless the
validator was already withdrawable before the upgrade. A later withdrawal date
is preserved.

*Note*: A slashed legacy validator keeps its exit and withdrawable epochs so
that `process_slashings` applies its penalty on schedule.

```python
def initiate_legacy_validator_exits(pre: heze.BeaconState, post: BeaconState) -> None:
    current_epoch = get_current_epoch(post)
    withdrawable_epoch = Epoch(current_epoch + UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY)
    for index, post_validator in enumerate(post.validators):
        validator_index = ValidatorIndex(index)
        pre_validator = pre.validators[validator_index]
        post_validator.slashed = pre_validator.slashed
        post_validator.exit_epoch = pre_validator.exit_epoch
        if not is_legacy_validator(pre, post, validator_index):
            continue
        if pre_validator.slashed:
            continue
        if pre_validator.withdrawable_epoch < current_epoch:
            continue

        if pre_validator.exit_epoch == FAR_FUTURE_EPOCH:
            post_validator.exit_epoch = current_epoch
            post_validator.withdrawable_epoch = withdrawable_epoch
        else:
            if pre_validator.exit_epoch > current_epoch:
                post_validator.exit_epoch = current_epoch
            if pre_validator.withdrawable_epoch < withdrawable_epoch:
                post_validator.withdrawable_epoch = withdrawable_epoch
```

#### New `process_legacy_deposits`

*Note*: A pending deposit for an existing validator is updated to its XMSS
public key. A deposit for a consolidation source stays with the source, even if
its entire balance was consolidated at the upgrade.

*Note*: A pending deposit for a validator that does not exist yet keeps its BLS
public key. The validator it creates after the upgrade is exited at once, so the
deposit is refunded to the execution address of its withdrawal credentials. A
deposit with BLS withdrawal credentials creates no validator and is not
refunded.

*Note*: A pending deposit naming an XMSS public key is invalid before the
upgrade and is removed, as it could otherwise create the validator through which
a subsequent deposit is refunded.

```python
def process_legacy_deposits(pre: heze.BeaconState, post: BeaconState) -> None:
    bls_pubkey_to_index: dict[BLSPubkey, ValidatorIndex] = {}
    for index, validator in enumerate(pre.validators):
        bls_pubkey_to_index[validator.pubkey] = ValidatorIndex(index)

    pending_deposits = PendingDeposits()
    for deposit in pre.pending_deposits:
        if deposit.pubkey in bls_pubkey_to_index:
            validator_index = bls_pubkey_to_index[deposit.pubkey]
            xmss_pubkey = post.validators[validator_index].pubkey
            deposit_pubkey = Bytes48(XMSS_DEPOSIT_PREFIX + xmss_pubkey)
        elif is_legacy_pubkey(deposit.pubkey):
            deposit_pubkey = deposit.pubkey
        else:
            continue

        pending_deposits.append(
            PendingDeposit(
                pubkey=deposit_pubkey,
                withdrawal_credentials=deposit.withdrawal_credentials,
                amount=deposit.amount,
                signature=deposit.signature,
                slot=deposit.slot,
            )
        )

    post.pending_deposits = pending_deposits
```

#### New `process_legacy_partial_withdrawals`

*Note*: Pending partial withdrawals of legacy validators are discarded, since
these validators have initiated an exit by the end of the upgrade. The balance
reserved for these withdrawals is excluded from consolidations by
`apply_consolidation` and remains with the validator.

```python
def process_legacy_partial_withdrawals(pre: heze.BeaconState, post: BeaconState) -> None:
    pending_partial_withdrawals = PendingPartialWithdrawals()
    for withdrawal in pre.pending_partial_withdrawals:
        if not is_legacy_validator(pre, post, withdrawal.validator_index):
            pending_partial_withdrawals.append(withdrawal)

    post.pending_partial_withdrawals = pending_partial_withdrawals
```

#### New `initialize_attesting_set`

*[New in Izar:EIP8558]*

*Note*: The core of the current epoch is its largest non-exiting candidates,
with no entry budget, and the next epoch keeps that core. Each needs at least
`SLOTS_PER_EPOCH` active, unslashed candidates, so that each slot's committees
can draw a PTC.

```python
def initialize_attesting_set(state: BeaconState, epoch: Epoch) -> None:
    """
    Initialize the attesting set of the upgrade epoch or the next epoch.
    """
    candidates = get_attesting_candidates(state, epoch)
    if epoch == get_current_epoch(state):
        if epoch > GENESIS_EPOCH:
            state.attesting_sets[(epoch - 1) % ATTESTING_SET_EPOCHS].epoch = epoch - 1
        eligible = [i for i in candidates if state.validators[i].exit_epoch == FAR_FUTURE_EPOCH]
        ranked = sorted(eligible, key=lambda i: get_core_rank(state, epoch, i))
        core = AttestingSetIndices(data=sorted(ranked[:CORE_SIZE]))
    else:
        core = get_attesting_set(state, epoch - 1).core

    core_indices = set(core)
    orbit_candidates = [i for i in candidates if i not in core_indices]
    state.attesting_sets[epoch % ATTESTING_SET_EPOCHS] = AttestingSet(
        epoch=epoch,
        core=core,
        orbit=AttestingSetIndices(data=compute_orbit_indices(state, epoch, orbit_candidates)),
        orbit_candidate_count=Uint64(len(orbit_candidates)),
    )
```

#### New `initialize_duties`

```python
def initialize_duties(state: BeaconState, epoch: Epoch) -> None:
    initialize_attesting_set(state, epoch)
    start = compute_start_slot_at_epoch(epoch) - state.slot
    state.proposer_lookahead[start : start + SLOTS_PER_EPOCH] = get_beacon_proposer_indices(
        state, epoch
    )
    for offset in range(SLOTS_PER_EPOCH):
        slot = compute_start_slot_at_epoch(epoch) + offset
        state.ptc_window[SLOTS_PER_EPOCH + start + offset] = compute_ptc(state, slot)
```

### Builders

#### New `get_eligible_builder_pq_registrations`

*Note*: The upgrade uses the latest builder PQ registration even if it is
unfinalized. Two branches with the same finalized checkpoint can therefore
assign different registered public keys to the same builder.

*Note*: A builder that has not initiated an exit can inherit a PQ registration
for its BLS public key, even if the registration predates the creation of the
current builder registry entry.

```python
def get_eligible_builder_pq_registrations(
    pre: heze.BeaconState,
) -> Sequence[heze.BuilderPQRegistration]:
    """
    Return registrations for builders that have not initiated an exit.
    """
    not_exiting_builder_pubkeys = {
        builder.pubkey for builder in pre.builders if builder.withdrawable_epoch == FAR_FUTURE_EPOCH
    }
    return [
        registration
        for registration in pre.builder_pq_registrations
        if registration.builder_pubkey in not_exiting_builder_pubkeys
    ]
```

#### New `upgrade_builders_to_izar`

```python
def upgrade_builders_to_izar(pre: heze.BeaconState) -> Builders:
    """
    Return the builders with their XMSS public keys. An unregistered builder
    gets a key derived from its BLS public key and is exited.
    """
    epoch = heze.get_current_epoch(pre)
    registered = {
        registration.builder_pubkey: registration.pq_data
        for registration in get_eligible_builder_pq_registrations(pre)
    }
    builders = Builders()
    for builder in pre.builders:
        if builder.pubkey in registered:
            pubkey = XMSSPubkey(registered[builder.pubkey])
            withdrawable_epoch = builder.withdrawable_epoch
        else:
            pubkey = compute_legacy_xmss_pubkey(builder.pubkey)
            withdrawable_epoch = min(builder.withdrawable_epoch, epoch)
        builders.append(
            Builder(
                pubkey=pubkey,
                version=builder.version,
                execution_address=builder.execution_address,
                balance=builder.balance,
                deposit_epoch=builder.deposit_epoch,
                withdrawable_epoch=withdrawable_epoch,
            )
        )
    return builders
```

#### New `compute_builder_pending_withdrawals`

```python
def compute_builder_pending_withdrawals(
    pre: heze.BeaconState,
) -> BuilderPendingWithdrawals:
    """
    Return the builder pending withdrawals, with the pending payments of
    unregistered builders that reached the quorum appended.
    """
    builder_pubkeys = [
        registration.builder_pubkey for registration in get_eligible_builder_pq_registrations(pre)
    ]
    quorum = heze.get_builder_payment_quorum_threshold(pre)
    withdrawals = pre.builder_pending_withdrawals.copy()
    for payment in pre.builder_pending_payments:
        if payment.withdrawal.amount == 0:
            continue
        builder = pre.builders[payment.withdrawal.builder_index]
        if builder.pubkey not in builder_pubkeys and payment.weight >= quorum:
            withdrawals.append(payment.withdrawal)
    return withdrawals
```

#### New `compute_builder_pending_payments`

```python
def compute_builder_pending_payments(pre: heze.BeaconState) -> BuilderPendingPayments:
    """
    Return the builder pending payments, with those of unregistered builders
    cleared.
    """
    builder_pubkeys = [
        registration.builder_pubkey for registration in get_eligible_builder_pq_registrations(pre)
    ]
    payments = []
    for payment in pre.builder_pending_payments:
        if payment.withdrawal.amount == 0:
            payments.append(payment)
            continue
        builder = pre.builders[payment.withdrawal.builder_index]
        if builder.pubkey not in builder_pubkeys:
            payments.append(BuilderPendingPayment.empty())
        else:
            payments.append(payment)
    return BuilderPendingPayments(data=payments)
```

#### New `process_builder_payments`

```python
def process_builder_payments(pre: heze.BeaconState, post: BeaconState) -> None:
    post.builder_pending_payments = compute_builder_pending_payments(pre)
    post.builder_pending_withdrawals = compute_builder_pending_withdrawals(pre)
```

## Fork to Izar

### Fork trigger

The fork is triggered at epoch `IZAR_FORK_EPOCH`.

### Last epoch transition of Heze

Whenever a state is advanced from the last slot of epoch `IZAR_FORK_EPOCH - 1`
to the first slot of epoch `IZAR_FORK_EPOCH`, with or without a block in that
slot, `heze.process_slots` runs `process_last_heze_epoch` in place of
`heze.process_epoch`. `upgrade_to_izar` runs directly after it, once
`state.slot` is that first slot.

#### New `process_last_heze_epoch`

*Note*: `upgrade_to_izar` updates the effective balances instead, after it draws
the duties of the upgrade epoch with the previous ones. The only state that
differs from Heze's is the one that `upgrade_to_izar` takes, which no block or
state root commits to, so Heze itself does not change.

```python
def process_last_heze_epoch(state: heze.BeaconState) -> None:
    """
    Run ``heze.process_epoch``, but keep the effective balances.
    """
    effective_balances = [validator.effective_balance for validator in state.validators]
    heze.process_epoch(state)
    for index, effective_balance in enumerate(effective_balances):
        state.validators[index].effective_balance = effective_balance
```

### Upgrading the state

If `state.slot % SLOTS_PER_EPOCH == 0` and
`compute_epoch_at_slot(state.slot) == IZAR_FORK_EPOCH`, an irregular state
change is made to upgrade to Izar.

*Note*: A validator PQ registration counts only once finalized. Two branches
with the same finalized checkpoint cannot assign different registered public
keys to the same validator. One branch may assign a derived public key while the
other assigns the registered public key.

*Note*: The upgrade ignores a validator PQ registration last updated after the
finalized slot, even if an earlier version was finalized. The last update must
therefore occur by the first slot of epoch `IZAR_FORK_EPOCH - 2`, or earlier if
finality lags.

*Note*: The upgrade redraws proposers and payload timeliness committees for `F`
and `F + 1` because Heze may have selected validators that the upgrade exits.
Each committee of `F - 1` keeps its first `PTC_SIZE_IZAR` members, the members
that the Heze `compute_ptc` selects for the smaller committee, assuming
`PTC_SIZE_IZAR <= PTC_SIZE`.

```python
def upgrade_to_izar(pre: heze.BeaconState) -> BeaconState:
    prepared = prepare_izar_upgrade(pre)
    return complete_izar_upgrade(pre, prepared)
```

#### New `prepare_izar_upgrade`

*Note*: A client can advance the state at the end of `IZAR_FORK_EPOCH - 2` to
the fork without blocks and run this step. It can reuse the result if no
validator PQ registrations were written in the last two epochs of Heze and the
same registrations are finalized in both states.

```python
def prepare_izar_upgrade(pre: heze.BeaconState) -> BeaconState:
    epoch = heze.get_current_epoch(pre)
    prepared = BeaconState.empty()
    prepared.slot = pre.slot
    prepared.validators = upgrade_validators_to_izar(pre)
    mix_epoch = epoch + EPOCHS_PER_HISTORICAL_VECTOR - MIN_SEED_LOOKAHEAD - 1
    mix_index = mix_epoch % EPOCHS_PER_HISTORICAL_VECTOR
    prepared.randao_mixes[mix_index] = pre.randao_mixes[mix_index]
    consolidate_effective_balances(pre, prepared)
    initialize_duties(prepared, epoch)
    return prepared
```

#### New `complete_izar_upgrade`

*Note*: The next epoch uses the RANDAO mix of the last epoch of Heze, but keeps
the first core and uses the same validator balances and slashing flags as the
upgrade epoch. Draw its duties before applying the last epoch's changes.

```python
def complete_izar_upgrade(pre: heze.BeaconState, prepared: BeaconState) -> BeaconState:
    epoch = heze.get_current_epoch(pre)

    post = BeaconState(
        genesis_time=pre.genesis_time,
        genesis_validators_root=pre.genesis_validators_root,
        slot=pre.slot,
        fork=Fork(
            previous_version=pre.fork.current_version,
            # [Modified in Izar]
            current_version=IZAR_FORK_VERSION,
            epoch=epoch,
        ),
        latest_block_header=pre.latest_block_header,
        block_roots=pre.block_roots,
        state_roots=pre.state_roots,
        historical_roots=pre.historical_roots,
        # [Modified in Izar:EIP8530]
        validators=prepared.validators,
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
        # [Modified in Izar:EIP8390]
        # Removed `current_sync_committee`
        # [Modified in Izar:EIP8390]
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
        # [Modified in Izar:EIP8530]
        pending_deposits=PendingDeposits(),
        pending_partial_withdrawals=PendingPartialWithdrawals(),
        pending_consolidations=PendingConsolidations(),
        # [Modified in Izar:EIP8530]
        proposer_lookahead=prepared.proposer_lookahead,
        # [Modified in Izar:EIP8530]
        builders=upgrade_builders_to_izar(pre),
        next_withdrawal_builder_index=pre.next_withdrawal_builder_index,
        execution_payload_availability=pre.execution_payload_availability,
        # [Modified in Izar:EIP8530]
        builder_pending_payments=BuilderPendingPayments(),
        # [Modified in Izar:EIP8530]
        builder_pending_withdrawals=BuilderPendingWithdrawals(),
        latest_execution_payload_bid=pre.latest_execution_payload_bid,
        payload_expected_withdrawals=pre.payload_expected_withdrawals,
        # [Modified in Izar]
        ptc_window=prepared.ptc_window,
        # [Modified in Izar:EIP8530]
        # Removed `validator_pq_registrations`
        # [Modified in Izar:EIP8530]
        # Removed `builder_pq_registrations`
        # [New in Izar:EIP8558]
        attesting_sets=prepared.attesting_sets,
        # [New in Izar:EIP8558]
        core_entry_balance=Gwei(0),
    )

    initialize_duties(post, epoch + 1)

    # Truncate the PTCs of the previous epoch
    for offset in range(SLOTS_PER_EPOCH):
        truncated_ptc = pre.ptc_window[offset][:PTC_SIZE_IZAR]
        post.ptc_window[offset] = PayloadTimelinessCommittee(data=truncated_ptc)

    for index, validator in enumerate(pre.validators):
        if index == len(post.validators):
            post.validators.append(get_legacy_validator(validator, epoch))
        upgraded = post.validators[index]
        if is_legacy_validator(pre, post, ValidatorIndex(index)):
            upgraded.max_effective_balance = heze.get_max_effective_balance(validator)
        if heze.has_execution_withdrawal_credential(validator):
            upgraded.execution_address = ExecutionAddress(validator.withdrawal_credentials[12:])
        upgraded.activation_eligibility_epoch = validator.activation_eligibility_epoch
        upgraded.activation_epoch = validator.activation_epoch
        upgraded.withdrawable_epoch = validator.withdrawable_epoch

    process_consolidations(pre, post)
    process_legacy_deposits(pre, post)
    process_legacy_partial_withdrawals(pre, post)
    process_builder_payments(pre, post)
    initiate_legacy_validator_exits(pre, post)
    process_effective_balance_updates(post)

    return post
```
