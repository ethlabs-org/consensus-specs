# PQ -- The Beacon Chain

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Types](#types)
  - [New `XMSSPubkey`](#new-xmsspubkey)
  - [New `XMSSSignature`](#new-xmsssignature)
  - [New `XMSSSignatures`](#new-xmsssignatures)
  - [New `VRFProof`](#new-vrfproof)
  - [New `ValidatorPreregistrationRequests`](#new-validatorpreregistrationrequests)
  - [New `ValidatorPreregistrations`](#new-validatorpreregistrations)
  - [New `VoluntaryExitRequests`](#new-voluntaryexitrequests)
  - [Modified `PayloadTimelinessCommittee`](#modified-payloadtimelinesscommittee)
- [Constants](#constants)
  - [XMSS](#xmss)
  - [VRF](#vrf)
  - [Deposits](#deposits)
  - [Execution-layer triggered requests](#execution-layer-triggered-requests)
- [Presets](#presets)
  - [Misc](#misc)
  - [Max operations per block](#max-operations-per-block)
  - [Execution](#execution)
- [Configs](#configs)
  - [Time parameters](#time-parameters)
- [Containers](#containers)
  - [Modified containers](#modified-containers)
    - [`Attestation`](#attestation)
    - [`IndexedAttestation`](#indexedattestation)
    - [`SingleAttestation`](#singleattestation)
    - [`BeaconBlockBody`](#beaconblockbody)
    - [`ExecutionRequests`](#executionrequests)
    - [`BeaconState`](#beaconstate)
    - [`PayloadAttestationMessage`](#payloadattestationmessage)
    - [`SignedBeaconBlock`](#signedbeaconblock)
    - [`SignedBeaconBlockHeader`](#signedbeaconblockheader)
    - [`SignedExecutionPayloadBid`](#signedexecutionpayloadbid)
    - [`SignedExecutionPayloadEnvelope`](#signedexecutionpayloadenvelope)
  - [New containers](#new-containers)
    - [`ValidatorPreregistrationRequest`](#validatorpreregistrationrequest)
    - [`ValidatorPreregistration`](#validatorpreregistration)
    - [`VoluntaryExitRequest`](#voluntaryexitrequest)
- [Helpers](#helpers)
  - [Crypto](#crypto)
    - [New `xmss_sign`](#new-xmss_sign)
    - [New `xmss_verify`](#new-xmss_verify)
  - [Misc](#misc-1)
    - [Modified `compute_ptc`](#modified-compute_ptc)
    - [New `compute_vrf_leaf`](#new-compute_vrf_leaf)
  - [Predicates](#predicates)
    - [New `is_valid_vrf_proof`](#new-is_valid_vrf_proof)
    - [Modified `is_valid_indexed_attestation`](#modified-is_valid_indexed_attestation)
  - [Beacon state accessors](#beacon-state-accessors)
    - [New `get_validator_xmss_pubkey`](#new-get_validator_xmss_pubkey)
    - [New `get_validator_vrf_root`](#new-get_validator_vrf_root)
    - [New `get_builder_xmss_pubkey`](#new-get_builder_xmss_pubkey)
    - [Modified `get_indexed_attestation`](#modified-get_indexed_attestation)
    - [New `get_attestation_signature_count`](#new-get_attestation_signature_count)
    - [New `get_voting_validator_indices`](#new-get_voting_validator_indices)
    - [Modified `get_unslashed_participating_indices`](#modified-get_unslashed_participating_indices)
    - [Modified `get_builder_payment_quorum_threshold`](#modified-get_builder_payment_quorum_threshold)
    - [New `get_validator_preregistration`](#new-get_validator_preregistration)
  - [Beacon state mutators](#beacon-state-mutators)
    - [Modified `initiate_validator_exit`](#modified-initiate_validator_exit)
    - [Modified `initiate_validator_consolidation`](#modified-initiate_validator_consolidation)
    - [Modified `initiate_builder_exit`](#modified-initiate_builder_exit)
    - [New `remove_validator_preregistration`](#new-remove_validator_preregistration)
- [Beacon chain state transition function](#beacon-chain-state-transition-function)
  - [Modified `verify_block_signature`](#modified-verify_block_signature)
  - [Epoch processing](#epoch-processing)
    - [Modified `process_epoch`](#modified-process_epoch)
    - [Modified `process_justification_and_finalization`](#modified-process_justification_and_finalization)
    - [Modified `process_inactivity_updates`](#modified-process_inactivity_updates)
    - [Modified `get_inactivity_penalty_deltas`](#modified-get_inactivity_penalty_deltas)
    - [Modified `apply_pending_deposit`](#modified-apply_pending_deposit)
    - [New `process_preregistration_expiry`](#new-process_preregistration_expiry)
    - [Modified `process_builder_pending_payments`](#modified-process_builder_pending_payments)
  - [Block processing](#block-processing)
    - [Modified `process_block`](#modified-process_block)
    - [Modified `process_randao`](#modified-process_randao)
    - [Parent execution payload](#parent-execution-payload)
      - [Modified `apply_parent_execution_payload`](#modified-apply_parent_execution_payload)
      - [Modified `process_parent_execution_payload`](#modified-process_parent_execution_payload)
    - [Execution payload](#execution-payload)
      - [Modified `get_execution_requests_list`](#modified-get_execution_requests_list)
      - [Modified `verify_execution_payload_envelope_signature`](#modified-verify_execution_payload_envelope_signature)
    - [Execution payload bid](#execution-payload-bid)
      - [Modified `verify_execution_payload_bid_signature`](#modified-verify_execution_payload_bid_signature)
      - [Modified `process_execution_payload_bid`](#modified-process_execution_payload_bid)
    - [Operations](#operations)
      - [Modified `process_operations`](#modified-process_operations)
      - [Modified `process_proposer_slashing`](#modified-process_proposer_slashing)
      - [Deposit requests](#deposit-requests)
        - [Modified `process_deposit_request`](#modified-process_deposit_request)
      - [Modified `process_attestation`](#modified-process_attestation)
      - [Validator preregistration requests](#validator-preregistration-requests)
        - [New `process_validator_preregistration_request`](#new-process_validator_preregistration_request)
      - [Voluntary exit requests](#voluntary-exit-requests)
        - [New `process_voluntary_exit_request`](#new-process_voluntary_exit_request)

<!-- mdformat-toc end -->

## Introduction

PQ is an emergency upgrade that moves the signatures of validators and builders
from BLS to leanXMSS, a hash-based signature scheme that a quantum computer
cannot break. It is the smallest change on top of Heze that does this, and
nothing else.

**Keys.** Validators and builders registered their XMSS public keys before the
upgrade, through the EIP-8483 registrations of Heze, which stay in the state.
From the upgrade on, every signature that a validator or builder makes is an
XMSS signature, verified against its registered key. A validator or builder that
did not register has no XMSS key, so it cannot sign. The BLS public key stays in
the registry as the name of a validator or builder, so execution layer requests
keep their formats. Registrations are no longer processed after the upgrade.

**RANDAO.** XMSS signatures are not unique, so a proposer could grind a
signature-based RANDAO reveal. A validator's registration therefore also holds
its VRF root, the root of a Merkle tree whose leaf for a slot commits to a
secret for that slot. Its RANDAO reveal is the secret for the slot with the
leaf's Merkle branch, a `VRFProof`, which the proposer committed to before the
upgrade. The branch holds only commitments, so it reveals no other secret.

**Exits.** A validator signs its voluntary exit with its XMSS key, and the
system contract verifies the signature, so the voluntary exit request it emits
as an execution layer request carries none. Anyone can submit a signed exit. The
block body no longer has `voluntary_exits`, since their BLS signatures could be
forged.

**Attestations.** XMSS has no aggregation. An attestation instead carries the
XMSS signatures of its attesters concatenated, in the order of its aggregation
bits. A block carries at most `MAX_ATTESTATION_SIGNATURES_PER_BLOCK` attestation
signatures, counting those of its attester slashings. There are no aggregators:
the proposer builds the attestations of its block from the single attestations
it receives.

**Voting committee.** Only the first committee of each slot, the one at
committee index `0`, votes, which bounds the signatures a slot needs to one
committee. Committees are shuffled and looked ahead as before. Each epoch, the
voters are the validators of the first committee of each of its slots, one in
`get_committee_count_per_slot` of the active validators, 1 in 64 at mainnet
scale. An attestation for any other committee is invalid. The other active
validators have no attestation duty in that epoch, and still propose and serve
in the payload timeliness committee. Every validator that registered stays
active.

**Finality.** Justification and finalization follow the same rules, but each
epoch's target votes are weighed against the stake of that epoch's voters
instead of the whole active stake. Checkpoints are justified and finalized as
before, and fork choice and clients consume them as before. Different epochs
have different voters, so two conflicting finalized checkpoints need not make
any validator slashable: finality is not accountable, and holds only while the
voters of each epoch are mostly honest. The weak subjectivity period is computed
as before, but no longer gives its guarantee, which rests on slashable stake.

**Rewards.** An active validator that does not vote in an epoch counts as having
every participation flag in that epoch, so it is paid as an attester that voted
perfectly. Voters are rewarded and penalized as before. In the inactivity leak,
a voter's hit or miss counts once for each epoch in which it does not vote, and
a validator that does not vote keeps its inactivity score and pays its penalty.
So offline stake is drained at the same pace as before, and the leak restores
finality as before.

**Deposits.** Deposits continue. As in EIP-8530, a deposit for a new validator
names `XMSS_DEPOSIT_PREFIX` followed by its XMSS public key, and the first 32
bytes of its signature field are its VRF root. If the key is not registered, the
new validator registers it when the deposit is applied, and is activated as
before, through the activation queue and the deposit churn. A new validator
named by a BLS public key, or by a key that is already registered, has no key to
sign with, so it is exited at once and the validator sweep refunds it. A top-up
is credited as before. A deposit carries no signature, so anyone who sees a
deposit for a new XMSS public key can get a deposit for the same key with its
own withdrawal credentials applied first; the later deposit then tops up that
validator. As in EIP-8530, only a preregistration, described below, protects
against this. Builder deposits continue as before. A builder created after the
upgrade has no XMSS key, so it cannot bid; its builder exit request still
withdraws it.

**Preregistrations.** As in EIP-8205, the holder of a key can first bind the key
to its withdrawal credentials and VRF root, with a preregistration signed by the
key. The system contract verifies the signature, so the preregistration request
it emits carries none. While the binding is active, a deposit for the key is
discarded unless it matches the binding, and the deposit that matches consumes
it. Builders do not preregister, since a builder created after the upgrade
cannot bid.

**Removed.** Sync committees are removed, since their aggregate signatures are
BLS signatures, and with them the light client protocol. `BLSToExecutionChange`
is removed, because its BLS signature could be forged. Blocks no longer carry
payload attestations, whose aggregate signatures are BLS signatures; the payload
timeliness committee, reduced to `PTC_SIZE_PQ` members, still broadcasts its
votes, which fork choice uses as before.

*Note*: This specification is built upon [Heze](../../heze/beacon-chain.md).

## Types

### New `XMSSPubkey`

*[New in PQ]*

```python
class XMSSPubkey(Bytes32):
    """
    A leanXMSS public key.
    """
```

### New `XMSSSignature`

*[New in PQ]*

```python
class XMSSSignature(ByteVector):
    """
    A leanXMSS signature, which carries the index of the leaf it was made at.
    """

    LENGTH = XMSS_SIGNATURE_SIZE
```

### New `XMSSSignatures`

*[New in PQ]*

```python
class XMSSSignatures(ByteList):
    """
    The XMSS signatures of the participants of an attestation, concatenated.
    """

    LIMIT = MAX_VALIDATORS_PER_COMMITTEE * XMSS_SIGNATURE_SIZE
```

### New `VRFProof`

*[New in PQ]*

```python
class VRFProof(Vector[Bytes32]):
    """
    A secret committed to by a leaf of the tree under a validator's VRF root,
    followed by the leaf's Merkle branch.
    """

    LENGTH = VRF_TREE_DEPTH + 1
```

### New `ValidatorPreregistrationRequests`

*[New in PQ:EIP8205]*

```python
class ValidatorPreregistrationRequests(ProgressiveList[ValidatorPreregistrationRequest]):
    """
    The validator preregistration requests pertaining to a single execution
    payload.
    """
```

### New `ValidatorPreregistrations`

*[New in PQ:EIP8205]*

```python
class ValidatorPreregistrations(ProgressiveList[ValidatorPreregistration]):
    """
    The validator preregistrations stored in the beacon state.
    """
```

### New `VoluntaryExitRequests`

*[New in PQ]*

```python
class VoluntaryExitRequests(ProgressiveList[VoluntaryExitRequest]):
    """
    The voluntary exit requests pertaining to a single execution payload.
    """
```

### Modified `PayloadTimelinessCommittee`

*[Modified in PQ]*

```python
class PayloadTimelinessCommittee(Vector[ValidatorIndex]):
    """
    The payload timeliness committee of a slot.
    """

    # [Modified in PQ]
    LENGTH = PTC_SIZE_PQ
```

## Constants

### XMSS

*[New in PQ]*

| Name                  | Value          |
| --------------------- | -------------- |
| `XMSS_SIGNATURE_SIZE` | `Uint64(2404)` |

### VRF

*[New in PQ]*

| Name              | Value         |
| ----------------- | ------------- |
| `VRF_TREE_DEPTH`  | `Uint64(31)`  |
| `VRF_LEAF_DOMAIN` | `b"VRF_LEAF"` |

### Deposits

*[New in PQ]*

| Name                  | Value       |
| --------------------- | ----------- |
| `XMSS_DEPOSIT_PREFIX` | `Bytes16()` |

*Note*: A compressed BLS public key always has the top bit of its first byte
set, so no BLS public key starts with `XMSS_DEPOSIT_PREFIX`.

### Execution-layer triggered requests

*[New in PQ:EIP8205]*

| Name                                     | Value            |
| ---------------------------------------- | ---------------- |
| `VALIDATOR_PREREGISTRATION_REQUEST_TYPE` | `Bytes1("0x07")` |

*[New in PQ]*

| Name                          | Value            |
| ----------------------------- | ---------------- |
| `VOLUNTARY_EXIT_REQUEST_TYPE` | `Bytes1("0x09")` |

## Presets

### Misc

*[New in PQ]*

| Name          | Value                  |
| ------------- | ---------------------- |
| `PTC_SIZE_PQ` | `Uint64(2**7)` (= 128) |

### Max operations per block

*[New in PQ]*

| Name                                   | Value                     |
| -------------------------------------- | ------------------------- |
| `MAX_ATTESTATION_SIGNATURES_PER_BLOCK` | `Uint64(2**10)` (= 1,024) |

*Note*: `MAX_ATTESTATION_SIGNATURES_PER_BLOCK` is two slots of a full voting
committee while there are at most `2**20` active validators. A committee then
has at most `2**20 // (SLOTS_PER_EPOCH * MAX_COMMITTEES_PER_SLOT) = 512`
members, about 293 with 600,000 active validators, so a block after a missed
slot carries both slots' attestations. It bounds the attestation signatures of a
block, those of attester slashings included, to about 2.35 MiB, however votes
split across heads. `MAX_ATTESTATIONS_ELECTRA` attestations leave room for
several distinct votes per slot in such a block.

### Execution

*[New in PQ]*

| Name                                      | Value                 |
| ----------------------------------------- | --------------------- |
| `MAX_VOLUNTARY_EXIT_REQUESTS_PER_PAYLOAD` | `Uint64(2**4)` (= 16) |

*[New in PQ:EIP8205]*

| Name                                                 | Value                       |
| ---------------------------------------------------- | --------------------------- |
| `MAX_VALIDATOR_PREREGISTRATION_REQUESTS_PER_PAYLOAD` | `Uint64(2**6)` (= 64)       |
| `VALIDATOR_PREREGISTRATIONS_LIMIT`                   | `Uint64(2**19)` (= 524,288) |
| `PREREGISTRATION_EXPIRY_EPOCHS`                      | `Epoch(2**13)` (= 8,192)    |

## Configs

### Time parameters

*[New in PQ]*

| Name                                           | Value                     |
| ---------------------------------------------- | ------------------------- |
| `UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY` | `Epoch(2**14)` (= 16,384) |

## Containers

### Modified containers

#### `Attestation`

*[Modified in PQ]*

*Note*: `signature` holds one XMSS signature for each set bit of
`aggregation_bits`, in the same order: by committee index ascending, then by
position in the committee.

```python
class Attestation(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=4)

    aggregation_bits: AggregationBits
    data: AttestationData
    # [Modified in PQ]
    signature: XMSSSignatures
    committee_bits: CommitteeBits
```

#### `IndexedAttestation`

*[Modified in PQ]*

*Note*: `signature` holds one XMSS signature for each of `attesting_indices`, in
the same order.

```python
class IndexedAttestation(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=3)

    attesting_indices: AttestingIndices
    data: AttestationData
    # [Modified in PQ]
    signature: XMSSSignatures
```

#### `SingleAttestation`

*[Modified in PQ]*

```python
class SingleAttestation(Container):
    committee_index: CommitteeIndex
    attester_index: ValidatorIndex
    data: AttestationData
    # [Modified in PQ]
    signature: XMSSSignature
```

#### `BeaconBlockBody`

*[Modified in PQ]*

```python
class BeaconBlockBody(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=13, gaps=(1, 6, 7, 8, 9, 11))

    # [Modified in PQ]
    randao_reveal: VRFProof
    graffiti: Bytes32
    proposer_slashings: ProposerSlashings
    attester_slashings: AttesterSlashings
    attestations: Attestations
    # [Modified in PQ]
    # Removed `voluntary_exits`
    # [Modified in PQ]
    # Removed `sync_aggregate`
    # [Modified in PQ]
    # Removed `bls_to_execution_changes`
    signed_execution_payload_bid: SignedExecutionPayloadBid
    # [Modified in PQ]
    # Removed `payload_attestations`
    parent_execution_requests: ExecutionRequests
```

#### `ExecutionRequests`

*[Modified in PQ]*

```python
class ExecutionRequests(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=9)

    deposits: DepositRequests
    withdrawals: WithdrawalRequests
    consolidations: ConsolidationRequests
    builder_deposits: BuilderDepositRequests
    builder_exits: BuilderExitRequests
    validator_pq_registrations: ValidatorPQRegistrationRequests
    builder_pq_registrations: BuilderPQRegistrationRequests
    # [New in PQ]
    voluntary_exits: VoluntaryExitRequests
    # [New in PQ:EIP8205]
    validator_preregistrations: ValidatorPreregistrationRequests
```

#### `BeaconState`

*[Modified in PQ]*

*Note*: `validator_pq_registrations` and `builder_pq_registrations` hold the
XMSS public keys of the validators and builders that registered, and of the
validators that entered by deposit after the upgrade, which every signature
after the upgrade is verified against, and the VRF roots of the validators.

```python
class BeaconState(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=49, gaps=(8, 9, 10, 22, 23, 28))

    genesis_time: Uint64
    genesis_validators_root: Root
    slot: Slot
    fork: Fork
    latest_block_header: BeaconBlockHeader
    block_roots: BlockRoots
    state_roots: StateRoots
    historical_roots: HistoricalRoots
    validators: Validators
    balances: Balances
    randao_mixes: RandaoMixes
    slashings: Slashings
    previous_epoch_participation: EpochParticipation
    current_epoch_participation: EpochParticipation
    justification_bits: JustificationBits
    previous_justified_checkpoint: Checkpoint
    current_justified_checkpoint: Checkpoint
    finalized_checkpoint: Checkpoint
    inactivity_scores: InactivityScores
    # [Modified in PQ]
    # Removed `current_sync_committee`
    # [Modified in PQ]
    # Removed `next_sync_committee`
    latest_block_hash: Hash32
    next_withdrawal_index: WithdrawalIndex
    next_withdrawal_validator_index: ValidatorIndex
    historical_summaries: HistoricalSummaries
    deposit_balance_to_consume: Gwei
    exit_balance_to_consume: Gwei
    earliest_exit_epoch: Epoch
    consolidation_balance_to_consume: Gwei
    earliest_consolidation_epoch: Epoch
    pending_deposits: PendingDeposits
    pending_partial_withdrawals: PendingPartialWithdrawals
    pending_consolidations: PendingConsolidations
    proposer_lookahead: ProposerLookahead
    builders: Builders
    next_withdrawal_builder_index: BuilderIndex
    execution_payload_availability: ExecutionPayloadAvailability
    builder_pending_payments: BuilderPendingPayments
    builder_pending_withdrawals: BuilderPendingWithdrawals
    latest_execution_payload_bid: ExecutionPayloadBid
    payload_expected_withdrawals: Withdrawals
    ptc_window: PayloadTimelinessCommitteeWindow
    validator_pq_registrations: ValidatorPQRegistrations
    builder_pq_registrations: BuilderPQRegistrations
    # [New in PQ:EIP8205]
    validator_preregistrations: ValidatorPreregistrations
```

#### `PayloadAttestationMessage`

*[Modified in PQ]*

```python
class PayloadAttestationMessage(Container):
    validator_index: ValidatorIndex
    data: PayloadAttestationData
    # [Modified in PQ]
    signature: XMSSSignature
```

#### `SignedBeaconBlock`

*[Modified in PQ]*

```python
class SignedBeaconBlock(Container):
    message: BeaconBlock
    # [Modified in PQ]
    signature: XMSSSignature
```

#### `SignedBeaconBlockHeader`

*[Modified in PQ]*

```python
class SignedBeaconBlockHeader(Container):
    message: BeaconBlockHeader
    # [Modified in PQ]
    signature: XMSSSignature
```

#### `SignedExecutionPayloadBid`

*[Modified in PQ]*

```python
class SignedExecutionPayloadBid(Container):
    message: ExecutionPayloadBid
    # [Modified in PQ]
    signature: XMSSSignature
```

#### `SignedExecutionPayloadEnvelope`

*[Modified in PQ]*

```python
class SignedExecutionPayloadEnvelope(Container):
    message: ExecutionPayloadEnvelope
    # [Modified in PQ]
    signature: XMSSSignature
```

### New containers

#### `ValidatorPreregistrationRequest`

*[New in PQ:EIP8205]*

*Note*: Before it emits a request, the system contract verifies that the binding
is signed by `pubkey`. The request therefore carries no signature.

```python
class ValidatorPreregistrationRequest(Container):
    pubkey: XMSSPubkey
    withdrawal_credentials: Bytes32
    vrf_root: Root
```

#### `ValidatorPreregistration`

*[New in PQ:EIP8205]*

*Note*: `expiry_epoch` is the absolute deadline computed when the
preregistration is stored. A later change to `PREREGISTRATION_EXPIRY_EPOCHS`
therefore affects only newly stored records.

```python
class ValidatorPreregistration(Container):
    pubkey: XMSSPubkey
    withdrawal_credentials: Bytes32
    vrf_root: Root
    expiry_epoch: Epoch
```

#### `VoluntaryExitRequest`

*[New in PQ]*

*Note*: Before it emits a request, the system contract verifies that the exit is
signed by `pubkey`. The request therefore carries no signature.

```python
class VoluntaryExitRequest(Container):
    pubkey: XMSSPubkey
```

## Helpers

### Crypto

#### New `xmss_sign`

*[New in PQ]*

*Note*: An XMSS key can sign once at each leaf. A signer must never sign two
messages at the same leaf, see the
[honest validator guide](./validator.md#protection-best-practices).

```python
def xmss_sign(privkey: Bytes32, leaf_index: Uint64, message: Bytes32) -> XMSSSignature:
    """
    Return the signature of ``message`` at ``leaf_index``.
    """
    return XMSSSignature(xmss.Sign(privkey, leaf_index, message))
```

#### New `xmss_verify`

*[New in PQ]*

```python
def xmss_verify(pubkey: XMSSPubkey, message: Bytes32, signature: XMSSSignature) -> bool:
    """
    Return ``True`` only if ``signature`` is a signature of ``message`` by
    ``pubkey`` at the leaf that ``signature`` carries.
    """
    return xmss.Verify(pubkey, message, signature)
```

### Misc

#### Modified `compute_ptc`

*[Modified in PQ]*

```python
def compute_ptc(state: BeaconState, slot: Slot) -> PayloadTimelinessCommittee:
    """
    Get the payload timeliness committee, with possible duplicates, for the given ``slot``.
    """
    epoch = compute_epoch_at_slot(slot)
    seed = sha256(get_seed(state, epoch, DOMAIN_PTC_ATTESTER) + uint_to_bytes(slot))
    indices: list[ValidatorIndex] = []
    # Concatenate all committees for this slot in order
    committees_per_slot = get_committee_count_per_slot(state, epoch)
    for i in range(committees_per_slot):
        committee = get_beacon_committee(state, slot, CommitteeIndex(i))
        indices.extend(committee)
    return PayloadTimelinessCommittee(
        data=compute_balance_weighted_selection(
            state,
            indices,
            seed,
            # [Modified in PQ]
            size=PTC_SIZE_PQ,
            shuffle_indices=False,
        )
    )
```

#### New `compute_vrf_leaf`

*[New in PQ]*

*Note*: A leaf commits to its index as well as its secret, so no two leaves of a
tree are the same, even if its secrets repeat. A validator cannot save work by
repeating a small subtree in place of computing the whole tree.

```python
def compute_vrf_leaf(secret: Bytes32, index: Uint64) -> Bytes32:
    """
    Return the leaf at ``index`` of a VRF tree, which commits to ``secret``.
    """
    return keccak256(VRF_LEAF_DOMAIN + secret + uint_to_bytes(index))
```

### Predicates

#### New `is_valid_vrf_proof`

*[New in PQ]*

```python
def is_valid_vrf_proof(
    state: BeaconState,
    validator_index: ValidatorIndex,
    slot: Slot,
    proof: VRFProof,
) -> bool:
    """
    Check that ``proof`` reveals the secret that the leaf at index ``slot`` of
    the tree under the VRF root of the validator at ``validator_index`` commits
    to.
    """
    value = compute_vrf_leaf(proof[0], Uint64(slot))
    for height in range(VRF_TREE_DEPTH):
        if slot // (2**height) % 2:
            value = keccak256(proof[height + 1] + value)
        else:
            value = keccak256(value + proof[height + 1])
    return value == get_validator_vrf_root(state, validator_index)
```

#### Modified `is_valid_indexed_attestation`

*[Modified in PQ]*

```python
def is_valid_indexed_attestation(
    state: BeaconState, indexed_attestation: IndexedAttestation
) -> bool:
    """
    Check if ``indexed_attestation`` is not empty, has sorted and unique indices and has a valid signature for each index.
    """
    # Verify indices are sorted and unique
    indices = indexed_attestation.attesting_indices
    if (
        len(indices) == 0
        or len(indices) > MAX_VALIDATORS_PER_COMMITTEE * MAX_COMMITTEES_PER_SLOT
        or list(indices) != sorted(set(indices))
    ):
        return False
    # [Modified in PQ]
    # Verify one signature for each index
    if len(indexed_attestation.signature) != len(indices) * XMSS_SIGNATURE_SIZE:
        return False
    domain = get_domain(state, DOMAIN_BEACON_ATTESTER, indexed_attestation.data.target.epoch)
    signing_root = compute_signing_root(indexed_attestation.data, domain)
    for i, index in enumerate(indices):
        signature = XMSSSignature(
            indexed_attestation.signature[i * XMSS_SIGNATURE_SIZE : (i + 1) * XMSS_SIGNATURE_SIZE]
        )
        if not xmss_verify(get_validator_xmss_pubkey(state, index), signing_root, signature):
            return False
    return True
```

### Beacon state accessors

#### New `get_validator_xmss_pubkey`

*[New in PQ]*

*Note*: A validator that did not register has no XMSS public key. It gets the
zero key, which no signature verifies against.

```python
def get_validator_xmss_pubkey(state: BeaconState, index: ValidatorIndex) -> XMSSPubkey:
    """
    Return the XMSS public key that the validator at ``index`` registered.
    """
    for registration in state.validator_pq_registrations:
        if registration.validator_index == index:
            return XMSSPubkey(registration.pq_data[:32])
    return XMSSPubkey()
```

#### New `get_validator_vrf_root`

*[New in PQ]*

*Note*: A validator that did not register has no VRF root. It gets the zero
root, which no proof verifies against.

```python
def get_validator_vrf_root(state: BeaconState, index: ValidatorIndex) -> Root:
    """
    Return the VRF root that the validator at ``index`` registered.
    """
    for registration in state.validator_pq_registrations:
        if registration.validator_index == index:
            return Root(registration.pq_data[32:])
    return Root()
```

#### New `get_builder_xmss_pubkey`

*[New in PQ]*

*Note*: A builder that did not register has no XMSS public key. It gets the zero
key, which no signature verifies against.

```python
def get_builder_xmss_pubkey(state: BeaconState, builder_index: BuilderIndex) -> XMSSPubkey:
    """
    Return the XMSS public key that the builder at ``builder_index`` registered.
    """
    builder_pubkey = state.builders[builder_index].pubkey
    for registration in state.builder_pq_registrations:
        if registration.builder_pubkey == builder_pubkey:
            return XMSSPubkey(registration.pq_data)
    return XMSSPubkey()
```

#### Modified `get_indexed_attestation`

*[Modified in PQ]*

*Note*: The signatures are reordered from the order of the aggregation bits to
the order of the attesting indices. Bytes beyond the signatures of the attesters
are kept at the end, so the length check of `is_valid_indexed_attestation`
rejects them.

```python
def get_indexed_attestation(state: BeaconState, attestation: Attestation) -> IndexedAttestation:
    """
    Return the indexed attestation corresponding to ``attestation``.
    """
    # [New in PQ]
    signatures: dict[ValidatorIndex, bytes] = {}
    offset = 0
    committee_offset = 0
    for committee_index in get_committee_indices(attestation.committee_bits):
        committee = get_beacon_committee(state, attestation.data.slot, committee_index)
        for i, attester_index in enumerate(committee):
            if attestation.aggregation_bits[committee_offset + i]:
                signatures[attester_index] = bytes(
                    attestation.signature[offset : offset + XMSS_SIGNATURE_SIZE]
                )
                offset += XMSS_SIGNATURE_SIZE
        committee_offset += len(committee)
    attesting_indices = sorted(signatures.keys())

    return IndexedAttestation(
        attesting_indices=AttestingIndices(data=attesting_indices),
        data=attestation.data,
        # [Modified in PQ]
        signature=XMSSSignatures(
            data=b"".join(signatures[index] for index in attesting_indices)
            + bytes(attestation.signature[offset:])
        ),
    )
```

#### New `get_attestation_signature_count`

*[New in PQ]*

```python
def get_attestation_signature_count(body: BeaconBlockBody) -> Uint64:
    """
    Return the number of attestation signatures that ``body`` carries, in its
    attestations and its attester slashings.
    """
    return Uint64(
        sum(
            len([bit for bit in attestation.aggregation_bits if bit])
            for attestation in body.attestations
        )
        + sum(
            len(attester_slashing.attestation_1.attesting_indices)
            + len(attester_slashing.attestation_2.attesting_indices)
            for attester_slashing in body.attester_slashings
        )
    )
```

#### New `get_voting_validator_indices`

*[New in PQ]*

*Note*: Committees are shuffled as before, and only the first committee of each
slot votes.

```python
def get_voting_validator_indices(state: BeaconState, epoch: Epoch) -> set[ValidatorIndex]:
    """
    Return the indices of the validators that vote in ``epoch``, those in the
    first committee of each of its slots.
    """
    start_slot = compute_start_slot_at_epoch(epoch)
    return {
        index
        for slot in range(start_slot, start_slot + SLOTS_PER_EPOCH)
        for index in get_beacon_committee(state, Slot(slot), CommitteeIndex(0))
    }
```

#### Modified `get_unslashed_participating_indices`

*[Modified in PQ]*

*Note*: An active validator that does not vote in `epoch` counts as having every
flag, so rewards and penalties treat it as an attester that voted perfectly.
Justification and the inactivity leak count only the voters, see
[`process_justification_and_finalization`](#modified-process_justification_and_finalization)
and [`process_inactivity_updates`](#modified-process_inactivity_updates).

```python
def get_unslashed_participating_indices(
    state: BeaconState, flag_index: int, epoch: Epoch
) -> set[ValidatorIndex]:
    """
    Return the set of validator indices that are both active and unslashed for
    the given ``flag_index`` and ``epoch``, counting those that do not vote in
    ``epoch`` as having every flag.
    """
    assert epoch in (get_previous_epoch(state), get_current_epoch(state))
    if epoch == get_current_epoch(state):
        epoch_participation = state.current_epoch_participation
    else:
        epoch_participation = state.previous_epoch_participation
    active_validator_indices = get_active_validator_indices(state, epoch)
    # [New in PQ]
    voting_indices = get_voting_validator_indices(state, epoch)
    participating_indices = [
        index
        for index in active_validator_indices
        # [Modified in PQ]
        if index not in voting_indices or has_flag(epoch_participation[index], flag_index)
    ]
    return set(filter(lambda index: not state.validators[index].slashed, participating_indices))
```

#### Modified `get_builder_payment_quorum_threshold`

*[Modified in PQ]*

*Note*: The quorum is taken from the stake of the committee that votes in
`slot`, instead of an average slot's share of the active stake.

```python
def get_builder_payment_quorum_threshold(state: BeaconState, slot: Slot) -> Gwei:
    """
    Calculate the quorum threshold for the builder payment of ``slot``.
    """
    # [Modified in PQ]
    committee = get_beacon_committee(state, slot, CommitteeIndex(0))
    quorum = get_total_balance(state, set(committee)) * BUILDER_PAYMENT_THRESHOLD_NUMERATOR
    return quorum // BUILDER_PAYMENT_THRESHOLD_DENOMINATOR
```

#### New `get_validator_preregistration`

*[New in PQ:EIP8205]*

```python
def get_validator_preregistration(
    state: BeaconState, pubkey: XMSSPubkey
) -> ValidatorPreregistration | None:
    """
    Return the validator preregistration of ``pubkey``, if any.
    """
    for preregistration in state.validator_preregistrations:
        if preregistration.pubkey == pubkey:
            return preregistration
    return None
```

### Beacon state mutators

#### Modified `initiate_validator_exit`

*[Modified in PQ]*

*Note*: The registration holds the validator's XMSS public key, which it signs
with until it exits, and which slashing evidence against it is verified with. An
exit no longer removes it.

```python
def initiate_validator_exit(state: BeaconState, index: ValidatorIndex) -> None:
    """
    Initiate the exit of the validator with index ``index``.
    """
    # Return if validator already initiated exit
    validator = state.validators[index]
    if validator.exit_epoch != FAR_FUTURE_EPOCH:
        return

    # Compute exit queue epoch
    exit_queue_epoch = compute_exit_epoch_and_update_churn(state, validator.effective_balance)

    # Set validator exit epoch and withdrawable epoch
    validator.exit_epoch = exit_queue_epoch
    validator.withdrawable_epoch = validator.exit_epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    # [Modified in PQ]
    # Removed `remove_validator_pq_registration`
```

#### Modified `initiate_validator_consolidation`

*[Modified in PQ]*

*Note*: As for an exit, a consolidation no longer removes the source's
registration.

```python
def initiate_validator_consolidation(
    state: BeaconState, source_index: ValidatorIndex, target_index: ValidatorIndex
) -> None:
    """
    Initiate the consolidation of the validator with index ``source_index`` into
    the validator with index ``target_index``.
    """
    source_validator = state.validators[source_index]
    source_validator.exit_epoch = compute_consolidation_epoch_and_update_churn(
        state, source_validator.effective_balance
    )
    source_validator.withdrawable_epoch = (
        source_validator.exit_epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    state.pending_consolidations.append(
        PendingConsolidation(source_index=source_index, target_index=target_index)
    )
    # [Modified in PQ]
    # Removed `remove_validator_pq_registration`
```

#### Modified `initiate_builder_exit`

*[Modified in PQ]*

*Note*: As for a validator, an exit no longer removes the builder's
registration.

```python
def initiate_builder_exit(state: BeaconState, builder_index: BuilderIndex) -> None:
    """
    Initiate the exit of the builder with index ``index``.
    """
    # Set builder exit epoch
    builder = state.builders[builder_index]
    builder.withdrawable_epoch = get_current_epoch(state) + MIN_BUILDER_WITHDRAWABILITY_DELAY
    # [Modified in PQ]
    # Removed `remove_builder_pq_registration`
```

#### New `remove_validator_preregistration`

*[New in PQ:EIP8205]*

*Note*: Removal preserves the order of the remaining records, which the state
root commits to.

```python
def remove_validator_preregistration(state: BeaconState, pubkey: XMSSPubkey) -> None:
    """
    Remove the validator preregistration of ``pubkey``.
    """
    state.validator_preregistrations = ValidatorPreregistrations(
        data=[
            preregistration
            for preregistration in state.validator_preregistrations
            if preregistration.pubkey != pubkey
        ]
    )
```

## Beacon chain state transition function

### Modified `verify_block_signature`

*[Modified in PQ]*

```python
def verify_block_signature(state: BeaconState, signed_block: SignedBeaconBlock) -> bool:
    proposer_index = signed_block.message.proposer_index
    signing_root = compute_signing_root(
        signed_block.message, get_domain(state, DOMAIN_BEACON_PROPOSER)
    )
    # [Modified in PQ]
    pubkey = get_validator_xmss_pubkey(state, proposer_index)
    return xmss_verify(pubkey, signing_root, signed_block.signature)
```

### Epoch processing

#### Modified `process_epoch`

*[Modified in PQ]*

```python
def process_epoch(state: BeaconState) -> None:
    process_justification_and_finalization(state)
    process_inactivity_updates(state)
    process_rewards_and_penalties(state)
    process_registry_updates(state)
    process_slashings(state)
    process_pending_deposits(state)
    process_pending_consolidations(state)
    process_builder_pending_payments(state)
    process_effective_balance_updates(state)
    process_slashings_reset(state)
    process_randao_mixes_reset(state)
    process_historical_summaries_update(state)
    process_participation_flag_updates(state)
    # [Modified in PQ]
    # Removed `process_sync_committee_updates`
    process_proposer_lookahead(state)
    process_ptc_window(state)
    # [New in PQ:EIP8205]
    process_preregistration_expiry(state)
```

#### Modified `process_justification_and_finalization`

*[Modified in PQ]*

*Note*: Each epoch's target votes are weighed against the stake of that epoch's
voters. The two epochs have different voters, so each side of an epoch's
comparison in `weigh_justification_and_finalization` is multiplied by the other
epoch's voting stake, in increments. Each product is below `2**54`, since the
total stake is below `2**27` increments.

```python
def process_justification_and_finalization(state: BeaconState) -> None:
    # Initial FFG checkpoint values have a `0x00` stub for `root`.
    # Skip FFG updates in the first two epochs to avoid corner cases that might result in modifying this stub.
    if get_current_epoch(state) <= GENESIS_EPOCH + 1:
        return
    # [New in PQ]
    previous_voters = get_voting_validator_indices(state, get_previous_epoch(state))
    current_voters = get_voting_validator_indices(state, get_current_epoch(state))
    # [Modified in PQ]
    previous_indices = previous_voters & get_unslashed_participating_indices(
        state, TIMELY_TARGET_FLAG_INDEX, get_previous_epoch(state)
    )
    # [Modified in PQ]
    current_indices = current_voters & get_unslashed_participating_indices(
        state, TIMELY_TARGET_FLAG_INDEX, get_current_epoch(state)
    )
    # [Modified in PQ]
    previous_total, current_total, previous_target, current_target = (
        get_total_balance(state, indices) // EFFECTIVE_BALANCE_INCREMENT
        for indices in (previous_voters, current_voters, previous_indices, current_indices)
    )
    weigh_justification_and_finalization(
        state,
        Gwei(previous_total * current_total),
        Gwei(previous_target * current_total),
        Gwei(current_target * previous_total),
    )
```

#### Modified `process_inactivity_updates`

*[Modified in PQ]*

*Note*: A validator votes in one epoch of every `get_committee_count_per_slot`
on average, so a voter's hit or miss moves its score that many times as much as
an attestation does today, and the score of a validator that did not vote is
kept. An offline validator's score then rises by `INACTIVITY_SCORE_BIAS` per
epoch on average, as before, in steps at its votes, and the inactivity leak
drains offline stake at the same pace as before. A slashed validator's score
rises by `INACTIVITY_SCORE_BIAS` in every epoch, as before.

```python
def process_inactivity_updates(state: BeaconState) -> None:
    # Skip the genesis epoch as score updates are based on the previous epoch participation
    if get_current_epoch(state) == GENESIS_EPOCH:
        return

    # [New in PQ]
    previous_epoch = get_previous_epoch(state)
    voting_indices = get_voting_validator_indices(state, previous_epoch)
    target_indices = get_unslashed_participating_indices(
        state, TIMELY_TARGET_FLAG_INDEX, previous_epoch
    )
    vote_weight = get_committee_count_per_slot(state, previous_epoch)
    for index in get_eligible_validator_indices(state):
        # [Modified in PQ]
        # Increase the inactivity score of slashed validators and of voters that
        # missed their target, decrease it for voters that hit it, and keep the
        # score of validators that did not vote
        if state.validators[index].slashed:
            state.inactivity_scores[index] += INACTIVITY_SCORE_BIAS
        elif index in voting_indices and index in target_indices:
            state.inactivity_scores[index] = saturating_sub(
                state.inactivity_scores[index], vote_weight
            )
        elif index in voting_indices:
            state.inactivity_scores[index] += INACTIVITY_SCORE_BIAS * vote_weight
        # Decrease the inactivity score of all eligible validators during a leak-free epoch
        if not is_in_inactivity_leak(state):
            state.inactivity_scores[index] = saturating_sub(
                state.inactivity_scores[index], INACTIVITY_SCORE_RECOVERY_RATE
            )
```

#### Modified `get_inactivity_penalty_deltas`

*[Modified in PQ]*

*Note*: Every validator pays the inactivity penalty of its score except the
voters that hit their target. An online validator that did not vote has a score
of zero once it has hit its target in its votes, so it pays nothing.

```python
def get_inactivity_penalty_deltas(state: BeaconState) -> tuple[Sequence[Gwei], Sequence[Gwei]]:
    """
    Return the inactivity penalty deltas by considering timely target participation flags and inactivity scores.
    """
    rewards = [Gwei(0)] * len(state.validators)
    penalties = [Gwei(0)] * len(state.validators)
    previous_epoch = get_previous_epoch(state)
    # [Modified in PQ]
    matching_target_indices = get_voting_validator_indices(
        state, previous_epoch
    ) & get_unslashed_participating_indices(state, TIMELY_TARGET_FLAG_INDEX, previous_epoch)
    for index in get_eligible_validator_indices(state):
        if index not in matching_target_indices:
            penalty_numerator = (
                state.validators[index].effective_balance * state.inactivity_scores[index]
            )
            penalty_denominator = INACTIVITY_SCORE_BIAS * INACTIVITY_PENALTY_QUOTIENT_BELLATRIX
            penalties[index] += penalty_numerator // penalty_denominator
    return rewards, penalties
```

#### Modified `apply_pending_deposit`

*[Modified in PQ]*

*Note*: A deposit that names `XMSS_DEPOSIT_PREFIX` followed by an XMSS public
key that is not registered creates a validator that registers the key, with the
first 32 bytes of the deposit's signature field as its VRF root. It is then
activated as before. A deposit carries no signature, so it is not verified.
Every other new validator has no key to sign with, so it is exited at once,
without consuming exit churn since it was never active, and becomes withdrawable
after `MIN_VALIDATOR_WITHDRAWABILITY_DELAY` epochs, as after any exit, so the
validator sweep refunds its deposit.

```python
def apply_pending_deposit(state: BeaconState, deposit: PendingDeposit) -> None:
    """
    Applies ``deposit`` to the ``state`` without creating validators with BLS withdrawal credentials.
    """
    validator_pubkeys = [validator.pubkey for validator in state.validators]
    # [Modified in PQ]
    if deposit.pubkey in validator_pubkeys:
        validator_index = ValidatorIndex(validator_pubkeys.index(deposit.pubkey))
        increase_balance(state, validator_index, deposit.amount)
        return

    # Do not create validators with BLS withdrawal credentials
    if deposit.withdrawal_credentials[:1] == BLS_WITHDRAWAL_PREFIX:
        return
    # [New in PQ]
    is_xmss_deposit = deposit.pubkey[:16] == XMSS_DEPOSIT_PREFIX
    # Verify the deposit signature (proof of possession) which is not checked by the deposit contract
    # [Modified in PQ]
    if not is_xmss_deposit and not is_valid_deposit_signature(
        deposit.pubkey, deposit.withdrawal_credentials, deposit.amount, deposit.signature
    ):
        return
    # [New in PQ]
    index = get_index_for_new_validator(state)
    add_validator_to_registry(state, deposit.pubkey, deposit.withdrawal_credentials, deposit.amount)

    # [New in PQ]
    # A new validator with an XMSS public key that is not registered registers it
    xmss_pubkey = XMSSPubkey(deposit.pubkey[16:])
    registered_pubkeys = [
        XMSSPubkey(registration.pq_data[:32]) for registration in state.validator_pq_registrations
    ]
    if is_xmss_deposit and xmss_pubkey not in registered_pubkeys:
        pq_data = Bytes64(xmss_pubkey + deposit.signature[:32])
        state.validator_pq_registrations.append(
            ValidatorPQRegistration(validator_index=index, pq_data=pq_data)
        )
        return
    # Every other new validator is exited at once
    current_epoch = get_current_epoch(state)
    validator = state.validators[index]
    validator.exit_epoch = current_epoch
    validator.withdrawable_epoch = current_epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY
```

#### New `process_preregistration_expiry`

*[New in PQ:EIP8205]*

*Note*: Expiry is evaluated against the epoch of the latest payload, since its
execution requests are not applied until the next block. This keeps a
preregistration until every payload before its `expiry_epoch` has had its
requests checked against it, even across empty epochs.

```python
def process_preregistration_expiry(state: BeaconState) -> None:
    """
    Remove the validator preregistrations that have expired.
    """
    latest_payload_epoch = compute_epoch_at_slot(state.latest_execution_payload_bid.slot)
    state.validator_preregistrations = ValidatorPreregistrations(
        data=[
            preregistration
            for preregistration in state.validator_preregistrations
            if latest_payload_epoch < preregistration.expiry_epoch
        ]
    )
```

#### Modified `process_builder_pending_payments`

*[Modified in PQ]*

```python
def process_builder_pending_payments(state: BeaconState) -> None:
    """
    Processes the builder pending payments from the previous epoch.
    """
    # [Modified in PQ]
    start_slot = compute_start_slot_at_epoch(get_previous_epoch(state))
    for offset, payment in enumerate(state.builder_pending_payments[:SLOTS_PER_EPOCH]):
        # [Modified in PQ]
        quorum = get_builder_payment_quorum_threshold(state, Slot(start_slot + offset))
        if payment.weight >= quorum:
            state.builder_pending_withdrawals.append(payment.withdrawal)

    old_payments = state.builder_pending_payments[SLOTS_PER_EPOCH:]
    state.builder_pending_payments[:SLOTS_PER_EPOCH] = old_payments
    new_payments = [BuilderPendingPayment.empty() for _ in range(SLOTS_PER_EPOCH)]
    state.builder_pending_payments[SLOTS_PER_EPOCH:] = new_payments
```

### Block processing

#### Modified `process_block`

*[Modified in PQ]*

*Note*: Without sync aggregates, the sync committee rewards are no longer
issued, which lowers issuance by `SYNC_REWARD_WEIGHT / WEIGHT_DENOMINATOR`. A
proposer is rewarded only for the attestations of voters, so the proposer
rewards for attestations fall by `1 - 1 / get_committee_count_per_slot`.

```python
def process_block(state: BeaconState, block: BeaconBlock) -> None:
    parent_slot = state.latest_block_header.slot
    process_parent_execution_payload(state, block)
    process_block_header(state, block)
    process_withdrawals(state)
    process_execution_payload_bid(state, block.body.signed_execution_payload_bid)
    process_randao(state, block.body)
    process_operations(state, block.body, parent_slot)
    # [Modified in PQ]
    # Removed `process_sync_aggregate`
```

#### Modified `process_randao`

*[Modified in PQ]*

*Note*: The reveal is the proposer's VRF proof for the slot, and the secret it
reveals is mixed in. The proposer committed to its secrets when it registered
its VRF root, so it cannot grind the reveal and can only withhold its block, as
with BLS.

```python
def process_randao(state: BeaconState, body: BeaconBlockBody) -> None:
    epoch = get_current_epoch(state)
    # [Modified in PQ]
    assert is_valid_vrf_proof(
        state,
        get_beacon_proposer_index(state),
        state.slot,
        body.randao_reveal,
    )
    # [New in PQ]
    prev_randao = get_randao_mix(state, epoch)
    # [Modified in PQ]
    mix = sha256(prev_randao + body.randao_reveal[0] + DOMAIN_RANDAO)
    state.randao_mixes[epoch % EPOCHS_PER_HISTORICAL_VECTOR] = mix
```

#### Parent execution payload

##### Modified `apply_parent_execution_payload`

*[Modified in PQ]*

*Note*: This function queues the builder payment, processes the parent's
execution requests, updates payload availability, and updates the latest block
hash. It is called by `process_parent_execution_payload` during block processing
and by the validator during block production before computing withdrawals.

*Note*: PQ registration requests are no longer processed, even those of a full
parent from before the upgrade, so the XMSS public keys of validators from
before the upgrade are those registered in the state that the upgrade starts
from. They are still part of the payload's execution requests, whose root the
bid commits to.

```python
def apply_parent_execution_payload(
    state: BeaconState,
    requests: ExecutionRequests,
) -> None:
    parent_bid = state.latest_execution_payload_bid
    parent_slot = state.latest_block_header.slot
    parent_epoch = compute_epoch_at_slot(parent_slot)

    assert len(requests.withdrawals) <= MAX_WITHDRAWAL_REQUESTS_PER_PAYLOAD
    assert len(requests.consolidations) <= MAX_CONSOLIDATION_REQUESTS_PER_PAYLOAD
    assert len(requests.builder_deposits) <= MAX_BUILDER_DEPOSIT_REQUESTS_PER_PAYLOAD
    assert len(requests.builder_exits) <= MAX_BUILDER_EXIT_REQUESTS_PER_PAYLOAD
    assert (
        len(requests.validator_pq_registrations)
        <= MAX_VALIDATOR_PQ_REGISTRATION_REQUESTS_PER_PAYLOAD
    )
    assert (
        len(requests.builder_pq_registrations) <= MAX_BUILDER_PQ_REGISTRATION_REQUESTS_PER_PAYLOAD
    )
    # [New in PQ]
    assert len(requests.voluntary_exits) <= MAX_VOLUNTARY_EXIT_REQUESTS_PER_PAYLOAD
    # [New in PQ:EIP8205]
    assert (
        len(requests.validator_preregistrations)
        <= MAX_VALIDATOR_PREREGISTRATION_REQUESTS_PER_PAYLOAD
    )

    # Settle the builder payment before the requests so that a builder exit
    # request is rejected while the payment is pending
    if parent_epoch == get_current_epoch(state):
        payment_index = SLOTS_PER_EPOCH + parent_slot % SLOTS_PER_EPOCH
        settle_builder_payment(state, payment_index)
    elif parent_epoch == get_previous_epoch(state):
        payment_index = parent_slot % SLOTS_PER_EPOCH
        settle_builder_payment(state, payment_index)
    elif parent_bid.value > 0:
        # Parent is older than the previous epoch, its payment entry has been
        # evicted from builder_pending_payments. Append the withdrawal directly.
        state.builder_pending_withdrawals.append(
            BuilderPendingWithdrawal(
                fee_recipient=parent_bid.fee_recipient,
                amount=parent_bid.value,
                builder_index=parent_bid.builder_index,
            )
        )

    # Process execution requests from parent's payload. The execution
    # requests are processed at state.slot (child's slot), not the parent's slot.
    def for_ops(operations: Sequence[Any], fn: Callable[[BeaconState, Any], None]) -> None:
        for operation in operations:
            fn(state, operation)

    for_ops(requests.deposits, process_deposit_request)
    for_ops(requests.withdrawals, process_withdrawal_request)
    for_ops(requests.consolidations, process_consolidation_request)
    for_ops(requests.builder_deposits, process_builder_deposit_request)
    for_ops(requests.builder_exits, process_builder_exit_request)
    # [Modified in PQ]
    # Removed `process_validator_pq_registration_request`
    # [Modified in PQ]
    # Removed `process_builder_pq_registration_request`
    # [New in PQ:EIP8205]
    for_ops(requests.validator_preregistrations, process_validator_preregistration_request)
    # [New in PQ]
    for_ops(requests.voluntary_exits, process_voluntary_exit_request)

    # Update parent payload availability and latest block hash
    state.execution_payload_availability[parent_slot % SLOTS_PER_HISTORICAL_ROOT] = Boolean(True)
    state.latest_block_hash = parent_bid.block_hash
```

##### Modified `process_parent_execution_payload`

*[Modified in PQ]*

*Note*: The bid of a full parent from before the upgrade commits to the Heze
`ExecutionRequests` type, so the parent's execution requests are checked against
that type, and it cannot include voluntary exit or preregistration requests. The
upgrade assumes that `HEZE_FORK_EPOCH < PQ_FORK_EPOCH` and that the chain has a
block after the Heze upgrade, so the bid of a full parent is never a Gloas bid.
Otherwise a block after the upgrade can build on such a parent only as empty.

```python
def process_parent_execution_payload(state: BeaconState, block: BeaconBlock) -> None:
    bid = block.body.signed_execution_payload_bid.message
    parent_bid = state.latest_execution_payload_bid
    requests = block.body.parent_execution_requests

    if bid.parent_block_hash != parent_bid.block_hash:
        # Parent was EMPTY -- no execution requests expected
        assert requests == ExecutionRequests.empty()
        return

    # [Modified in PQ]
    if compute_epoch_at_slot(parent_bid.slot) < PQ_FORK_EPOCH:
        # Parent was FULL before the upgrade -- its bid commits to the Heze type
        assert len(requests.voluntary_exits) == 0
        # [New in PQ:EIP8205]
        assert len(requests.validator_preregistrations) == 0
        requests_root = hash_tree_root(
            heze.ExecutionRequests(
                deposits=requests.deposits,
                withdrawals=requests.withdrawals,
                consolidations=requests.consolidations,
                builder_deposits=requests.builder_deposits,
                builder_exits=requests.builder_exits,
                validator_pq_registrations=requests.validator_pq_registrations,
                builder_pq_registrations=requests.builder_pq_registrations,
            )
        )
    else:
        requests_root = hash_tree_root(requests)
    # Parent was FULL -- verify the bid commitment and apply the payload
    assert requests_root == parent_bid.execution_requests_root
    apply_parent_execution_payload(state, requests)
```

#### Execution payload

##### Modified `get_execution_requests_list`

*[Modified in PQ]*

*Note*: Encodes execution requests as defined by
[EIP-7685](https://eips.ethereum.org/EIPS/eip-7685).

```python
def get_execution_requests_list(execution_requests: ExecutionRequests) -> Sequence[bytes]:
    requests: Sequence[tuple[Bytes1, ProgressiveList]] = [
        (DEPOSIT_REQUEST_TYPE, execution_requests.deposits),
        (WITHDRAWAL_REQUEST_TYPE, execution_requests.withdrawals),
        (CONSOLIDATION_REQUEST_TYPE, execution_requests.consolidations),
        (BUILDER_DEPOSIT_REQUEST_TYPE, execution_requests.builder_deposits),
        (BUILDER_EXIT_REQUEST_TYPE, execution_requests.builder_exits),
        (VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE, execution_requests.validator_pq_registrations),
        (BUILDER_PQ_REGISTRATION_REQUEST_TYPE, execution_requests.builder_pq_registrations),
        # [New in PQ:EIP8205]
        (VALIDATOR_PREREGISTRATION_REQUEST_TYPE, execution_requests.validator_preregistrations),
        # [New in PQ]
        (VOLUNTARY_EXIT_REQUEST_TYPE, execution_requests.voluntary_exits),
    ]

    return [
        request_type + ssz_serialize(request_data)
        for request_type, request_data in requests
        if len(request_data) != 0
    ]
```

##### Modified `verify_execution_payload_envelope_signature`

*[Modified in PQ]*

```python
def verify_execution_payload_envelope_signature(
    state: BeaconState, signed_envelope: SignedExecutionPayloadEnvelope
) -> bool:
    builder_index = signed_envelope.message.builder_index
    # [Modified in PQ]
    if builder_index == BUILDER_INDEX_SELF_BUILD:
        validator_index = state.latest_block_header.proposer_index
        pubkey = get_validator_xmss_pubkey(state, validator_index)
    else:
        pubkey = get_builder_xmss_pubkey(state, builder_index)

    signing_root = compute_signing_root(
        signed_envelope.message, get_domain(state, DOMAIN_BEACON_BUILDER)
    )
    # [Modified in PQ]
    return xmss_verify(pubkey, signing_root, signed_envelope.signature)
```

#### Execution payload bid

##### Modified `verify_execution_payload_bid_signature`

*[Modified in PQ]*

```python
def verify_execution_payload_bid_signature(
    state: BeaconState, signed_bid: SignedExecutionPayloadBid
) -> bool:
    signing_root = compute_signing_root(
        signed_bid.message, get_domain(state, DOMAIN_BEACON_BUILDER)
    )
    # [Modified in PQ]
    pubkey = get_builder_xmss_pubkey(state, signed_bid.message.builder_index)
    return xmss_verify(pubkey, signing_root, signed_bid.signature)
```

##### Modified `process_execution_payload_bid`

*[Modified in PQ]*

```python
def process_execution_payload_bid(
    state: BeaconState, signed_bid: SignedExecutionPayloadBid
) -> None:
    bid = signed_bid.message
    builder_index = bid.builder_index
    amount = bid.value

    # For self-builds, amount must be zero regardless of withdrawal credential prefix
    if builder_index == BUILDER_INDEX_SELF_BUILD:
        assert amount == 0
        # [Modified in PQ]
        assert signed_bid.signature == XMSSSignature()
    else:
        # Verify that the builder is active
        assert is_active_builder(state, builder_index)
        # Verify that the builder is a payload builder
        assert state.builders[builder_index].version == PAYLOAD_BUILDER_VERSION
        # Verify that the builder has funds to cover the bid
        assert can_builder_cover_bid(state, builder_index, amount)
        # Verify that the bid signature is valid
        assert verify_execution_payload_bid_signature(state, signed_bid)

    # Verify commitments are under limit
    assert (
        len(bid.blob_kzg_commitments)
        <= get_blob_parameters(get_current_epoch(state)).max_blobs_per_block
    )

    # Verify that the bid is for the current slot
    assert bid.slot == state.slot
    assert state.slot > GENESIS_SLOT
    # Verify that the bid is for the right parent block
    assert bid.parent_block_hash == state.latest_block_hash
    # Verify that the bid's block hash differs from its parent block hash
    assert bid.block_hash != bid.parent_block_hash
    assert bid.parent_block_root == get_block_root_at_slot(state, state.slot - 1)
    assert bid.prev_randao == get_randao_mix(state, get_current_epoch(state))

    # Record the pending payment if there is some payment
    if amount > 0:
        pending_payment = BuilderPendingPayment(
            weight=Gwei(0),
            withdrawal=BuilderPendingWithdrawal(
                fee_recipient=bid.fee_recipient,
                amount=amount,
                builder_index=builder_index,
            ),
            proposer_index=get_beacon_proposer_index(state),
        )
        state.builder_pending_payments[SLOTS_PER_EPOCH + bid.slot % SLOTS_PER_EPOCH] = (
            pending_payment
        )

    # Cache the signed execution payload bid
    state.latest_execution_payload_bid = bid
```

#### Operations

##### Modified `process_operations`

*[Modified in PQ]*

```python
def process_operations(state: BeaconState, body: BeaconBlockBody, parent_slot: Slot) -> None:
    def for_ops(operations: Sequence[Any], fn: Callable[..., None], *args: Any) -> None:
        for operation in operations:
            fn(state, operation, *args)

    assert len(body.proposer_slashings) <= MAX_PROPOSER_SLASHINGS
    assert len(body.attester_slashings) <= MAX_ATTESTER_SLASHINGS_ELECTRA
    assert len(body.attestations) <= MAX_ATTESTATIONS_ELECTRA
    # [New in PQ]
    assert get_attestation_signature_count(body) <= MAX_ATTESTATION_SIGNATURES_PER_BLOCK
    # [Modified in PQ]
    # Removed the voluntary exit limit
    # [Modified in PQ]
    # Removed the BLS to execution change limit
    # [Modified in PQ]
    # Removed the payload attestation limit

    for_ops(body.proposer_slashings, process_proposer_slashing)
    for_ops(body.attester_slashings, process_attester_slashing)
    for_ops(body.attestations, process_attestation, parent_slot)
    # [Modified in PQ]
    # Removed `process_voluntary_exit`
    # [Modified in PQ]
    # Removed `process_bls_to_execution_change`
    # [Modified in PQ]
    # Removed `process_payload_attestation`
```

##### Modified `process_proposer_slashing`

*[Modified in PQ]*

```python
def process_proposer_slashing(state: BeaconState, proposer_slashing: ProposerSlashing) -> None:
    header_1 = proposer_slashing.signed_header_1.message
    header_2 = proposer_slashing.signed_header_2.message

    # Verify header slots match
    assert header_1.slot == header_2.slot
    # Verify header proposer indices match
    assert header_1.proposer_index == header_2.proposer_index
    # Verify the headers are different
    assert header_1 != header_2
    # Verify the proposer is slashable
    proposer = state.validators[header_1.proposer_index]
    assert is_slashable_validator(proposer, get_current_epoch(state))
    # Verify signatures
    for signed_header in (proposer_slashing.signed_header_1, proposer_slashing.signed_header_2):
        domain = get_domain(
            state, DOMAIN_BEACON_PROPOSER, compute_epoch_at_slot(signed_header.message.slot)
        )
        signing_root = compute_signing_root(signed_header.message, domain)
        # [Modified in PQ]
        pubkey = get_validator_xmss_pubkey(state, header_1.proposer_index)
        assert xmss_verify(pubkey, signing_root, signed_header.signature)

    slash_validator(state, header_1.proposer_index)
```

##### Deposit requests

###### Modified `process_deposit_request`

*[Modified in PQ:EIP8205]*

```python
def process_deposit_request(state: BeaconState, deposit_request: DepositRequest) -> None:
    # [New in PQ:EIP8205]
    if deposit_request.pubkey[:16] == XMSS_DEPOSIT_PREFIX:
        pubkey = XMSSPubkey(deposit_request.pubkey[16:])
        preregistration = get_validator_preregistration(state, pubkey)
        if preregistration is not None:
            if deposit_request.withdrawal_credentials != preregistration.withdrawal_credentials:
                return
            if Root(deposit_request.signature[:32]) != preregistration.vrf_root:
                return
            remove_validator_preregistration(state, pubkey)

    state.pending_deposits.append(
        PendingDeposit(
            pubkey=deposit_request.pubkey,
            withdrawal_credentials=deposit_request.withdrawal_credentials,
            amount=deposit_request.amount,
            signature=deposit_request.signature,
            slot=state.slot,
        )
    )
```

##### Modified `process_attestation`

*[Modified in PQ]*

*Note*: Only the first committee of each slot votes, so an attestation for any
other committee is invalid.

```python
def process_attestation(
    state: BeaconState,
    attestation: Attestation,
    # [New in Gloas:EIP7732]
    parent_slot: Slot,
) -> None:
    data = attestation.data
    assert data.target.epoch in (get_previous_epoch(state), get_current_epoch(state))
    assert data.target.epoch == compute_epoch_at_slot(data.slot)
    assert data.slot + MIN_ATTESTATION_INCLUSION_DELAY <= state.slot

    # [Modified in Gloas:EIP7732]
    assert data.index < 2
    committee_indices = get_committee_indices(attestation.committee_bits)
    committee_offset = 0
    for committee_index in committee_indices:
        # [Modified in PQ]
        assert committee_index == 0
        committee = get_beacon_committee(state, data.slot, committee_index)
        committee_attesters = {
            attester_index
            for index, attester_index in enumerate(committee)
            if attestation.aggregation_bits[committee_offset + index]
        }
        assert len(committee_attesters) > 0
        committee_offset += len(committee)

    # Bitfield length matches total number of participants
    assert len(attestation.aggregation_bits) == committee_offset

    # Participation flag indices
    # [Modified in Gloas:EIP7732]
    participation_flag_indices = get_attestation_participation_flag_indices(
        state, data, state.slot - data.slot, parent_slot
    )

    # Verify signature
    assert is_valid_indexed_attestation(state, get_indexed_attestation(state, attestation))

    # [Modified in Gloas:EIP7732]
    if data.target.epoch == get_current_epoch(state):
        current_epoch_target = True
        epoch_participation = state.current_epoch_participation
        payment = state.builder_pending_payments[SLOTS_PER_EPOCH + data.slot % SLOTS_PER_EPOCH]
    else:
        current_epoch_target = False
        epoch_participation = state.previous_epoch_participation
        payment = state.builder_pending_payments[data.slot % SLOTS_PER_EPOCH]

    proposer_reward_numerator = 0
    for index in get_attesting_indices(state, attestation):
        # [New in Gloas:EIP7732]
        had_no_participation = epoch_participation[index] == 0b0000_0000
        will_set_new_flag = False

        for flag_index, weight in enumerate(PARTICIPATION_FLAG_WEIGHTS):
            if flag_index in participation_flag_indices and not has_flag(
                epoch_participation[index], flag_index
            ):
                epoch_participation[index] = add_flag(epoch_participation[index], flag_index)
                proposer_reward_numerator += get_base_reward(state, index) * weight
                # [New in Gloas:EIP7732]
                will_set_new_flag = True

        # [New in Gloas:EIP7732]
        if (
            will_set_new_flag
            and had_no_participation
            and is_attestation_same_slot(state, data)
            and payment.withdrawal.amount > 0
        ):
            payment.weight += state.validators[index].effective_balance

    # Reward proposer
    proposer_reward_denominator = (
        (WEIGHT_DENOMINATOR - PROPOSER_WEIGHT) * WEIGHT_DENOMINATOR // PROPOSER_WEIGHT
    )
    proposer_reward = Gwei(proposer_reward_numerator // proposer_reward_denominator)
    increase_balance(state, get_beacon_proposer_index(state), proposer_reward)

    # [New in Gloas:EIP7732]
    # Update builder payment weight
    if current_epoch_target:
        state.builder_pending_payments[SLOTS_PER_EPOCH + data.slot % SLOTS_PER_EPOCH] = payment
    else:
        state.builder_pending_payments[data.slot % SLOTS_PER_EPOCH] = payment
```

##### Validator preregistration requests

###### New `process_validator_preregistration_request`

*[New in PQ:EIP8205]*

```python
def process_validator_preregistration_request(
    state: BeaconState, request: ValidatorPreregistrationRequest
) -> None:
    """
    Preregister ``request.pubkey`` with its withdrawal credentials and VRF
    root, unless the preregistrations are full or the key is already
    preregistered, registered, the name of a validator, or in a pending deposit.
    """
    if len(state.validator_preregistrations) >= VALIDATOR_PREREGISTRATIONS_LIMIT:
        return
    if get_validator_preregistration(state, request.pubkey) is not None:
        return
    registered_pubkeys = [
        registration.pq_data[:32] for registration in state.validator_pq_registrations
    ]
    if request.pubkey in registered_pubkeys:
        return
    deposit_pubkey = BLSPubkey(XMSS_DEPOSIT_PREFIX + request.pubkey)
    if deposit_pubkey in [validator.pubkey for validator in state.validators]:
        return
    if deposit_pubkey in [deposit.pubkey for deposit in state.pending_deposits]:
        return

    state.validator_preregistrations.append(
        ValidatorPreregistration(
            pubkey=request.pubkey,
            withdrawal_credentials=request.withdrawal_credentials,
            vrf_root=request.vrf_root,
            expiry_epoch=get_current_epoch(state) + PREREGISTRATION_EXPIRY_EPOCHS,
        )
    )
```

##### Voluntary exit requests

###### New `process_voluntary_exit_request`

*[New in PQ]*

```python
def process_voluntary_exit_request(state: BeaconState, request: VoluntaryExitRequest) -> None:
    """
    Initiate the exit of the validator that registered ``request.pubkey`` if
    it can exit.
    """
    validator_indices = [
        registration.validator_index
        for registration in state.validator_pq_registrations
        if XMSSPubkey(registration.pq_data[:32]) == request.pubkey
    ]
    if len(validator_indices) == 0:
        return
    index = validator_indices[0]
    validator = state.validators[index]

    if not is_active_validator(validator, get_current_epoch(state)):
        return
    if validator.exit_epoch != FAR_FUTURE_EPOCH:
        return
    if get_current_epoch(state) < validator.activation_epoch + SHARD_COMMITTEE_PERIOD:
        return
    if get_pending_balance_to_withdraw(state, index) != 0:
        return

    initiate_validator_exit(state, index)
```
