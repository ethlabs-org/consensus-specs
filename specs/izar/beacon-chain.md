# Izar -- The Beacon Chain

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Types](#types)
  - [Modified `PayloadTimelinessCommittee`](#modified-payloadtimelinesscommittee)
  - [New `VRFRoot`](#new-vrfroot)
  - [New `VRFProof`](#new-vrfproof)
  - [New `XMSSPubkey`](#new-xmsspubkey)
  - [New `XMSSSignature`](#new-xmsssignature)
  - [New `XMSSSignatures`](#new-xmsssignatures)
  - [New `ValidatorPreregistrationRequests`](#new-validatorpreregistrationrequests)
  - [New `BuilderPreregistrationRequests`](#new-builderpreregistrationrequests)
  - [New `ValidatorPreregistrations`](#new-validatorpreregistrations)
  - [New `BuilderPreregistrations`](#new-builderpreregistrations)
  - [New `LegacyWithdrawalCredentials`](#new-legacywithdrawalcredentials)
  - [New `VoluntaryExitRequests`](#new-voluntaryexitrequests)
  - [New `SweepThresholdRequests`](#new-sweepthresholdrequests)
- [Constants](#constants)
  - [XMSS](#xmss)
  - [VRF](#vrf)
  - [Deposits](#deposits)
  - [Legacy domains](#legacy-domains)
  - [Execution-layer triggered requests](#execution-layer-triggered-requests)
- [Presets](#presets)
  - [Misc](#misc)
  - [Gwei values](#gwei-values)
  - [Execution](#execution)
  - [Max operations per block](#max-operations-per-block)
- [Configs](#configs)
  - [Time parameters](#time-parameters)
  - [Live validators](#live-validators)
- [Containers](#containers)
  - [Modified containers](#modified-containers)
    - [`Attestation`](#attestation)
    - [`BeaconBlockBody`](#beaconblockbody)
    - [`BeaconState`](#beaconstate)
    - [`Builder`](#builder)
    - [`BuilderDepositRequest`](#builderdepositrequest)
    - [`BuilderExitRequest`](#builderexitrequest)
    - [`ConsolidationRequest`](#consolidationrequest)
    - [`DepositRequest`](#depositrequest)
    - [`ExecutionRequests`](#executionrequests)
    - [`IndexedAttestation`](#indexedattestation)
    - [`PayloadAttestationMessage`](#payloadattestationmessage)
    - [`PendingDeposit`](#pendingdeposit)
    - [`SignedBeaconBlock`](#signedbeaconblock)
    - [`SignedBeaconBlockHeader`](#signedbeaconblockheader)
    - [`SignedExecutionPayloadBid`](#signedexecutionpayloadbid)
    - [`SignedExecutionPayloadEnvelope`](#signedexecutionpayloadenvelope)
    - [`SingleAttestation`](#singleattestation)
    - [`Validator`](#validator)
    - [`WithdrawalRequest`](#withdrawalrequest)
  - [New containers](#new-containers)
    - [`ValidatorPreregistrationRequest`](#validatorpreregistrationrequest)
    - [`ValidatorPreregistration`](#validatorpreregistration)
    - [`BuilderPreregistrationRequest`](#builderpreregistrationrequest)
    - [`BuilderPreregistration`](#builderpreregistration)
    - [`LegacyWithdrawalCredential`](#legacywithdrawalcredential)
    - [`VoluntaryExitRequest`](#voluntaryexitrequest)
    - [`SetSweepThresholdRequest`](#setsweepthresholdrequest)
- [Helpers](#helpers)
  - [Math](#math)
    - [New `bytes_to_uint16`](#new-bytes_to_uint16)
  - [Crypto](#crypto)
    - [New `shake256`](#new-shake256)
    - [New `xmss_sign`](#new-xmss_sign)
    - [New `xmss_verify`](#new-xmss_verify)
  - [Misc](#misc-1)
    - [Modified `compute_signing_root`](#modified-compute_signing_root)
    - [Modified `compute_balance_weighted_selection`](#modified-compute_balance_weighted_selection)
    - [Modified `compute_ptc`](#modified-compute_ptc)
    - [New `compute_legacy_xmss_pubkey`](#new-compute_legacy_xmss_pubkey)
    - [New `compute_legacy_vrf_root`](#new-compute_legacy_vrf_root)
    - [New `compute_deposit_pubkey`](#new-compute_deposit_pubkey)
    - [New `compute_vrf_leaf`](#new-compute_vrf_leaf)
    - [New `compute_deposit_vrf_root`](#new-compute_deposit_vrf_root)
    - [New `compute_pre_fork_execution_requests_root`](#new-compute_pre_fork_execution_requests_root)
  - [Predicates](#predicates)
    - [New `is_legacy_pubkey`](#new-is_legacy_pubkey)
    - [New `is_valid_vrf_proof`](#new-is_valid_vrf_proof)
    - [Modified `is_pending_validator`](#modified-is_pending_validator)
    - [Modified `is_valid_indexed_attestation`](#modified-is_valid_indexed_attestation)
    - [New `is_frozen_validator`](#new-is_frozen_validator)
    - [Modified `is_slashable_validator`](#modified-is_slashable_validator)
    - [Modified `is_fully_withdrawable_validator`](#modified-is_fully_withdrawable_validator)
    - [Modified `is_partially_withdrawable_validator`](#modified-is_partially_withdrawable_validator)
  - [Beacon state accessors](#beacon-state-accessors)
    - [Modified `get_indexed_attestation`](#modified-get_indexed_attestation)
    - [New `get_attestation_signature_count`](#new-get_attestation_signature_count)
    - [New `get_attester_slashing_signature_count`](#new-get_attester_slashing_signature_count)
    - [New `has_valid_signature_counts`](#new-has_valid_signature_counts)
    - [New `get_validator_preregistration`](#new-get_validator_preregistration)
    - [New `get_builder_preregistration`](#new-get_builder_preregistration)
  - [Beacon state mutators](#beacon-state-mutators)
    - [Modified `initiate_validator_exit`](#modified-initiate_validator_exit)
    - [Modified `initiate_validator_consolidation`](#modified-initiate_validator_consolidation)
    - [Modified `initiate_builder_exit`](#modified-initiate_builder_exit)
    - [New `remove_validator_preregistration`](#new-remove_validator_preregistration)
    - [New `remove_builder_preregistration`](#new-remove_builder_preregistration)
- [Beacon chain state transition function](#beacon-chain-state-transition-function)
  - [Modified `verify_block_signature`](#modified-verify_block_signature)
  - [Epoch processing](#epoch-processing)
    - [Modified `process_epoch`](#modified-process_epoch)
    - [Pending deposits](#pending-deposits)
    - [Modified `process_inactivity_updates`](#modified-process_inactivity_updates)
    - [Modified `process_rewards_and_penalties`](#modified-process_rewards_and_penalties)
    - [Modified `process_slashings`](#modified-process_slashings)
    - [New `process_preregistration_expiry`](#new-process_preregistration_expiry)
    - [Modified `apply_pending_deposit`](#modified-apply_pending_deposit)
    - [Modified `process_pending_deposits`](#modified-process_pending_deposits)
    - [Modified `process_effective_balance_updates`](#modified-process_effective_balance_updates)
  - [Block processing](#block-processing)
    - [Modified `process_block`](#modified-process_block)
    - [Modified `process_randao`](#modified-process_randao)
    - [Withdrawals](#withdrawals)
      - [Modified `get_pending_partial_withdrawals`](#modified-get_pending_partial_withdrawals)
      - [Modified `get_validators_sweep_withdrawals`](#modified-get_validators_sweep_withdrawals)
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
        - [Modified `get_validator_from_deposit`](#modified-get_validator_from_deposit)
        - [Modified `add_validator_to_registry`](#modified-add_validator_to_registry)
      - [Builder deposit requests](#builder-deposit-requests)
        - [Modified `add_builder_to_registry`](#modified-add_builder_to_registry)
        - [Modified `process_builder_deposit_request`](#modified-process_builder_deposit_request)
      - [Builder exit requests](#builder-exit-requests)
        - [Modified `process_builder_exit_request`](#modified-process_builder_exit_request)
      - [Execution-layer withdrawal requests](#execution-layer-withdrawal-requests)
        - [Modified `process_withdrawal_request`](#modified-process_withdrawal_request)
      - [Execution-layer consolidation requests](#execution-layer-consolidation-requests)
        - [Modified `process_consolidation_request`](#modified-process_consolidation_request)
      - [Validator preregistration requests](#validator-preregistration-requests)
        - [New `process_validator_preregistration_request`](#new-process_validator_preregistration_request)
      - [Builder preregistration requests](#builder-preregistration-requests)
        - [New `process_builder_preregistration_request`](#new-process_builder_preregistration_request)
      - [Voluntary exit requests](#voluntary-exit-requests)
        - [New `process_voluntary_exit_request`](#new-process_voluntary_exit_request)
      - [Set sweep threshold requests](#set-sweep-threshold-requests)
        - [New `process_set_sweep_threshold_request`](#new-process_set_sweep_threshold_request)
      - [Deferred PQ registration requests](#deferred-pq-registration-requests)
        - [Modified `process_validator_pq_registration_request`](#modified-process_validator_pq_registration_request)
    - [Parent execution payload](#parent-execution-payload)
      - [Modified `apply_parent_execution_payload`](#modified-apply_parent_execution_payload)
      - [Modified `process_parent_execution_payload`](#modified-process_parent_execution_payload)

<!-- mdformat-toc end -->

## Introduction

Izar is a consensus-layer upgrade containing a number of features. Including:

- [EIP-8148](https://github.com/ethereum/EIPs/blob/fdb2d92d73d8118920889f6d0afa47169879a06f/EIPS/eip-8148.md):
  Custom sweep threshold for validators
- [EIP-8205](https://github.com/ethereum/EIPs/blob/26eb9245919439fad389fc6802a34f9589aa1929/EIPS/eip-8205.md):
  Withdrawal credentials preregistration
- [EIP-8390](https://github.com/ethereum/EIPs/blob/432053151fc6498519e0f118b38bac4f07b6b5ae/EIPS/eip-8390.md):
  Remove the Sync Committee
- [EIP-8530](https://github.com/ethereum/EIPs/blob/94433ac718cc93de3a0cc1ce674c019ccd4d1d5f/EIPS/eip-8530.md):
  Post-Quantum Consensus Signatures
- [EIP-8531](https://github.com/frisitano/EIPs/blob/caebdb20acad081f068a882f6b834838aa5fe421/EIPS/eip-8531.md):
  EL-Triggered Validator Voluntary Exits
- [EIP-8561](https://github.com/ethereum/EIPs/blob/7dcb5d6f9035d9b0316f1c62680096a52b712fac/EIPS/eip-8561.md):
  Raise Maximum Effective Balance to 8192 ETH

*Note*: These EIPs are in draft and may change or be removed. Each link above
points to the specific version targeted by this specification, which may differ
from the latest published version of the EIPs.

## Types

### Modified `PayloadTimelinessCommittee`

*[Modified in Izar]*

```python
class PayloadTimelinessCommittee(Vector[ValidatorIndex]):
    """
    The payload timeliness committee of a slot.
    """

    # [Modified in Izar]
    LENGTH = PTC_SIZE_IZAR
```

### New `VRFRoot`

*[New in Izar:EIP8530]*

```python
class VRFRoot(Bytes40):
    """
    The root of a validator's VRF tree.
    """
```

### New `VRFProof`

*[New in Izar:EIP8530]*

```python
class VRFProof(Vector[Bytes40]):
    """
    A secret committed to by a leaf of the tree under a validator's VRF root,
    followed by the leaf's Merkle branch.
    """

    LENGTH = VRF_TREE_DEPTH + 1
```

### New `XMSSPubkey`

*[New in Izar:EIP8530]*

```python
class XMSSPubkey(Bytes40):
    """
    A leanXMSS public key, the Merkle root followed by the public parameter.
    """
```

### New `XMSSSignature`

*[New in Izar:EIP8530]*

```python
class XMSSSignature(ByteVector):
    """
    A leanXMSS signature: the leaf index, the randomizer, the chain values, then
    the authentication path.
    """

    LENGTH = XMSS_SIGNATURE_SIZE
```

### New `XMSSSignatures`

*[New in Izar:EIP8558]*

```python
class XMSSSignatures(ProgressiveList[XMSSSignature]):
    """
    The XMSS signatures of the participants of an attestation.
    """

    LIMIT = MAX_VALIDATORS_PER_COMMITTEE * MAX_COMMITTEES_PER_SLOT
```

### New `ValidatorPreregistrationRequests`

*[New in Izar:EIP8205]*

```python
class ValidatorPreregistrationRequests(ProgressiveList[ValidatorPreregistrationRequest]):
    """
    The validator preregistration requests pertaining to a single execution
    payload.
    """

    LIMIT = MAX_VALIDATOR_PREREGISTRATION_REQUESTS_PER_PAYLOAD
```

### New `BuilderPreregistrationRequests`

*[New in Izar:EIP8205]*

```python
class BuilderPreregistrationRequests(ProgressiveList[BuilderPreregistrationRequest]):
    """
    The builder preregistration requests pertaining to a single execution
    payload.
    """

    LIMIT = MAX_BUILDER_PREREGISTRATION_REQUESTS_PER_PAYLOAD
```

### New `ValidatorPreregistrations`

*[New in Izar:EIP8205]*

```python
class ValidatorPreregistrations(ProgressiveList[ValidatorPreregistration]):
    """
    The validator preregistrations stored in the beacon state.
    """

    LIMIT = None
```

### New `BuilderPreregistrations`

*[New in Izar:EIP8205]*

```python
class BuilderPreregistrations(ProgressiveList[BuilderPreregistration]):
    """
    The builder preregistrations stored in the beacon state.
    """

    LIMIT = None
```

### New `LegacyWithdrawalCredentials`

*[New in Izar:V-early]*

```python
class LegacyWithdrawalCredentials(ProgressiveList[LegacyWithdrawalCredential]):
    """
    The BLS withdrawal credentials of validators, kept from the upgrade.
    """

    LIMIT = None
```

### New `VoluntaryExitRequests`

*[New in Izar:EIP8531]*

```python
class VoluntaryExitRequests(ProgressiveList[VoluntaryExitRequest]):
    """
    The voluntary exit requests pertaining to a single execution payload.
    """

    LIMIT = MAX_VOLUNTARY_EXIT_REQUESTS_PER_PAYLOAD
```

### New `SweepThresholdRequests`

*[New in Izar:EIP8148]*

```python
class SweepThresholdRequests(ProgressiveList[SetSweepThresholdRequest]):
    """
    The set-sweep-threshold requests pertaining to a single execution
    payload.
    """

    LIMIT = MAX_SET_SWEEP_THRESHOLD_REQUESTS_PER_PAYLOAD
```

## Constants

### XMSS

*[New in Izar:EIP8530]*

| Name                  | Value          |
| --------------------- | -------------- |
| `XMSS_SIGNATURE_SIZE` | `Uint64(2264)` |

### VRF

*[New in Izar:EIP8530]*

| Name              | Value         |
| ----------------- | ------------- |
| `VRF_TREE_DEPTH`  | `Uint64(32)`  |
| `VRF_LEAF_DOMAIN` | `b"VRF_LEAF"` |

### Deposits

*[New in Izar:EIP8530]*

| Name                  | Value      |
| --------------------- | ---------- |
| `XMSS_DEPOSIT_PREFIX` | `Bytes8()` |

### Legacy domains

*[New in Izar:EIP8530]*

| Name                           | Value            |
| ------------------------------ | ---------------- |
| `LEGACY_XMSS_PUBKEY_DOMAIN`    | `Bytes1("0x00")` |
| `LEGACY_VRF_ROOT_DOMAIN`       | `Bytes1("0x01")` |
| `LEGACY_DEPOSIT_PUBKEY_DOMAIN` | `Bytes1("0x02")` |

### Execution-layer triggered requests

*[New in Izar:EIP8205]*

| Name                                     | Value            |
| ---------------------------------------- | ---------------- |
| `VALIDATOR_PREREGISTRATION_REQUEST_TYPE` | `Bytes1("0x07")` |
| `BUILDER_PREREGISTRATION_REQUEST_TYPE`   | `Bytes1("0x08")` |

*[New in Izar:EIP8531]*

| Name                          | Value            |
| ----------------------------- | ---------------- |
| `VOLUNTARY_EXIT_REQUEST_TYPE` | `Bytes1("0x09")` |

*[New in Izar:EIP8148]*

| Name                           | Value            |
| ------------------------------ | ---------------- |
| `SWEEP_THRESHOLD_REQUEST_TYPE` | `Bytes1("0x0a")` |

## Presets

### Misc

*[New in Izar]*

| Name            | Value                 |
| --------------- | --------------------- |
| `PTC_SIZE_IZAR` | `Uint64(2**5)` (= 32) |

### Gwei values

*[New in Izar:EIP8561]*

| Name                         | Value                                       |
| ---------------------------- | ------------------------------------------- |
| `MAX_EFFECTIVE_BALANCE_IZAR` | `Gwei(2**13 * 10**9)` (= 8,192,000,000,000) |

### Execution

*[New in Izar:EIP8205]*

| Name                                                 | Value                       |
| ---------------------------------------------------- | --------------------------- |
| `MAX_VALIDATOR_PREREGISTRATION_REQUESTS_PER_PAYLOAD` | `Uint64(2**6)` (= 64)       |
| `MAX_BUILDER_PREREGISTRATION_REQUESTS_PER_PAYLOAD`   | `Uint64(2**2)` (= 4)        |
| `PREREGISTRATIONS_LIMIT`                             | `Uint64(2**19)` (= 524,288) |
| `PREREGISTRATION_EXPIRY_EPOCHS`                      | `Epoch(2**13)` (= 8,192)    |

*[New in Izar:EIP8531]*

| Name                                      | Value                 |
| ----------------------------------------- | --------------------- |
| `MAX_VOLUNTARY_EXIT_REQUESTS_PER_PAYLOAD` | `Uint64(2**4)` (= 16) |

*[New in Izar:EIP8148]*

| Name                                           | Value                 |
| ---------------------------------------------- | --------------------- |
| `MAX_SET_SWEEP_THRESHOLD_REQUESTS_PER_PAYLOAD` | `Uint64(2**4)` (= 16) |

### Max operations per block

*[New in Izar:EIP8558]*

| Name                                         | Value                     |
| -------------------------------------------- | ------------------------- |
| `MAX_ATTESTATION_SIGNATURES_PER_BLOCK`       | `Uint64(2**10)` (= 1,024) |
| `MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK` | `Uint64(2**7)` (= 128)    |

*Note*: `MAX_ATTESTATION_SIGNATURES_PER_BLOCK` counts the signatures of
attestations and attester slashings, and attester slashings take at most
`MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK` of them. With every live validator
voting once per epoch, a block fits two slots of votes beside its attester
slashings while `2 * LIVE_VALIDATOR_LIMIT // SLOTS_PER_EPOCH` is at most
`MAX_ATTESTATION_SIGNATURES_PER_BLOCK - MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK`.

## Configs

### Time parameters

*[New in Izar:EIP8530]*

| Name                                           | Value                     |
| ---------------------------------------------- | ------------------------- |
| `UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY` | `Epoch(2**14)` (= 16,384) |

### Live validators

*[New in Izar:V-early]*

| Name                    | Value                                 |
| ----------------------- | ------------------------------------- |
| `LIVE_VALIDATOR_LIMIT`  | `Uint64(14 * 2**10)` (= 14,336)       |
| `LIVE_SET_CUTOFF_EPOCH` | `Epoch(18446744073709551615)` **TBD** |

*Note*: The upgrade keeps at most `LIVE_VALIDATOR_LIMIT` registered validators
live and freezes every other validator. A frozen validator keeps its balance and
has no duties until a later fork lets it re-enter or exit.

*Note*: `LIVE_VALIDATOR_LIMIT` is a choice, not a protocol bound. It is
EIP-8558's margin: with every live validator voting once per epoch, a block can
carry two slots of votes beside a full load of attester slashings,
`(MAX_ATTESTATION_SIGNATURES_PER_BLOCK - MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK) * SLOTS_PER_EPOCH // 2`,
so head and source votes are not lost after a missed slot. The enforced rule is
`has_valid_signature_counts`. One slot of votes per block would allow 28,672
live validators, at the cost of block size, gossip and verification time.

*Note*: `LIVE_SET_CUTOFF_EPOCH` seals the registrations that can make a
validator live, before the upgrade epoch is announced.

## Containers

### Modified containers

#### `Attestation`

*[Modified in Izar:EIP8530:EIP8558]*

*Note*: XMSS signatures cannot be aggregated like BLS signatures, so `signature`
holds one XMSS signature for each attester, in the order of their validator
indices.

```python
class Attestation(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=4)

    aggregation_bits: AggregationBits
    data: AttestationData
    # [Modified in Izar:EIP8558]
    signature: XMSSSignatures
    committee_bits: CommitteeBits
```

#### `BeaconBlockBody`

*[Modified in Izar:EIP8390:EIP8530:EIP8531]*

```python
class BeaconBlockBody(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=13, gaps=(1, 6, 7, 8, 9, 11))

    # [Modified in Izar:EIP8530]
    randao_reveal: VRFProof
    graffiti: Bytes32
    proposer_slashings: ProposerSlashings
    attester_slashings: AttesterSlashings
    attestations: Attestations
    # [Modified in Izar:EIP8531]
    # Removed `voluntary_exits`
    # [Modified in Izar:EIP8390]
    # Removed `sync_aggregate`
    # [Modified in Izar:EIP8530]
    # Removed `bls_to_execution_changes`
    signed_execution_payload_bid: SignedExecutionPayloadBid
    # [Modified in Izar:EIP8530]
    # Removed `payload_attestations`
    parent_execution_requests: ExecutionRequests
```

#### `BeaconState`

*[Modified in Izar:EIP8205:EIP8390:EIP8530]*

```python
class BeaconState(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=52, gaps=(8, 9, 10, 22, 23, 28, 47))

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
    # [Modified in Izar:EIP8390]
    # Removed `current_sync_committee`
    # [Modified in Izar:EIP8390]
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
    # [Modified in Izar:V-early]
    # Kept, as the deferred registrations of frozen validators
    validator_pq_registrations: ValidatorPQRegistrations
    # [Modified in Izar:EIP8530]
    # Removed `builder_pq_registrations`
    # [New in Izar:EIP8205]
    validator_preregistrations: ValidatorPreregistrations
    # [New in Izar:EIP8205]
    builder_preregistrations: BuilderPreregistrations
    # [New in Izar:V-early]
    legacy_withdrawal_credentials: LegacyWithdrawalCredentials
    # [New in Izar:V-early]
    upgrade_total_active_balance: Gwei
```

*Note*: `upgrade_total_active_balance` is the Heze total active balance at the
upgrade, against which validators slashed before the upgrade are charged.

*Note*: `Validator` has no withdrawal credentials, so the upgrade keeps the
`0x00` withdrawal credentials of validators in `legacy_withdrawal_credentials`.
They commit to the BLS withdrawal key through which a later fork can let the
owner of such a validator name an execution address.

#### `Builder`

*[Modified in Izar:EIP8530]*

```python
class Builder(Container):
    # [Modified in Izar:EIP8530]
    pubkey: XMSSPubkey
    version: Uint8
    execution_address: ExecutionAddress
    balance: Gwei
    deposit_epoch: Epoch
    withdrawable_epoch: Epoch
```

#### `BuilderDepositRequest`

*[Modified in Izar:EIP8530]*

```python
class BuilderDepositRequest(Container):
    # [Modified in Izar:EIP8530]
    pubkey: Bytes48
    withdrawal_credentials: Bytes32
    amount: Gwei
    # [Modified in Izar:EIP8530]
    signature: Bytes96
```

#### `BuilderExitRequest`

*[Modified in Izar:EIP8530]*

```python
class BuilderExitRequest(Container):
    source_address: ExecutionAddress
    # [Modified in Izar:EIP8530]
    pubkey: Bytes48
```

#### `ConsolidationRequest`

*[Modified in Izar:EIP8530]*

```python
class ConsolidationRequest(Container):
    source_address: ExecutionAddress
    # [Modified in Izar:EIP8530]
    source_pubkey: Bytes48
    # [Modified in Izar:EIP8530]
    target_pubkey: Bytes48
```

#### `DepositRequest`

*[Modified in Izar:EIP8530]*

```python
class DepositRequest(Container):
    # [Modified in Izar:EIP8530]
    pubkey: Bytes48
    withdrawal_credentials: Bytes32
    amount: Gwei
    # [Modified in Izar:EIP8530]
    signature: Bytes96
    index: Uint64
```

#### `ExecutionRequests`

*[Modified in Izar:EIP8148:EIP8205:EIP8531]*

*Note*: The PQ registration request lists are kept but no longer processed. They
let the first block after the upgrade carry the requests of a full parent from
before it, and are empty for every later parent, since the execution layer no
longer produces them.

```python
class ExecutionRequests(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=11)

    deposits: DepositRequests
    withdrawals: WithdrawalRequests
    consolidations: ConsolidationRequests
    builder_deposits: BuilderDepositRequests
    builder_exits: BuilderExitRequests
    validator_pq_registrations: ValidatorPQRegistrationRequests
    builder_pq_registrations: BuilderPQRegistrationRequests
    # [New in Izar:EIP8205]
    validator_preregistrations: ValidatorPreregistrationRequests
    # [New in Izar:EIP8205]
    builder_preregistrations: BuilderPreregistrationRequests
    # [New in Izar:EIP8531]
    voluntary_exits: VoluntaryExitRequests
    # [New in Izar:EIP8148]
    sweep_thresholds: SweepThresholdRequests
```

#### `IndexedAttestation`

*[Modified in Izar:EIP8530]*

```python
class IndexedAttestation(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=3)

    attesting_indices: AttestingIndices
    data: AttestationData
    # [Modified in Izar:EIP8558]
    signature: XMSSSignatures
```

#### `PayloadAttestationMessage`

*[Modified in Izar:EIP8530]*

```python
class PayloadAttestationMessage(Container):
    validator_index: ValidatorIndex
    data: PayloadAttestationData
    # [Modified in Izar:EIP8530]
    signature: XMSSSignature
```

#### `PendingDeposit`

*[Modified in Izar:EIP8530]*

```python
class PendingDeposit(Container):
    # [Modified in Izar:EIP8530]
    pubkey: Bytes48
    withdrawal_credentials: Bytes32
    amount: Gwei
    # [Modified in Izar:EIP8530]
    signature: Bytes96
    slot: Slot
```

#### `SignedBeaconBlock`

*[Modified in Izar:EIP8530]*

```python
class SignedBeaconBlock(Container):
    message: BeaconBlock
    # [Modified in Izar:EIP8530]
    signature: XMSSSignature
```

#### `SignedBeaconBlockHeader`

*[Modified in Izar:EIP8530]*

```python
class SignedBeaconBlockHeader(Container):
    message: BeaconBlockHeader
    # [Modified in Izar:EIP8530]
    signature: XMSSSignature
```

#### `SignedExecutionPayloadBid`

*[Modified in Izar:EIP8530]*

```python
class SignedExecutionPayloadBid(Container):
    message: ExecutionPayloadBid
    # [Modified in Izar:EIP8530]
    signature: XMSSSignature
```

#### `SignedExecutionPayloadEnvelope`

*[Modified in Izar:EIP8530]*

```python
class SignedExecutionPayloadEnvelope(Container):
    message: ExecutionPayloadEnvelope
    # [Modified in Izar:EIP8530]
    signature: XMSSSignature
```

#### `SingleAttestation`

*[Modified in Izar:EIP8530]*

```python
class SingleAttestation(Container):
    committee_index: CommitteeIndex
    attester_index: ValidatorIndex
    data: AttestationData
    # [Modified in Izar:EIP8530]
    signature: XMSSSignature
```

#### `Validator`

*[Modified in Izar:EIP8148:EIP8530]*

```python
# [Modified in Izar]
class Validator(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=11)

    # [New in Izar]
    version: Uint8
    # [Modified in Izar:EIP8530]
    pubkey: XMSSPubkey
    # [New in Izar:EIP8530]
    vrf_root: VRFRoot
    # [New in Izar]
    execution_address: ExecutionAddress
    # [New in Izar:EIP8148]
    sweep_threshold: Gwei
    # [Modified in Izar]
    # Removed `withdrawal_credentials`
    effective_balance: Gwei
    slashed: Boolean
    activation_eligibility_epoch: Epoch
    activation_epoch: Epoch
    exit_epoch: Epoch
    withdrawable_epoch: Epoch
```

#### `WithdrawalRequest`

*[Modified in Izar:EIP8530]*

```python
class WithdrawalRequest(Container):
    source_address: ExecutionAddress
    # [Modified in Izar:EIP8530]
    validator_pubkey: Bytes48
    amount: Gwei
```

### New containers

#### `ValidatorPreregistrationRequest`

*[New in Izar:EIP8205]*

```python
class ValidatorPreregistrationRequest(Container):
    pubkey: XMSSPubkey
    withdrawal_credentials: Bytes32
    vrf_root: VRFRoot
```

#### `ValidatorPreregistration`

*[New in Izar:EIP8205]*

```python
class ValidatorPreregistration(Container):
    pubkey: XMSSPubkey
    withdrawal_credentials: Bytes32
    vrf_root: VRFRoot
    expiry_epoch: Epoch
```

#### `BuilderPreregistrationRequest`

*[New in Izar:EIP8205]*

```python
class BuilderPreregistrationRequest(Container):
    pubkey: XMSSPubkey
    withdrawal_credentials: Bytes32
```

#### `BuilderPreregistration`

*[New in Izar:EIP8205]*

```python
class BuilderPreregistration(Container):
    pubkey: XMSSPubkey
    withdrawal_credentials: Bytes32
    expiry_epoch: Epoch
```

#### `LegacyWithdrawalCredential`

*[New in Izar:V-early]*

```python
class LegacyWithdrawalCredential(Container):
    validator_index: ValidatorIndex
    withdrawal_credentials: Bytes32
```

#### `VoluntaryExitRequest`

*[New in Izar:EIP8531]*

```python
class VoluntaryExitRequest(Container):
    pubkey: XMSSPubkey
```

#### `SetSweepThresholdRequest`

*[New in Izar:EIP8148]*

```python
class SetSweepThresholdRequest(Container):
    source_address: ExecutionAddress
    validator_pubkey: XMSSPubkey
    threshold: Gwei
```

## Helpers

### Math

#### New `bytes_to_uint16`

*[New in Izar:EIP8148]*

```python
def bytes_to_uint16(data: bytes) -> Uint16:
    """
    Return the integer deserialization of ``data`` interpreted as
    ``ENDIANNESS``-endian.
    """
    return Uint16(int.from_bytes(data, ENDIANNESS))
```

### Crypto

#### New `shake256`

*[New in Izar:EIP8530]*

```python
def shake256(data: bytes) -> Bytes40:
    """
    Return the first 40 bytes of the SHAKE256 output of ``data``.
    """
    return Bytes40(shake256_hash(data).digest(40))
```

#### New `xmss_sign`

*[New in Izar:EIP8530]*

```python
def xmss_sign(privkey: Bytes32, leaf_index: Uint64, message: Bytes40) -> XMSSSignature:
    """
    Return the signature of ``message`` at ``leaf_index``.
    """
    return XMSSSignature(xmss.Sign(privkey, leaf_index, message))
```

#### New `xmss_verify`

*[New in Izar:EIP8530]*

```python
def xmss_verify(pubkey: XMSSPubkey, message: Bytes40, signature: XMSSSignature) -> bool:
    """
    Return ``True`` only if ``signature`` is a signature of ``message`` by
    ``pubkey`` at the leaf that ``signature`` carries.
    """
    return xmss.Verify(pubkey, message, signature)
```

### Misc

#### Modified `compute_signing_root`

*[Modified in Izar:EIP8530]*

```python
def compute_signing_root(ssz_object: SSZObject, domain: Domain) -> Bytes40:
    """
    Return the signing root for the corresponding signing data, padded with
    zero bytes to the 40 bytes that leanXMSS signs.
    """
    signing_root = hash_tree_root(
        SigningData(
            object_root=hash_tree_root(ssz_object),
            domain=domain,
        )
    )
    # [Modified in Izar:EIP8530]
    return Bytes40(signing_root + Bytes8())
```

#### Modified `compute_balance_weighted_selection`

*[Modified in Izar:EIP8561]*

```python
def compute_balance_weighted_selection(
    state: BeaconState,
    indices: Sequence[ValidatorIndex],
    seed: Bytes32,
    size: Uint64,
    shuffle_indices: bool,
) -> Sequence[ValidatorIndex]:
    """
    Return ``size`` indices sampled by effective balance, using ``indices``
    as candidates. If ``shuffle_indices`` is ``True``, candidate indices
    are themselves sampled from ``indices`` by shuffling it, otherwise
    ``indices`` is traversed in order. The returned list can contain duplicates.
    """
    MAX_RANDOM_VALUE = 2**16 - 1
    total = Uint64(len(indices))
    assert total > 0
    effective_balances = [state.validators[index].effective_balance for index in indices]
    selected: list[ValidatorIndex] = []
    i = Uint64(0)
    while len(selected) < size:
        offset = i % 16 * 2
        if offset == 0:
            random_bytes = sha256(seed + uint_to_bytes(i // 16))
        next_index = i % total
        if shuffle_indices:
            next_index = compute_shuffled_index(next_index, total, seed)
        weight = effective_balances[next_index] * MAX_RANDOM_VALUE
        random_value = bytes_to_uint64(random_bytes[offset : offset + 2])
        # [Modified in Izar:V-early]
        # EIP-8561 is deferred, so effective balances stay at most `MAX_EFFECTIVE_BALANCE_ELECTRA`
        threshold = MAX_EFFECTIVE_BALANCE_ELECTRA * random_value
        if weight >= threshold:
            selected.append(indices[next_index])
        i += 1
    return selected
```

#### Modified `compute_ptc`

*[Modified in Izar:V-early]*

*Note*: The upgrade can leave fewer live validators than slots in an epoch, so a
slot with no attesters draws its committee from all live validators of the
epoch.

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
    # [New in Izar:V-early]
    # With fewer live validators than slots, a slot can have no attesters
    if len(indices) == 0:
        indices = list(get_active_validator_indices(state, epoch))
    return PayloadTimelinessCommittee(
        data=compute_balance_weighted_selection(
            state,
            indices,
            seed,
            # [Modified in Izar]
            size=PTC_SIZE_IZAR,
            shuffle_indices=False,
        )
    )
```

#### New `compute_legacy_xmss_pubkey`

*[New in Izar:EIP8530]*

```python
def compute_legacy_xmss_pubkey(pubkey: Bytes48) -> XMSSPubkey:
    """
    Return the XMSS public key derived from the BLS public key ``pubkey``.
    """
    return XMSSPubkey(shake256(pubkey + LEGACY_XMSS_PUBKEY_DOMAIN))
```

#### New `compute_legacy_vrf_root`

*[New in Izar:EIP8530]*

```python
def compute_legacy_vrf_root(pubkey: Bytes48) -> VRFRoot:
    """
    Return the VRF root derived from the BLS public key ``pubkey``.
    """
    return VRFRoot(shake256(pubkey + LEGACY_VRF_ROOT_DOMAIN))
```

#### New `compute_deposit_pubkey`

*[New in Izar:EIP8530]*

*Note*: The key of a legacy deposit is bound to its withdrawal credentials. A
key derived from the BLS public key alone could be taken by an earlier deposit
with other withdrawal credentials, which the deposit would then top up.

```python
def compute_deposit_pubkey(
    pubkey: Bytes48,
    withdrawal_credentials: Bytes32,
) -> XMSSPubkey:
    """
    Return the XMSS public key that a deposit naming ``pubkey`` with
    ``withdrawal_credentials`` is for.
    """
    if is_legacy_pubkey(pubkey):
        return XMSSPubkey(shake256(pubkey + withdrawal_credentials + LEGACY_DEPOSIT_PUBKEY_DOMAIN))
    return XMSSPubkey(pubkey[8:])
```

#### New `compute_vrf_leaf`

*[New in Izar:EIP8530]*

```python
def compute_vrf_leaf(secret: Bytes40, index: Uint64) -> Bytes40:
    """
    Return the leaf at ``index`` of a VRF tree, which commits to ``secret``.
    """
    return shake256(VRF_LEAF_DOMAIN + secret + uint_to_bytes(index))
```

#### New `compute_deposit_vrf_root`

*[New in Izar:EIP8530]*

```python
def compute_deposit_vrf_root(deposit: PendingDeposit) -> VRFRoot:
    """
    Return the VRF root of the validator that ``deposit`` creates.
    """
    if is_legacy_pubkey(deposit.pubkey):
        return compute_legacy_vrf_root(deposit.pubkey)
    return VRFRoot(deposit.signature[:40])
```

#### New `compute_pre_fork_execution_requests_root`

*[New in Izar:EIP8530]*

```python
def compute_pre_fork_execution_requests_root(requests: ExecutionRequests) -> Root:
    """
    Return the root of ``requests`` as the Heze ``ExecutionRequests``.
    """
    deposits = ssz_serialize(requests.deposits)
    withdrawals = ssz_serialize(requests.withdrawals)
    consolidations = ssz_serialize(requests.consolidations)
    builder_deposits = ssz_serialize(requests.builder_deposits)
    builder_exits = ssz_serialize(requests.builder_exits)
    return hash_tree_root(
        heze.ExecutionRequests(
            deposits=ssz_deserialize(heze.DepositRequests, deposits),
            withdrawals=ssz_deserialize(heze.WithdrawalRequests, withdrawals),
            consolidations=ssz_deserialize(heze.ConsolidationRequests, consolidations),
            builder_deposits=ssz_deserialize(heze.BuilderDepositRequests, builder_deposits),
            builder_exits=ssz_deserialize(heze.BuilderExitRequests, builder_exits),
            validator_pq_registrations=requests.validator_pq_registrations,
            builder_pq_registrations=requests.builder_pq_registrations,
        )
    )
```

### Predicates

#### New `is_legacy_pubkey`

*[New in Izar:EIP8530]*

```python
def is_legacy_pubkey(pubkey: Bytes48) -> bool:
    """
    Check if ``pubkey`` is a BLS public key rather than an XMSS public key.
    """
    return pubkey[:8] != XMSS_DEPOSIT_PREFIX
```

#### New `is_valid_vrf_proof`

*[New in Izar:EIP8530]*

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
            value = shake256(proof[height + 1] + value)
        else:
            value = shake256(value + proof[height + 1])
    return value == state.validators[validator_index].vrf_root
```

#### Modified `is_pending_validator`

*[Modified in Izar:EIP8530]*

```python
def is_pending_validator(
    pending_deposits: Sequence[PendingDeposit],
    # [Modified in Izar:EIP8530]
    pubkey: XMSSPubkey,
) -> bool:
    """
    Check if a pending deposit is in the queue for the given pubkey.
    """
    for pending_deposit in pending_deposits:
        # [Modified in Izar:EIP8530]
        deposit_pubkey = compute_deposit_pubkey(
            pending_deposit.pubkey, pending_deposit.withdrawal_credentials
        )
        if deposit_pubkey == pubkey:
            return True
    return False
```

#### Modified `is_valid_indexed_attestation`

*[Modified in Izar:EIP8530:EIP8558]*

*Note*: A frozen validator that never registered holds a key derived from its
BLS public key, for which no one knows a secret key, so no signature of it
verifies.

```python
def is_valid_indexed_attestation(
    state: BeaconState, indexed_attestation: IndexedAttestation
) -> bool:
    """
    Check if ``indexed_attestation`` is not empty, has sorted and unique indices
    of validators in ``state`` and has a valid signature for each index.
    """
    # Verify indices are sorted and unique
    indices = indexed_attestation.attesting_indices
    if len(indices) == 0 or list(indices) != sorted(set(indices)):
        return False
    # [Modified in Izar:EIP8530]
    if not all(index < len(state.validators) for index in indices):
        return False
    # [New in Izar:EIP8558]
    # Verify one signature for each index
    if len(indexed_attestation.signature) != len(indices):
        return False
    domain = get_domain(state, DOMAIN_BEACON_ATTESTER, indexed_attestation.data.target.epoch)
    signing_root = compute_signing_root(indexed_attestation.data, domain)
    for index, signature in zip(indices, indexed_attestation.signature, strict=True):
        if not xmss_verify(state.validators[index].pubkey, signing_root, signature):
            return False
    return True
```

#### New `is_frozen_validator`

*[New in Izar:V-early]*

*Note*: The upgrade freezes a validator by setting its exit epoch to the upgrade
epoch and leaving its withdrawable epoch at `FAR_FUTURE_EPOCH`. No other path
sets a finite exit epoch without a finite withdrawable epoch, so this marks the
validators that a later fork lets re-enter or exit.

```python
def is_frozen_validator(validator: Validator) -> bool:
    """
    Check if ``validator`` was frozen by the upgrade.
    """
    return (
        validator.exit_epoch != FAR_FUTURE_EPOCH
        and validator.withdrawable_epoch == FAR_FUTURE_EPOCH
    )
```

#### Modified `is_slashable_validator`

*[Modified in Izar:V-early]*

*Note*: A frozen validator holds a key no one can sign with, so it cannot be
slashed anyway. Excluding it keeps a slashed validator from ever carrying the
`FAR_FUTURE_EPOCH` withdrawable epoch of a frozen one.

```python
def is_slashable_validator(validator: Validator, epoch: Epoch) -> bool:
    """
    Check if ``validator`` is slashable.
    """
    return (
        (not validator.slashed)
        and (validator.activation_epoch <= epoch < validator.withdrawable_epoch)
        # [New in Izar:V-early]
        and not is_frozen_validator(validator)
    )
```

#### Modified `is_fully_withdrawable_validator`

*[Modified in Izar]*

```python
def is_fully_withdrawable_validator(validator: Validator, balance: Gwei, epoch: Epoch) -> bool:
    """
    Check if ``validator`` is fully withdrawable.
    """
    # [Modified in Izar]
    return (
        validator.withdrawable_epoch <= epoch
        and balance > 0
        # [New in Izar:V-early]
        and validator.execution_address != ExecutionAddress()
    )
```

*Note*: A validator with `0x00` withdrawal credentials has no execution address,
so its balance stays in the beacon state for a later fork to pay out.

#### Modified `is_partially_withdrawable_validator`

*[Modified in Izar]*

```python
def is_partially_withdrawable_validator(validator: Validator, balance: Gwei) -> bool:
    """
    Check if ``validator`` is partially withdrawable.
    """
    # [Modified in Izar]
    has_max_effective_balance = validator.effective_balance == validator.sweep_threshold
    # [Modified in Izar]
    has_excess_balance = balance > validator.sweep_threshold
    # [Modified in Izar]
    return (
        has_max_effective_balance
        and has_excess_balance
        # [New in Izar:V-early]
        and not is_frozen_validator(validator)
        # [New in Izar:V-early]
        and validator.execution_address != ExecutionAddress()
    )
```

### Beacon state accessors

#### Modified `get_indexed_attestation`

*[Modified in Izar:EIP8530]*

```python
def get_indexed_attestation(state: BeaconState, attestation: Attestation) -> IndexedAttestation:
    """
    Return the indexed attestation corresponding to ``attestation``.
    """
    attesting_indices = get_attesting_indices(state, attestation)

    return IndexedAttestation(
        attesting_indices=AttestingIndices(data=sorted(attesting_indices)),
        data=attestation.data,
        # [Modified in Izar:EIP8558]
        signature=attestation.signature,
    )
```

#### New `get_attestation_signature_count`

*[New in Izar:EIP8558]*

```python
def get_attestation_signature_count(body: BeaconBlockBody) -> Uint64:
    """
    Return the number of attestation signatures that ``body`` carries, in its
    attestations and its attester slashings.
    """
    return Uint64(
        sum(get_set_bit_count(attestation.aggregation_bits) for attestation in body.attestations)
        + get_attester_slashing_signature_count(body)
    )
```

#### New `get_attester_slashing_signature_count`

*[New in Izar:EIP8558]*

```python
def get_attester_slashing_signature_count(body: BeaconBlockBody) -> Uint64:
    """
    Return the number of signatures that the attester slashings of ``body``
    carry, in both indexed attestations of each.
    """
    return Uint64(
        sum(
            len(attester_slashing.attestation_1.attesting_indices)
            + len(attester_slashing.attestation_2.attesting_indices)
            for attester_slashing in body.attester_slashings
        )
    )
```

#### New `has_valid_signature_counts`

*[New in Izar:EIP8558]*

*Note*: Block processing and the `beacon_block` gossip topic both check a block
with this function.

```python
def has_valid_signature_counts(body: BeaconBlockBody) -> bool:
    """
    Check that ``body`` carries no more attestation signatures, and no more
    attester slashing signatures, than a block can.
    """
    return (
        get_attestation_signature_count(body) <= MAX_ATTESTATION_SIGNATURES_PER_BLOCK
        and get_attester_slashing_signature_count(body)
        <= MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK
    )
```

#### New `get_validator_preregistration`

*[New in Izar:EIP8205]*

```python
def get_validator_preregistration(
    state: BeaconState,
    pubkey: XMSSPubkey,
) -> ValidatorPreregistration | None:
    """
    Return the validator preregistration of ``pubkey``, if any.
    """
    for preregistration in state.validator_preregistrations:
        if preregistration.pubkey == pubkey:
            return preregistration
    return None
```

#### New `get_builder_preregistration`

*[New in Izar:EIP8205]*

```python
def get_builder_preregistration(
    state: BeaconState,
    pubkey: XMSSPubkey,
) -> BuilderPreregistration | None:
    """
    Return the builder preregistration of ``pubkey``, if any.
    """
    for preregistration in state.builder_preregistrations:
        if preregistration.pubkey == pubkey:
            return preregistration
    return None
```

### Beacon state mutators

#### Modified `initiate_validator_exit`

*[Modified in Izar:EIP8530]*

*Note*: This no longer removes the PQ registration.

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
```

#### Modified `initiate_validator_consolidation`

*[Modified in Izar:EIP8530]*

*Note*: This no longer removes the PQ registration.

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
```

#### Modified `initiate_builder_exit`

*[Modified in Izar:EIP8530]*

*Note*: This no longer removes the PQ registration.

```python
def initiate_builder_exit(state: BeaconState, builder_index: BuilderIndex) -> None:
    """
    Initiate the exit of the builder with index ``index``.
    """
    # Set builder exit epoch
    builder = state.builders[builder_index]
    builder.withdrawable_epoch = get_current_epoch(state) + MIN_BUILDER_WITHDRAWABILITY_DELAY
```

#### New `remove_validator_preregistration`

*[New in Izar:EIP8205]*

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

#### New `remove_builder_preregistration`

*[New in Izar:EIP8205]*

```python
def remove_builder_preregistration(state: BeaconState, pubkey: XMSSPubkey) -> None:
    """
    Remove the builder preregistration of ``pubkey``.
    """
    state.builder_preregistrations = BuilderPreregistrations(
        data=[
            preregistration
            for preregistration in state.builder_preregistrations
            if preregistration.pubkey != pubkey
        ]
    )
```

## Beacon chain state transition function

### Modified `verify_block_signature`

*[Modified in Izar:EIP8530]*

```python
def verify_block_signature(state: BeaconState, signed_block: SignedBeaconBlock) -> bool:
    proposer = state.validators[signed_block.message.proposer_index]
    signing_root = compute_signing_root(
        signed_block.message, get_domain(state, DOMAIN_BEACON_PROPOSER)
    )
    # [Modified in Izar:EIP8530]
    return xmss_verify(proposer.pubkey, signing_root, signed_block.signature)
```

### Epoch processing

#### Modified `process_epoch`

*[Modified in Izar:EIP8205:EIP8390]*

```python
def process_epoch(state: BeaconState) -> None:
    process_justification_and_finalization(state)
    process_inactivity_updates(state)
    process_rewards_and_penalties(state)
    process_registry_updates(state)
    process_slashings(state)
    # [Modified in Izar:V-early]
    # Removed `process_pending_deposits`, deferred to a later fork
    process_pending_consolidations(state)
    process_builder_pending_payments(state)
    process_effective_balance_updates(state)
    process_slashings_reset(state)
    process_randao_mixes_reset(state)
    process_historical_summaries_update(state)
    process_participation_flag_updates(state)
    # [Modified in Izar:EIP8390]
    # Removed `process_sync_committee_updates`
    process_proposer_lookahead(state)
    process_ptc_window(state)
    # [New in Izar:EIP8205]
    process_preregistration_expiry(state)
```

#### Pending deposits

*[Modified in Izar:V-early]*

*Note*: `process_pending_deposits` no longer runs. Every pending deposit, those
from before the upgrade and those that deposit requests add after it, stays in
`pending_deposits` for a later fork to apply. None is dropped or refunded, so a
deposit with `0x00` withdrawal credentials for a new validator keeps its amount
too, where the Izar upgrade without V-early would drop it. No validator is
created after the upgrade, so none can become live.

#### Modified `process_inactivity_updates`

*[Modified in Izar:V-early]*

*Note*: The participation of the epoch before the upgrade is signed with BLS and
includes frozen validators, so the upgrade clears it and the first epoch
transition after the upgrade neither updates inactivity scores nor applies
rewards and penalties.

```python
def process_inactivity_updates(state: BeaconState) -> None:
    # Skip the genesis epoch as score updates are based on the previous epoch participation
    if get_current_epoch(state) == GENESIS_EPOCH:
        return
    # [New in Izar:V-early]
    # Skip the epoch before the upgrade
    if get_previous_epoch(state) < state.fork.epoch:
        return

    for index in get_eligible_validator_indices(state):
        # Increase the inactivity score of inactive validators
        if index in get_unslashed_participating_indices(
            state, TIMELY_TARGET_FLAG_INDEX, get_previous_epoch(state)
        ):
            state.inactivity_scores[index] = saturating_sub(state.inactivity_scores[index], 1)
        else:
            state.inactivity_scores[index] += INACTIVITY_SCORE_BIAS
        # Decrease the inactivity score of all eligible validators during a leak-free epoch
        if not is_in_inactivity_leak(state):
            state.inactivity_scores[index] = saturating_sub(
                state.inactivity_scores[index], INACTIVITY_SCORE_RECOVERY_RATE
            )
```

#### Modified `process_rewards_and_penalties`

*[Modified in Izar:V-early]*

```python
def process_rewards_and_penalties(state: BeaconState) -> None:
    # No rewards are applied at the end of `GENESIS_EPOCH` because rewards are for work done in the previous epoch
    if get_current_epoch(state) == GENESIS_EPOCH:
        return
    # [New in Izar:V-early]
    # Skip the epoch before the upgrade
    if get_previous_epoch(state) < state.fork.epoch:
        return

    flag_deltas = [
        get_flag_index_deltas(state, flag_index)
        for flag_index in range(len(PARTICIPATION_FLAG_WEIGHTS))
    ]
    deltas = flag_deltas + [get_inactivity_penalty_deltas(state)]
    for rewards, penalties in deltas:
        for index in range(len(state.validators)):
            increase_balance(state, ValidatorIndex(index), rewards[index])
            decrease_balance(state, ValidatorIndex(index), penalties[index])
```

#### Modified `process_slashings`

*[Modified in Izar:V-early]*

*Note*: The total active balance after the upgrade is the stake of the live
validators only. A validator slashed before the upgrade exits by the upgrade
epoch, since the upgrade caps the exit epoch of every validator that is not
live, and is charged against the larger of the live total and the Heze total
active balance at the upgrade, rather than many times its Heze penalty. Heze
would charge against its total at the midpoint epoch instead, so the charge is
lower than Heze's when that total would have shrunk by then, and higher when
stake queued to activate, which V-early freezes, would have grown it. A
validator slashed after the upgrade exits after it and is charged against the
live stake, the stake it attacked.

```python
def process_slashings(state: BeaconState) -> None:
    epoch = get_current_epoch(state)
    total_balance = get_total_active_balance(state)
    increment = (
        EFFECTIVE_BALANCE_INCREMENT  # Factored out from total balance to avoid Uint64 overflow
    )
    for index, validator in enumerate(state.validators):
        if (
            validator.slashed
            and epoch + EPOCHS_PER_SLASHINGS_VECTOR // 2 == validator.withdrawable_epoch
        ):
            # [New in Izar:V-early]
            slashed_balance = total_balance
            if validator.exit_epoch <= IZAR_FORK_EPOCH:
                slashed_balance = max(total_balance, state.upgrade_total_active_balance)
            adjusted_total_slashing_balance = min(
                Gwei(sum(state.slashings)) * PROPORTIONAL_SLASHING_MULTIPLIER_BELLATRIX,
                slashed_balance,
            )
            penalty_per_effective_balance_increment = adjusted_total_slashing_balance // (
                slashed_balance // increment
            )
            effective_balance_increments = validator.effective_balance // increment
            penalty = penalty_per_effective_balance_increment * effective_balance_increments
            decrease_balance(state, ValidatorIndex(index), penalty)
```

#### New `process_preregistration_expiry`

*[New in Izar:EIP8205]*

*Note*: Expiry is evaluated against the epoch of the latest payload, since its
execution requests are not applied until the next block. This keeps a
preregistration until every payload before its `expiry_epoch` has had its
requests checked against it, even across empty epochs.

```python
def process_preregistration_expiry(state: BeaconState) -> None:
    """
    Remove the validator and builder preregistrations that have expired.
    """
    latest_payload_epoch = compute_epoch_at_slot(state.latest_execution_payload_bid.slot)
    state.validator_preregistrations = ValidatorPreregistrations(
        data=[
            preregistration
            for preregistration in state.validator_preregistrations
            if latest_payload_epoch < preregistration.expiry_epoch
        ]
    )
    state.builder_preregistrations = BuilderPreregistrations(
        data=[
            preregistration
            for preregistration in state.builder_preregistrations
            if latest_payload_epoch < preregistration.expiry_epoch
        ]
    )
```

#### Modified `apply_pending_deposit`

*[Modified in Izar:EIP8530]*

*Note*: Deposits carry no signature, so a deposit for a new validator is not
verified. The validator of a legacy deposit is exited without consuming exit
churn, since it was never active.

```python
def apply_pending_deposit(state: BeaconState, deposit: PendingDeposit) -> None:
    """
    Applies ``deposit`` to the ``state`` without creating validators with BLS withdrawal credentials.
    """
    # [New in Izar:EIP8530]
    pubkey = compute_deposit_pubkey(deposit.pubkey, deposit.withdrawal_credentials)
    validator_pubkeys = [validator.pubkey for validator in state.validators]
    # [Modified in Izar:EIP8530]
    if pubkey not in validator_pubkeys:
        # Do not create validators with BLS withdrawal credentials
        if deposit.withdrawal_credentials[:1] == BLS_WITHDRAWAL_PREFIX:
            return
        # [New in Izar:EIP8530]
        index = get_index_for_new_validator(state)
        add_validator_to_registry(
            state,
            # [Modified in Izar:EIP8530]
            pubkey,
            # [New in Izar:EIP8530]
            compute_deposit_vrf_root(deposit),
            deposit.withdrawal_credentials,
            deposit.amount,
        )
        # [New in Izar:EIP8530]
        if is_legacy_pubkey(deposit.pubkey):
            epoch = get_current_epoch(state)
            validator = state.validators[index]
            validator.exit_epoch = epoch
            validator.withdrawable_epoch = epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    else:
        # [Modified in Izar:EIP8530]
        validator_index = ValidatorIndex(validator_pubkeys.index(pubkey))
        increase_balance(state, validator_index, deposit.amount)
```

#### Modified `process_pending_deposits`

*[Modified in Izar:EIP8530]*

```python
def process_pending_deposits(state: BeaconState) -> None:
    next_epoch = get_current_epoch(state) + 1
    available_for_processing = state.deposit_balance_to_consume + get_activation_churn_limit(state)
    processed_amount = 0
    next_deposit_index = 0
    deposits_to_postpone = []
    is_churn_limit_reached = False
    finalized_slot = compute_start_slot_at_epoch(state.finalized_checkpoint.epoch)

    for deposit in state.pending_deposits:
        # Check if deposit has been finalized, otherwise, stop processing.
        if deposit.slot > finalized_slot:
            break

        # Check if number of processed deposits has not reached the limit, otherwise, stop processing.
        if next_deposit_index >= MAX_PENDING_DEPOSITS_PER_EPOCH:
            break

        # Read validator state
        is_validator_exited = False
        is_validator_withdrawn = False
        # [New in Izar:EIP8530]
        pubkey = compute_deposit_pubkey(deposit.pubkey, deposit.withdrawal_credentials)
        validator_pubkeys = [validator.pubkey for validator in state.validators]
        # [Modified in Izar:EIP8530]
        if pubkey in validator_pubkeys:
            # [Modified in Izar:EIP8530]
            validator = state.validators[ValidatorIndex(validator_pubkeys.index(pubkey))]
            is_validator_exited = validator.exit_epoch < FAR_FUTURE_EPOCH
            is_validator_withdrawn = validator.withdrawable_epoch < next_epoch

        if is_validator_withdrawn:
            # Deposited balance will never become active. Increase balance but do not consume churn
            apply_pending_deposit(state, deposit)
        elif is_validator_exited:
            # Validator is exiting, postpone the deposit until after withdrawable epoch
            deposits_to_postpone.append(deposit)
        else:
            # Check if deposit fits in the churn, otherwise, do no more deposit processing in this epoch.
            is_churn_limit_reached = processed_amount + deposit.amount > available_for_processing
            if is_churn_limit_reached:
                break

            # Consume churn and apply deposit.
            processed_amount += deposit.amount
            apply_pending_deposit(state, deposit)

        # Regardless of how the deposit was handled, we move on in the queue.
        next_deposit_index += 1

    state.pending_deposits = state.pending_deposits[next_deposit_index:] + deposits_to_postpone

    # Accumulate churn only if the churn limit has been hit.
    if is_churn_limit_reached:
        state.deposit_balance_to_consume = available_for_processing - processed_amount
    else:
        state.deposit_balance_to_consume = Gwei(0)
```

#### Modified `process_effective_balance_updates`

*[Modified in Izar]*

```python
def process_effective_balance_updates(state: BeaconState) -> None:
    # Update effective balances with hysteresis
    for index, validator in enumerate(state.validators):
        balance = state.balances[index]
        HYSTERESIS_INCREMENT = Uint64(EFFECTIVE_BALANCE_INCREMENT // HYSTERESIS_QUOTIENT)
        DOWNWARD_THRESHOLD = HYSTERESIS_INCREMENT * HYSTERESIS_DOWNWARD_MULTIPLIER
        UPWARD_THRESHOLD = HYSTERESIS_INCREMENT * HYSTERESIS_UPWARD_MULTIPLIER

        if (
            balance + DOWNWARD_THRESHOLD < validator.effective_balance
            or validator.effective_balance + UPWARD_THRESHOLD < balance
        ):
            validator.effective_balance = min(
                balance - balance % EFFECTIVE_BALANCE_INCREMENT,
                # [Modified in Izar]
                validator.sweep_threshold,
            )
```

### Block processing

#### Modified `process_block`

*[Modified in Izar:EIP8390]*

```python
def process_block(state: BeaconState, block: BeaconBlock) -> None:
    parent_slot = state.latest_block_header.slot

    process_parent_execution_payload(state, block)
    process_block_header(state, block)
    process_withdrawals(state)
    process_execution_payload_bid(state, block.body.signed_execution_payload_bid)
    process_randao(state, block.body)
    process_operations(state, block.body, parent_slot)
    # [Modified in Izar:EIP8390]
    # Removed `process_sync_aggregate`
```

#### Modified `process_randao`

*[Modified in Izar:EIP8530]*

*Note*: The reveal is the proposer's VRF proof for the slot, and the secret it
reveals is mixed in. The proposer committed to its secrets when it registered
its VRF root, so it cannot grind the reveal and can only withhold its block.

```python
def process_randao(state: BeaconState, body: BeaconBlockBody) -> None:
    epoch = get_current_epoch(state)
    # Verify RANDAO reveal
    # [Modified in Izar:EIP8530]
    assert is_valid_vrf_proof(
        state,
        get_beacon_proposer_index(state),
        state.slot,
        body.randao_reveal,
    )
    # Mix in RANDAO reveal
    # [New in Izar:EIP8530]
    prev_randao = get_randao_mix(state, epoch)
    # [Modified in Izar:EIP8530]
    mix = sha256(prev_randao + body.randao_reveal[0] + DOMAIN_RANDAO)
    state.randao_mixes[epoch % EPOCHS_PER_HISTORICAL_VECTOR] = mix
```

#### Withdrawals

##### Modified `get_pending_partial_withdrawals`

*[Modified in Izar]*

```python
def get_pending_partial_withdrawals(
    state: BeaconState,
    withdrawal_index: WithdrawalIndex,
    prior_withdrawals: Sequence[Withdrawal],
) -> tuple[Sequence[Withdrawal], WithdrawalIndex, Uint64]:
    epoch = get_current_epoch(state)
    withdrawals_limit = min(
        len(prior_withdrawals) + MAX_PENDING_PARTIALS_PER_WITHDRAWALS_SWEEP,
        MAX_WITHDRAWALS_PER_PAYLOAD - 1,
    )
    assert len(prior_withdrawals) <= withdrawals_limit

    processed_count = Uint64(0)
    withdrawals: list[Withdrawal] = []
    for withdrawal in state.pending_partial_withdrawals:
        all_withdrawals = list(prior_withdrawals) + withdrawals
        is_withdrawable = withdrawal.withdrawable_epoch <= epoch
        has_reached_limit = len(all_withdrawals) >= withdrawals_limit
        if not is_withdrawable or has_reached_limit:
            break

        validator_index = withdrawal.validator_index
        validator = state.validators[validator_index]
        balance = get_balance_after_withdrawals(state, validator_index, all_withdrawals)
        if is_eligible_for_partial_withdrawals(validator, balance):
            withdrawal_amount = min(balance - MIN_ACTIVATION_BALANCE, withdrawal.amount)
            withdrawals.append(
                Withdrawal(
                    index=withdrawal_index,
                    validator_index=validator_index,
                    # [Modified in Izar]
                    address=validator.execution_address,
                    amount=withdrawal_amount,
                )
            )
            withdrawal_index += 1

        processed_count += 1

    return withdrawals, withdrawal_index, processed_count
```

##### Modified `get_validators_sweep_withdrawals`

*[Modified in Izar]*

```python
def get_validators_sweep_withdrawals(
    state: BeaconState,
    withdrawal_index: WithdrawalIndex,
    prior_withdrawals: Sequence[Withdrawal],
) -> tuple[Sequence[Withdrawal], WithdrawalIndex, Uint64]:
    epoch = get_current_epoch(state)
    validators_limit = min(len(state.validators), MAX_VALIDATORS_PER_WITHDRAWALS_SWEEP)
    withdrawals_limit = MAX_WITHDRAWALS_PER_PAYLOAD
    # There must be at least one space reserved for validator sweep withdrawals
    assert len(prior_withdrawals) < withdrawals_limit

    processed_count = Uint64(0)
    withdrawals: list[Withdrawal] = []
    validator_index = state.next_withdrawal_validator_index
    for _ in range(validators_limit):
        all_withdrawals = list(prior_withdrawals) + withdrawals
        has_reached_limit = len(all_withdrawals) >= withdrawals_limit
        if has_reached_limit:
            break

        validator = state.validators[validator_index]
        balance = get_balance_after_withdrawals(state, validator_index, all_withdrawals)
        if is_fully_withdrawable_validator(validator, balance, epoch):
            withdrawals.append(
                Withdrawal(
                    index=withdrawal_index,
                    validator_index=validator_index,
                    # [Modified in Izar]
                    address=validator.execution_address,
                    amount=balance,
                )
            )
            withdrawal_index += 1
        elif is_partially_withdrawable_validator(validator, balance):
            withdrawals.append(
                Withdrawal(
                    index=withdrawal_index,
                    validator_index=validator_index,
                    # [Modified in Izar]
                    address=validator.execution_address,
                    # [Modified in Izar]
                    amount=balance - validator.sweep_threshold,
                )
            )
            withdrawal_index += 1

        validator_index = (validator_index + 1) % len(state.validators)
        processed_count += 1

    return withdrawals, withdrawal_index, processed_count
```

#### Execution payload

##### Modified `get_execution_requests_list`

*[Modified in Izar:EIP8148:EIP8205:EIP8531]*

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
        # [New in Izar:EIP8205]
        (VALIDATOR_PREREGISTRATION_REQUEST_TYPE, execution_requests.validator_preregistrations),
        # [New in Izar:EIP8205]
        (BUILDER_PREREGISTRATION_REQUEST_TYPE, execution_requests.builder_preregistrations),
        # [New in Izar:EIP8531]
        (VOLUNTARY_EXIT_REQUEST_TYPE, execution_requests.voluntary_exits),
        # [New in Izar:EIP8148]
        (SWEEP_THRESHOLD_REQUEST_TYPE, execution_requests.sweep_thresholds),
    ]

    return [
        request_type + ssz_serialize(request_data)
        for request_type, request_data in requests
        if len(request_data) != 0
    ]
```

##### Modified `verify_execution_payload_envelope_signature`

*[Modified in Izar:EIP8530]*

```python
def verify_execution_payload_envelope_signature(
    state: BeaconState, signed_envelope: SignedExecutionPayloadEnvelope
) -> bool:
    builder_index = signed_envelope.message.builder_index
    if builder_index == BUILDER_INDEX_SELF_BUILD:
        validator_index = state.latest_block_header.proposer_index
        pubkey = state.validators[validator_index].pubkey
    else:
        pubkey = state.builders[builder_index].pubkey

    signing_root = compute_signing_root(
        signed_envelope.message, get_domain(state, DOMAIN_BEACON_BUILDER)
    )
    # [Modified in Izar:EIP8530]
    return xmss_verify(pubkey, signing_root, signed_envelope.signature)
```

#### Execution payload bid

##### Modified `verify_execution_payload_bid_signature`

*[Modified in Izar:EIP8530]*

```python
def verify_execution_payload_bid_signature(
    state: BeaconState, signed_bid: SignedExecutionPayloadBid
) -> bool:
    builder = state.builders[signed_bid.message.builder_index]
    signing_root = compute_signing_root(
        signed_bid.message, get_domain(state, DOMAIN_BEACON_BUILDER)
    )
    # [Modified in Izar:EIP8530]
    return xmss_verify(builder.pubkey, signing_root, signed_bid.signature)
```

##### Modified `process_execution_payload_bid`

*[Modified in Izar:EIP8530]*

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
        # [Modified in Izar:EIP8530]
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

*[Modified in Izar:EIP8530:EIP8531]*

```python
def process_operations(state: BeaconState, body: BeaconBlockBody, parent_slot: Slot) -> None:
    def for_ops(operations: Sequence[Any], fn: Callable[..., None], *args: Any) -> None:
        for operation in operations:
            fn(state, operation, *args)

    # [New in Izar:EIP8558]
    assert has_valid_signature_counts(body)

    for_ops(body.proposer_slashings, process_proposer_slashing)
    for_ops(body.attester_slashings, process_attester_slashing)
    for_ops(body.attestations, process_attestation, parent_slot)
    # [Modified in Izar:EIP8531]
    # Removed `process_voluntary_exit`
    # [Modified in Izar:EIP8530]
    # Removed `process_bls_to_execution_change`
    # [Modified in Izar:EIP8530]
    # Removed `process_payload_attestation`
```

##### Modified `process_proposer_slashing`

*[Modified in Izar:EIP8530]*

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
        # [Modified in Izar:EIP8530]
        assert xmss_verify(proposer.pubkey, signing_root, signed_header.signature)

    slash_validator(state, header_1.proposer_index)
```

##### Deposit requests

###### Modified `process_deposit_request`

*[Modified in Izar:EIP8205:EIP8530:V-early]*

*Note*: A deposit request that names a BLS public key is queued, not dropped, so
its amount is kept for a later fork. When the key derived from it is that of a
frozen validator, the deposit names that key, as `compute_pending_deposits` does
at the upgrade. Otherwise it keeps the BLS public key, and the later fork
resolves it.

```python
def process_deposit_request(state: BeaconState, deposit_request: DepositRequest) -> None:
    # [Modified in Izar:V-early]
    if is_legacy_pubkey(deposit_request.pubkey):
        deposit_pubkey = deposit_request.pubkey
        legacy_pubkey = compute_legacy_xmss_pubkey(deposit_request.pubkey)
        if legacy_pubkey in [validator.pubkey for validator in state.validators]:
            deposit_pubkey = Bytes48(XMSS_DEPOSIT_PREFIX + legacy_pubkey)
        state.pending_deposits.append(
            PendingDeposit(
                pubkey=deposit_pubkey,
                withdrawal_credentials=deposit_request.withdrawal_credentials,
                amount=deposit_request.amount,
                signature=deposit_request.signature,
                slot=state.slot,
            )
        )
        return
    # [New in Izar:EIP8530]
    pubkey = compute_deposit_pubkey(deposit_request.pubkey, deposit_request.withdrawal_credentials)
    # [New in Izar:EIP8205]
    preregistration = get_validator_preregistration(state, pubkey)
    if preregistration is not None:
        if deposit_request.withdrawal_credentials != preregistration.withdrawal_credentials:
            return
        if VRFRoot(deposit_request.signature[:40]) != preregistration.vrf_root:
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

###### Modified `get_validator_from_deposit`

*[Modified in Izar:EIP8148:EIP8530:EIP8561]*

```python
def get_validator_from_deposit(
    # [Modified in Izar:EIP8530]
    pubkey: XMSSPubkey,
    # [New in Izar:EIP8530]
    vrf_root: VRFRoot,
    withdrawal_credentials: Bytes32,
    amount: Gwei,
) -> Validator:
    # [New in Izar:EIP8148:EIP8561]
    increments = bytes_to_uint16(withdrawal_credentials[1:3])
    requested_threshold = Gwei(increments) * EFFECTIVE_BALANCE_INCREMENT
    sweep_threshold = requested_threshold
    # [Modified in Izar:V-early]
    # EIP-8561 is deferred
    if requested_threshold < MIN_ACTIVATION_BALANCE:
        sweep_threshold = MAX_EFFECTIVE_BALANCE_ELECTRA
    if requested_threshold > MAX_EFFECTIVE_BALANCE_ELECTRA:
        sweep_threshold = MAX_EFFECTIVE_BALANCE_ELECTRA

    validator = Validator(
        # [New in Izar]
        version=Uint8(0),
        pubkey=pubkey,
        # [New in Izar:EIP8530]
        vrf_root=vrf_root,
        # [New in Izar]
        execution_address=ExecutionAddress(withdrawal_credentials[12:]),
        # [New in Izar:EIP8148]
        sweep_threshold=sweep_threshold,
        effective_balance=Gwei(0),
        slashed=Boolean(False),
        activation_eligibility_epoch=FAR_FUTURE_EPOCH,
        activation_epoch=FAR_FUTURE_EPOCH,
        exit_epoch=FAR_FUTURE_EPOCH,
        withdrawable_epoch=FAR_FUTURE_EPOCH,
    )

    # [Modified in Izar]
    validator.effective_balance = min(
        amount - amount % EFFECTIVE_BALANCE_INCREMENT, validator.sweep_threshold
    )

    return validator
```

###### Modified `add_validator_to_registry`

*[Modified in Izar:EIP8530]*

```python
def add_validator_to_registry(
    state: BeaconState,
    # [Modified in Izar:EIP8530]
    pubkey: XMSSPubkey,
    # [New in Izar:EIP8530]
    vrf_root: VRFRoot,
    withdrawal_credentials: Bytes32,
    amount: Gwei,
) -> None:
    index = get_index_for_new_validator(state)
    # [Modified in Izar:EIP8530]
    validator = get_validator_from_deposit(pubkey, vrf_root, withdrawal_credentials, amount)
    set_or_append_list(state.validators, index, validator)
    set_or_append_list(state.balances, index, amount)
    set_or_append_list(state.previous_epoch_participation, index, ParticipationFlags(0b0000_0000))
    set_or_append_list(state.current_epoch_participation, index, ParticipationFlags(0b0000_0000))
    set_or_append_list(state.inactivity_scores, index, Uint64(0))
```

##### Builder deposit requests

###### Modified `add_builder_to_registry`

*[Modified in Izar:EIP8530]*

```python
def add_builder_to_registry(
    state: BeaconState,
    # [Modified in Izar:EIP8530]
    pubkey: XMSSPubkey,
    version: Uint8,
    execution_address: ExecutionAddress,
    amount: Gwei,
    slot: Slot,
) -> None:
    set_or_append_list(
        state.builders,
        get_index_for_new_builder(state),
        Builder(
            pubkey=pubkey,
            version=version,
            execution_address=execution_address,
            balance=amount,
            deposit_epoch=compute_epoch_at_slot(slot),
            withdrawable_epoch=FAR_FUTURE_EPOCH,
        ),
    )
```

###### Modified `process_builder_deposit_request`

*[Modified in Izar:EIP8205:EIP8530]*

*Note*: A builder deposit is processed at once, so anyone who sees a legacy
deposit could get in first with a deposit naming its key as an XMSS public key
and their own address. A legacy deposit is therefore ignored, and its amount is
not credited, if a builder with another address already holds its key.

```python
def process_builder_deposit_request(state: BeaconState, request: BuilderDepositRequest) -> None:
    # Ignore deposits with unexpected withdrawal credential prefixes
    if not is_builder_withdrawal_credential(request.withdrawal_credentials):
        return

    # [New in Izar:EIP8530]
    pubkey = compute_deposit_pubkey(request.pubkey, request.withdrawal_credentials)
    # [New in Izar:EIP8205]
    preregistration = get_builder_preregistration(state, pubkey)
    if preregistration is not None:
        if request.withdrawal_credentials != preregistration.withdrawal_credentials:
            return
        remove_builder_preregistration(state, pubkey)

    builder_pubkeys = [builder.pubkey for builder in state.builders]
    # [Modified in Izar:EIP8530]
    if pubkey not in builder_pubkeys:
        # [New in Izar:EIP8530]
        builder_index = get_index_for_new_builder(state)
        add_builder_to_registry(
            state,
            # [Modified in Izar:EIP8530]
            pubkey,
            PAYLOAD_BUILDER_VERSION,
            ExecutionAddress(request.withdrawal_credentials[12:]),
            request.amount,
            state.slot,
        )
        # [New in Izar:EIP8530]
        if is_legacy_pubkey(request.pubkey):
            initiate_builder_exit(state, builder_index)
    else:
        # [Modified in Izar:EIP8530]
        builder_index = BuilderIndex(builder_pubkeys.index(pubkey))
        builder = state.builders[builder_index]

        # [New in Izar:EIP8530]
        # A legacy deposit tops up only a builder with its own address
        address = ExecutionAddress(request.withdrawal_credentials[12:])
        if is_legacy_pubkey(request.pubkey) and builder.execution_address != address:
            return

        # If exited and swept, reset the withdrawable epoch
        if builder.withdrawable_epoch != FAR_FUTURE_EPOCH and builder.balance == 0:
            epoch = get_current_epoch(state)
            builder.withdrawable_epoch = epoch + MIN_BUILDER_WITHDRAWABILITY_DELAY

        # Increase balance by deposit amount
        builder.balance += request.amount
```

##### Builder exit requests

###### Modified `process_builder_exit_request`

*[Modified in Izar:EIP8530]*

```python
def process_builder_exit_request(state: BeaconState, request: BuilderExitRequest) -> None:
    # [New in Izar:EIP8530]
    pubkey = XMSSPubkey(request.pubkey[8:])
    builder_pubkeys = [builder.pubkey for builder in state.builders]
    # [Modified in Izar:EIP8530]
    if pubkey not in builder_pubkeys:
        return

    # [Modified in Izar:EIP8530]
    builder_index = BuilderIndex(builder_pubkeys.index(pubkey))
    builder = state.builders[builder_index]

    if not is_active_builder(state, builder_index):
        return
    if builder.execution_address != request.source_address:
        return
    if get_pending_balance_to_withdraw_for_builder(state, builder_index) != 0:
        return

    initiate_builder_exit(state, builder_index)
```

##### Execution-layer withdrawal requests

###### Modified `process_withdrawal_request`

*[Modified in Izar:EIP8530]*

```python
def process_withdrawal_request(state: BeaconState, withdrawal_request: WithdrawalRequest) -> None:
    # [New in Izar:EIP8530]
    if is_legacy_pubkey(withdrawal_request.validator_pubkey):
        return

    amount = withdrawal_request.amount
    is_full_exit_request = amount == FULL_EXIT_REQUEST_AMOUNT

    # If partial withdrawal queue is full, only full exits are processed
    if (
        len(state.pending_partial_withdrawals) == PENDING_PARTIAL_WITHDRAWALS_LIMIT
        and not is_full_exit_request
    ):
        return

    validator_pubkeys = [validator.pubkey for validator in state.validators]
    # Verify pubkey exists
    # [Modified in Izar:EIP8530]
    request_pubkey = XMSSPubkey(withdrawal_request.validator_pubkey[8:])
    if request_pubkey not in validator_pubkeys:
        return
    index = ValidatorIndex(validator_pubkeys.index(request_pubkey))
    validator = state.validators[index]

    # Verify the execution address
    # [Modified in Izar]
    if validator.execution_address != withdrawal_request.source_address:
        return
    # Verify the validator is active
    if not is_active_validator(validator, get_current_epoch(state)):
        return
    # Verify exit has not been initiated
    if validator.exit_epoch != FAR_FUTURE_EPOCH:
        return
    # Verify the validator has been active long enough
    if get_current_epoch(state) < validator.activation_epoch + SHARD_COMMITTEE_PERIOD:
        return

    pending_balance_to_withdraw = get_pending_balance_to_withdraw(state, index)

    if is_full_exit_request:
        # Only exit validator if it has no pending withdrawals in the queue
        if pending_balance_to_withdraw == 0:
            initiate_validator_exit(state, index)
        return

    has_sufficient_effective_balance = validator.effective_balance >= MIN_ACTIVATION_BALANCE
    has_excess_balance = (
        state.balances[index] > MIN_ACTIVATION_BALANCE + pending_balance_to_withdraw
    )

    # [Modified in Izar]
    if has_sufficient_effective_balance and has_excess_balance:
        to_withdraw = min(
            state.balances[index] - MIN_ACTIVATION_BALANCE - pending_balance_to_withdraw, amount
        )
        exit_queue_epoch = compute_exit_epoch_and_update_churn(state, to_withdraw)
        withdrawable_epoch = exit_queue_epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY
        state.pending_partial_withdrawals.append(
            PendingPartialWithdrawal(
                validator_index=index,
                amount=to_withdraw,
                withdrawable_epoch=withdrawable_epoch,
            )
        )
```

##### Execution-layer consolidation requests

###### Modified `process_consolidation_request`

*[Modified in Izar:EIP8530]*

*Note*: Validators have no withdrawal credentials, so a request whose source and
target are equal no longer switches the validator to compounding credentials.

*Note*: A consolidation request is ignored if it would leave its target more
than `EFFECTIVE_BALANCE_INCREMENT` above its sweep threshold, an excess that the
sweep would withdraw at once.

```python
def process_consolidation_request(
    state: BeaconState, consolidation_request: ConsolidationRequest
) -> None:
    # [New in Izar:EIP8530]
    if is_legacy_pubkey(consolidation_request.source_pubkey):
        return
    if is_legacy_pubkey(consolidation_request.target_pubkey):
        return

    # Verify that source != target, so a consolidation cannot be used as an exit
    if consolidation_request.source_pubkey == consolidation_request.target_pubkey:
        return
    # If the pending consolidations queue is full, consolidation requests are ignored
    if len(state.pending_consolidations) == PENDING_CONSOLIDATIONS_LIMIT:
        return
    # If there is too little available consolidation churn limit, consolidation requests are ignored
    if get_consolidation_churn_limit(state) <= MIN_ACTIVATION_BALANCE:
        return

    validator_pubkeys = [validator.pubkey for validator in state.validators]
    # Verify pubkeys exists
    # [Modified in Izar:EIP8530]
    request_source_pubkey = XMSSPubkey(consolidation_request.source_pubkey[8:])
    # [Modified in Izar:EIP8530]
    request_target_pubkey = XMSSPubkey(consolidation_request.target_pubkey[8:])
    if request_source_pubkey not in validator_pubkeys:
        return
    if request_target_pubkey not in validator_pubkeys:
        return
    source_index = ValidatorIndex(validator_pubkeys.index(request_source_pubkey))
    target_index = ValidatorIndex(validator_pubkeys.index(request_target_pubkey))
    source_validator = state.validators[source_index]
    target_validator = state.validators[target_index]

    # Verify the source execution address
    # [Modified in Izar]
    if source_validator.execution_address != consolidation_request.source_address:
        return

    # [New in Izar]
    consolidated_balance = state.balances[source_index] + state.balances[target_index]
    if consolidated_balance > target_validator.sweep_threshold + EFFECTIVE_BALANCE_INCREMENT:
        return

    # Verify the source and the target are active
    current_epoch = get_current_epoch(state)
    if not is_active_validator(source_validator, current_epoch):
        return
    if not is_active_validator(target_validator, current_epoch):
        return
    # Verify exits for source and target have not been initiated
    if source_validator.exit_epoch != FAR_FUTURE_EPOCH:
        return
    if target_validator.exit_epoch != FAR_FUTURE_EPOCH:
        return
    # Verify the source has been active long enough
    if current_epoch < source_validator.activation_epoch + SHARD_COMMITTEE_PERIOD:
        return
    # Verify the source has no pending withdrawals in the queue
    if get_pending_balance_to_withdraw(state, source_index) > 0:
        return

    initiate_validator_consolidation(state, source_index, target_index)
```

##### Validator preregistration requests

###### New `process_validator_preregistration_request`

*[New in Izar:EIP8205]*

```python
def process_validator_preregistration_request(
    state: BeaconState,
    request: ValidatorPreregistrationRequest,
) -> None:
    """
    Preregister ``request.pubkey`` with its withdrawal credentials and VRF
    root, unless the preregistrations are full or the key is already
    preregistered, a validator, or in a pending deposit.
    """
    if len(state.validator_preregistrations) >= PREREGISTRATIONS_LIMIT:
        return
    if get_validator_preregistration(state, request.pubkey) is not None:
        return
    if request.pubkey in [validator.pubkey for validator in state.validators]:
        return
    if is_pending_validator(state.pending_deposits, request.pubkey):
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

##### Builder preregistration requests

###### New `process_builder_preregistration_request`

*[New in Izar:EIP8205]*

```python
def process_builder_preregistration_request(
    state: BeaconState,
    request: BuilderPreregistrationRequest,
) -> None:
    """
    Preregister ``request.pubkey`` with its withdrawal credentials, unless the
    preregistrations are full or the key is already preregistered or a builder.
    """
    if len(state.builder_preregistrations) >= PREREGISTRATIONS_LIMIT:
        return
    if get_builder_preregistration(state, request.pubkey) is not None:
        return
    if request.pubkey in [builder.pubkey for builder in state.builders]:
        return

    state.builder_preregistrations.append(
        BuilderPreregistration(
            pubkey=request.pubkey,
            withdrawal_credentials=request.withdrawal_credentials,
            expiry_epoch=get_current_epoch(state) + PREREGISTRATION_EXPIRY_EPOCHS,
        )
    )
```

##### Voluntary exit requests

###### New `process_voluntary_exit_request`

*[New in Izar:EIP8531]*

```python
def process_voluntary_exit_request(state: BeaconState, request: VoluntaryExitRequest) -> None:
    """
    Initiate the exit of the validator with ``request.pubkey`` if it can exit.
    """
    validator_pubkeys = [validator.pubkey for validator in state.validators]
    if request.pubkey not in validator_pubkeys:
        return
    index = ValidatorIndex(validator_pubkeys.index(request.pubkey))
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

##### Set sweep threshold requests

###### New `process_set_sweep_threshold_request`

*[New in Izar:EIP8148]*

*Note*: Unlike in EIP-8148, any validator can set its threshold, which can be
raised to `MAX_EFFECTIVE_BALANCE_IZAR`, and a request names the validator by its
XMSS public key.

*Note*: A request is rejected if its threshold is below the validator's current
balance. This prevents validators from gaming the sweep cycle to bypass the
partial withdrawal queue and perform immediate withdrawals. To lower a
threshold, validators must first request a partial withdrawal, wait for
processing, then set the desired threshold.

```python
def process_set_sweep_threshold_request(
    state: BeaconState, request: SetSweepThresholdRequest
) -> None:
    validator_pubkeys = [validator.pubkey for validator in state.validators]
    if request.validator_pubkey not in validator_pubkeys:
        return

    index = ValidatorIndex(validator_pubkeys.index(request.validator_pubkey))
    validator = state.validators[index]

    if validator.execution_address != request.source_address:
        return
    if validator.exit_epoch != FAR_FUTURE_EPOCH:
        return
    if validator.sweep_threshold == request.threshold:
        return
    if request.threshold < state.balances[index]:
        return
    if request.threshold % EFFECTIVE_BALANCE_INCREMENT != 0:
        return
    if request.threshold < MIN_ACTIVATION_BALANCE:
        return
    if request.threshold > MAX_EFFECTIVE_BALANCE_IZAR:
        return

    validator.sweep_threshold = request.threshold
```

##### Deferred PQ registration requests

###### Modified `process_validator_pq_registration_request`

*[Modified in Izar:V-early]*

*Note*: Registrations stay open after the upgrade, but only as a record for a
later fork: a request never changes the key of a validator. Only a frozen
validator still holding the key derived from its BLS public key can register, so
the keys installed by the upgrade are never written. A request is the Heze
record, naming the validator by its BLS public key, and comes from the execution
address of the validator. A request for a consolidation is ignored, since
consolidations are deferred. The latest request of a validator replaces its
earlier one, as in Heze, and records its slot.

```python
def process_validator_pq_registration_request(
    state: BeaconState, request: ValidatorPQRegistrationRequest
) -> None:
    validator_pubkeys = [validator.pubkey for validator in state.validators]
    legacy_pubkey = compute_legacy_xmss_pubkey(request.validator_pubkey)
    if legacy_pubkey not in validator_pubkeys:
        return
    validator_index = ValidatorIndex(validator_pubkeys.index(legacy_pubkey))
    validator = state.validators[validator_index]

    # Verify the validator is frozen
    if not is_frozen_validator(validator):
        return

    # Verify the request comes from the validator's execution address
    if validator.execution_address == ExecutionAddress():
        return
    if validator.execution_address != request.source_address:
        return

    # Verify the request is not a consolidation
    if request.pq_data[:32] == Bytes32():
        return

    # Verify the PQ public key is not the key of a validator or registered by another
    if XMSSPubkey(request.pq_data[:40]) in validator_pubkeys:
        return
    for registration in state.validator_pq_registrations:
        if registration.validator_index == validator_index:
            continue
        if registration.pq_data[:40] == request.pq_data[:40]:
            return

    # Overwrite an existing registration for the validator
    for registration in state.validator_pq_registrations:
        if registration.validator_index == validator_index:
            registration.pq_data = request.pq_data
            registration.target_index = validator_index
            registration.sweep_threshold = request.sweep_threshold
            registration.slot = state.slot
            return

    state.validator_pq_registrations.append(
        ValidatorPQRegistration(
            validator_index=validator_index,
            pq_data=request.pq_data,
            target_index=validator_index,
            sweep_threshold=request.sweep_threshold,
            slot=state.slot,
        )
    )
```

#### Parent execution payload

##### Modified `apply_parent_execution_payload`

*[Modified in Izar:EIP8148:EIP8205:EIP8530:EIP8531]*

```python
def apply_parent_execution_payload(
    state: BeaconState,
    requests: ExecutionRequests,
) -> None:
    parent_bid = state.latest_execution_payload_bid
    parent_slot = state.latest_block_header.slot
    parent_epoch = compute_epoch_at_slot(parent_slot)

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
    # [Modified in Izar:V-early]
    # Removed `process_consolidation_request`, deferred to a later fork
    for_ops(requests.builder_deposits, process_builder_deposit_request)
    for_ops(requests.builder_exits, process_builder_exit_request)
    # [Modified in Izar:V-early]
    for_ops(requests.validator_pq_registrations, process_validator_pq_registration_request)
    # [Modified in Izar:EIP8530]
    # Removed `process_builder_pq_registration_request`
    # [New in Izar:EIP8205]
    for_ops(requests.validator_preregistrations, process_validator_preregistration_request)
    # [New in Izar:EIP8205]
    for_ops(requests.builder_preregistrations, process_builder_preregistration_request)
    # [New in Izar:EIP8531]
    for_ops(requests.voluntary_exits, process_voluntary_exit_request)
    # [Modified in Izar:V-early]
    # Removed `process_set_sweep_threshold_request`, deferred to a later fork

    # Update parent payload availability and latest block hash
    state.execution_payload_availability[parent_slot % SLOTS_PER_HISTORICAL_ROOT] = Boolean(True)
    state.latest_block_hash = parent_bid.block_hash
```

##### Modified `process_parent_execution_payload`

*[Modified in Izar:EIP8148:EIP8205:EIP8530:EIP8531]*

*Note*: The bid of a full parent from before the fork commits to the Heze
`ExecutionRequests`, so the parent's execution requests are checked against that
type.

```python
def process_parent_execution_payload(state: BeaconState, block: BeaconBlock) -> None:
    bid = block.body.signed_execution_payload_bid.message
    parent_bid = state.latest_execution_payload_bid
    requests = block.body.parent_execution_requests

    if bid.parent_block_hash != parent_bid.block_hash:
        # Parent was EMPTY -- no execution requests expected
        assert requests == ExecutionRequests.empty()
        return

    # [Modified in Izar:EIP8530]
    if compute_epoch_at_slot(parent_bid.slot) < IZAR_FORK_EPOCH:
        # Parent was FULL before the fork -- its bid commits to the Heze type
        # [New in Izar:EIP8205]
        assert len(requests.validator_preregistrations) == 0
        assert len(requests.builder_preregistrations) == 0
        # [New in Izar:EIP8531]
        assert len(requests.voluntary_exits) == 0
        # [New in Izar:EIP8148]
        assert len(requests.sweep_thresholds) == 0
        # [Modified in Izar:EIP8530]
        requests_root = compute_pre_fork_execution_requests_root(requests)
    else:
        requests_root = hash_tree_root(requests)

    # Parent was FULL -- verify the bid commitment and apply the payload
    assert requests_root == parent_bid.execution_requests_root
    apply_parent_execution_payload(state, requests)
```
