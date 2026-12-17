# Izar -- Fork Logic

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Configs](#configs)
- [Helpers](#helpers)
  - [New `is_finalized_pq_registration`](#new-is_finalized_pq_registration)
  - [New `get_validator_pq_registrations`](#new-get_validator_pq_registrations)
  - [New `get_builder_pq_registrations`](#new-get_builder_pq_registrations)
  - [New `get_live_validator_indices`](#new-get_live_validator_indices)
  - [New `compute_validators`](#new-compute_validators)
  - [New `compute_vrf_roots`](#new-compute_vrf_roots)
  - [New `compute_builders`](#new-compute_builders)
  - [New `compute_pending_deposits`](#new-compute_pending_deposits)
  - [New `compute_builder_pending_withdrawals`](#new-compute_builder_pending_withdrawals)
  - [New `compute_builder_pending_payments`](#new-compute_builder_pending_payments)
  - [New `initialize_attesting_sets`](#new-initialize_attesting_sets)
- [Fork to Izar](#fork-to-izar)
  - [Fork trigger](#fork-trigger)
  - [Upgrading the state](#upgrading-the-state)

<!-- mdformat-toc end -->

## Introduction

This document describes the process of the Izar upgrade.

## Configs

Warning: this configuration is not definitive.

| Name                | Value                                 |
| ------------------- | ------------------------------------- |
| `IZAR_FORK_VERSION` | `Version("0x09000000")`               |
| `IZAR_FORK_EPOCH`   | `Epoch(18446744073709551615)` **TBD** |

## Helpers

### New `is_finalized_pq_registration`

*[New in Izar:EIP8530]*

*Note*: A registration counts only once finalized, as a pending deposit is
processed only once finalized. Branches that agree on finality then give each
validator or builder the same key, or the derived key on one of them, never two
keys anyone can sign with. A registration last written after the finalized slot
does not count, even if an earlier version of it was finalized. It stays in
`validator_pq_registrations` as written, for a later fork.

```python
def is_finalized_pq_registration(pre: heze.BeaconState, slot: Slot) -> bool:
    """
    Check if a registration last written at ``slot`` is finalized in ``pre``.
    """
    return slot <= compute_start_slot_at_epoch(pre.finalized_checkpoint.epoch)
```

### New `get_validator_pq_registrations`

*[New in Izar:EIP8530]*

*Note*: Anyone can compute the key derived from a validator's BLS public key, so
a registration of it is ignored. Otherwise, two validators could share the same
XMSS public key.

*Note*: `LIVE_SET_CUTOFF_EPOCH` seals the pool of registrations that make a
validator live at the upgrade: a registration last written after the start of
that epoch does not count here, even if finalized. Heze overwrites a
registration in place, so a later write by the owner of a counted registration
takes its validator out of the pool. The first core is drawn from the pool
without entry churn, see `initialize_attesting_sets`, so after the cutoff no
validator outside the pool can enter it. A validator waiting to activate can
register for itself in Heze, and becomes live if it activates after the cutoff
but before the upgrade. The cutoff seals which registrations count, not who
makes them, so the decision to schedule the upgrade has to screen who holds the
pool. A registration that does not count here stays in
`validator_pq_registrations`, and `process_pq_registrations` makes its validator
live once it is finalized.

```python
def get_validator_pq_registrations(
    pre: heze.BeaconState,
) -> Sequence[heze.ValidatorPQRegistration]:
    """
    Return the finalized registrations of validators for themselves, last
    written by the cutoff, except those whose XMSS public key is derived from
    the BLS public key of a validator.
    """
    legacy_pubkeys = [compute_legacy_xmss_pubkey(validator.pubkey) for validator in pre.validators]
    cutoff_epoch = min(pre.finalized_checkpoint.epoch, LIVE_SET_CUTOFF_EPOCH)
    return [
        registration
        for registration in pre.validator_pq_registrations
        if registration.slot <= compute_start_slot_at_epoch(cutoff_epoch)
        and registration.target_index == registration.validator_index
        and XMSSPubkey(registration.pq_data[:40]) not in legacy_pubkeys
    ]
```

### New `get_builder_pq_registrations`

*[New in Izar:EIP8530]*

```python
def get_builder_pq_registrations(
    pre: heze.BeaconState,
) -> Sequence[heze.BuilderPQRegistration]:
    """
    Return the finalized builder registrations, except those whose XMSS public
    key is derived from the BLS public key of a builder.
    """
    legacy_pubkeys = [compute_legacy_xmss_pubkey(builder.pubkey) for builder in pre.builders]
    return [
        registration
        for registration in pre.builder_pq_registrations
        if is_finalized_pq_registration(pre, registration.slot)
        and XMSSPubkey(registration.pq_data) not in legacy_pubkeys
    ]
```

### New `get_live_validator_indices`

*[New in Izar:V-early]*

*Note*: A registered validator is live if it is active, unslashed and not
exiting at the upgrade. Every live validator is an attesting candidate; the
attesting set, drawn from them, bounds the signatures of a block, see
`initialize_attesting_sets`.

```python
def get_live_validator_indices(pre: heze.BeaconState) -> set[ValidatorIndex]:
    """
    Return the validators that sign with XMSS after the upgrade.
    """
    epoch = heze.get_current_epoch(pre)
    return {
        registration.validator_index
        for registration in get_validator_pq_registrations(pre)
        if heze.is_active_validator(pre.validators[registration.validator_index], epoch)
        and not pre.validators[registration.validator_index].slashed
        and pre.validators[registration.validator_index].exit_epoch == FAR_FUTURE_EPOCH
    }
```

### New `compute_validators`

*[New in Izar:EIP8530:V-early]*

*Note*: A live validator's `pubkey` becomes `XMSS_DEPOSIT_PREFIX` followed by
its registered XMSS public key. Every other validator keeps its BLS public key,
which no XMSS signature verifies against. One that is not exiting is frozen: its
exit epoch is the upgrade epoch and its withdrawable epoch stays
`FAR_FUTURE_EPOCH`, so it has no duties, no rewards and no penalties, and keeps
its balance until a later fork lets it re-enter or exit. One that is exiting, or
slashed, stops at the upgrade epoch at the latest and keeps its withdrawable
epoch. Every validator keeps its withdrawal credentials. A registered validator
that is not live keeps its registration in `validator_pq_registrations` for that
later fork.

```python
def compute_validators(pre: heze.BeaconState) -> Validators:
    """
    Return the validators, live ones with their XMSS public keys and every other
    one frozen or keeping its exit.
    """
    epoch = heze.get_current_epoch(pre)
    live_indices = get_live_validator_indices(pre)
    registered = {
        registration.validator_index: registration
        for registration in get_validator_pq_registrations(pre)
        if registration.validator_index in live_indices
    }
    validators = Validators()
    for index, validator in enumerate(pre.validators):
        validator = validator.copy()
        if ValidatorIndex(index) in registered:
            pq_data = registered[ValidatorIndex(index)].pq_data
            validator.pubkey = Bytes48(XMSS_DEPOSIT_PREFIX + pq_data[:40])
        else:
            validator.exit_epoch = min(validator.exit_epoch, epoch)
        validators.append(validator)
    return validators
```

### New `compute_vrf_roots`

*[New in Izar:phase0-validator]*

```python
def compute_vrf_roots(pre: heze.BeaconState, validators: Validators) -> VRFRoots:
    """
    Return each validator's VRF root: the registered one of a live validator,
    and the one derived from the BLS public key of every other validator.
    """
    vrf_roots = VRFRoots()
    registrations = {
        registration.validator_index: registration
        for registration in get_validator_pq_registrations(pre)
    }
    for index, validator in enumerate(validators):
        if is_legacy_pubkey(validator.pubkey):
            vrf_roots.append(compute_legacy_vrf_root(validator.pubkey))
        else:
            vrf_roots.append(VRFRoot(registrations[ValidatorIndex(index)].pq_data[40:]))
    return vrf_roots
```

### New `compute_builders`

*[New in Izar:EIP8530]*

```python
def compute_builders(pre: heze.BeaconState) -> Builders:
    """
    Return the builders with their XMSS public keys. An unregistered builder
    gets a key derived from its BLS public key and is exited.
    """
    epoch = heze.get_current_epoch(pre)
    registered = {
        registration.builder_pubkey: registration.pq_data
        for registration in get_builder_pq_registrations(pre)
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

### New `compute_pending_deposits`

*[New in Izar:EIP8530]*

*Note*: A pending deposit for a validator that does not exist yet keeps its BLS
public key. The validator it creates after the upgrade is exited at once, so the
deposit is refunded to the execution address of its withdrawal credentials. A
deposit with BLS withdrawal credentials creates no validator and is not
refunded. One that names an XMSS public key is not valid before the upgrade and
is removed, as it could otherwise create the validator that a deposit behind it
is refunded through.

```python
def compute_pending_deposits(pre: heze.BeaconState, validators: Validators) -> PendingDeposits:
    """
    Return the pending deposits, with those for existing validators updated to
    their XMSS public keys and the others that name an XMSS public key removed.
    """
    validator_pubkeys = [validator.pubkey for validator in pre.validators]
    pending_deposits = PendingDeposits()
    for deposit in pre.pending_deposits:
        if deposit.pubkey in validator_pubkeys:
            # [Modified in Izar:phase0-validator]
            validator_pubkey = validators[validator_pubkeys.index(deposit.pubkey)].pubkey
            if is_legacy_pubkey(validator_pubkey):
                # A frozen validator keeps its BLS public key, and its deposits
                # name the key derived from it, which it is found by
                pubkey = Bytes48(XMSS_DEPOSIT_PREFIX + compute_legacy_xmss_pubkey(validator_pubkey))
            else:
                pubkey = validator_pubkey
        elif is_legacy_pubkey(deposit.pubkey):
            pubkey = deposit.pubkey
        else:
            continue
        pending_deposits.append(
            PendingDeposit(
                pubkey=pubkey,
                withdrawal_credentials=deposit.withdrawal_credentials,
                amount=deposit.amount,
                signature=deposit.signature,
                slot=deposit.slot,
            )
        )
    return pending_deposits
```

### New `compute_builder_pending_withdrawals`

*[New in Izar:EIP8530]*

```python
def compute_builder_pending_withdrawals(
    pre: heze.BeaconState,
) -> BuilderPendingWithdrawals:
    """
    Return the builder pending withdrawals, with the pending payments of
    unregistered builders that reached the quorum appended.
    """
    builder_pubkeys = [
        registration.builder_pubkey for registration in get_builder_pq_registrations(pre)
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

### New `compute_builder_pending_payments`

*[New in Izar:EIP8530]*

```python
def compute_builder_pending_payments(pre: heze.BeaconState) -> BuilderPendingPayments:
    """
    Return the builder pending payments, with those of unregistered builders
    cleared.
    """
    builder_pubkeys = [
        registration.builder_pubkey for registration in get_builder_pq_registrations(pre)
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

### New `initialize_attesting_sets`

*[New in Izar:EIP8558]*

*Note*: The core of the upgrade epoch is its largest non-exiting candidates, the
live validators, with no entry budget, and the next epoch keeps that core.
Attesting sets have `MIN_SEED_LOOKAHEAD` epochs of lookahead, so both epochs are
computed here. The attesting set of the epoch before the upgrade is empty, so no
attestation with a target before the upgrade is included after it.

```python
def initialize_attesting_sets(state: BeaconState) -> None:
    """
    Set an empty attesting set for the epoch before the current one, and compute
    the attesting sets of the current epoch and the next.
    """
    epoch = get_current_epoch(state)
    previous_epoch = Epoch(epoch - 1)
    state.attesting_sets[previous_epoch % ATTESTING_SET_EPOCHS] = AttestingSet(
        epoch=previous_epoch,
        core=AttestingSetIndices(),
        orbit=AttestingSetIndices(),
        orbit_candidate_count=Uint64(0),
    )
    eligible = {
        index
        for index in get_attesting_candidates(state, epoch)
        if state.validators[index].exit_epoch == FAR_FUTURE_EPOCH
    }
    ranked = sorted(eligible, key=lambda index: get_core_rank(state, epoch, index))
    upgrade_core = ranked[:CORE_SIZE]
    core_indices = set(upgrade_core)
    for next_epoch in (epoch, Epoch(epoch + 1)):
        orbit_candidates = [
            index
            for index in get_attesting_candidates(state, next_epoch)
            if index not in core_indices
        ]
        state.attesting_sets[next_epoch % ATTESTING_SET_EPOCHS] = AttestingSet(
            epoch=next_epoch,
            core=AttestingSetIndices(data=upgrade_core),
            orbit=AttestingSetIndices(
                data=compute_orbit_indices(state, next_epoch, orbit_candidates)
            ),
            orbit_candidate_count=Uint64(len(orbit_candidates)),
        )
```

## Fork to Izar

### Fork trigger

The fork is triggered at epoch `IZAR_FORK_EPOCH`.

### Upgrading the state

If `state.slot % SLOTS_PER_EPOCH == 0` and
`compute_epoch_at_slot(state.slot) == IZAR_FORK_EPOCH`, an irregular state
change is made to upgrade to Izar.

*Note*: The execution payload envelope of the last block before the upgrade is
verified against that block's Heze state, so with its builder's BLS key, even
when it arrives after the upgrade, and whether the first block after the upgrade
builds on that block as FULL or as EMPTY. It is the last BLS verification. If
the envelope is never delivered, no BLS verification follows the upgrade.

*Note*: `latest_execution_payload_bid` keeps its `execution_requests_root`,
which may commit to the Heze `ExecutionRequests` type, whose root differs from
that of the upgraded type even for identical content. The upgrade cannot
recompute it because the state stores only the commitment.

*Note*: The proposers and the payload timeliness committees of the upgrade epoch
and the next are drawn again from the upgraded state, since those drawn before
the upgrade can include validators that it exits, which cannot sign, and
committees are drawn from the attesting sets and proposers from the live
validators. Each committee of the epoch before the upgrade keeps its first
`PTC_SIZE_IZAR` members, which are the members that the Heze `compute_ptc`
selects for the smaller committee, assuming `PTC_SIZE_IZAR <= PTC_SIZE`.

```python
def upgrade_to_izar(pre: heze.BeaconState) -> BeaconState:
    epoch = heze.get_current_epoch(pre)
    # [Modified in Izar:V-early]
    # Removed `remove_unfinalized_pq_registrations` and `process_validator_pq_registrations`
    # [New in Izar:EIP8530]
    validators = compute_validators(pre)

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
        validators=validators,
        balances=pre.balances,
        randao_mixes=pre.randao_mixes,
        slashings=pre.slashings,
        # [Modified in Izar:V-early]
        previous_epoch_participation=EpochParticipation(data=[0b0000_0000] * len(pre.validators)),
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
        pending_deposits=compute_pending_deposits(pre, validators),
        pending_partial_withdrawals=pre.pending_partial_withdrawals,
        pending_consolidations=pre.pending_consolidations,
        # [Modified in Izar:EIP8530]
        proposer_lookahead=ProposerLookahead(),
        # [Modified in Izar:EIP8530]
        builders=compute_builders(pre),
        next_withdrawal_builder_index=pre.next_withdrawal_builder_index,
        execution_payload_availability=pre.execution_payload_availability,
        # [Modified in Izar:EIP8530]
        builder_pending_payments=compute_builder_pending_payments(pre),
        # [Modified in Izar:EIP8530]
        builder_pending_withdrawals=compute_builder_pending_withdrawals(pre),
        latest_execution_payload_bid=pre.latest_execution_payload_bid,
        payload_expected_withdrawals=pre.payload_expected_withdrawals,
        # [Modified in Izar]
        ptc_window=PayloadTimelinessCommitteeWindow(
            data=[PayloadTimelinessCommittee(data=ptc[:PTC_SIZE_IZAR]) for ptc in pre.ptc_window]
        ),
        # [Modified in Izar:V-early]
        validator_pq_registrations=pre.validator_pq_registrations,
        # [Modified in Izar:EIP8530]
        # Removed `builder_pq_registrations`
        # [New in Izar:EIP8205]
        validator_preregistrations=ValidatorPreregistrations(),
        # [New in Izar:EIP8205]
        builder_preregistrations=BuilderPreregistrations(),
        # [New in Izar:V-early]
        # [New in Izar:phase0-validator]
        vrf_roots=compute_vrf_roots(pre, validators),
        # [New in Izar:V-early]
        upgrade_total_active_balance=heze.get_total_active_balance(pre),
        # [New in Izar:EIP8558]
        attesting_sets=AttestingSets(),
        # [New in Izar:EIP8558]
        core_entry_balance=Gwei(0),
    )

    # [New in Izar:EIP8558]
    initialize_attesting_sets(post)

    # [New in Izar:EIP8530]
    lookahead: list[ValidatorIndex] = []
    for i in range(MIN_SEED_LOOKAHEAD + 1):
        lookahead.extend(get_beacon_proposer_indices(post, Epoch(epoch + i)))
    post.proposer_lookahead = ProposerLookahead(data=lookahead)

    # [New in Izar:EIP8530]
    for offset in range(SLOTS_PER_EPOCH, len(post.ptc_window)):
        slot = Slot(compute_start_slot_at_epoch(epoch) + offset - SLOTS_PER_EPOCH)
        post.ptc_window[offset] = compute_ptc(post, slot)

    return post
```
