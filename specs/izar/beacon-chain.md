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
  - [New `VRFRoots`](#new-vrfroots)
  - [New `AttestingSetIndices`](#new-attestingsetindices)
  - [New `AttestingSets`](#new-attestingsets)
  - [New `VoluntaryExitRequests`](#new-voluntaryexitrequests)
- [Constants](#constants)
  - [XMSS](#xmss)
  - [VRF](#vrf)
  - [Deposits](#deposits)
  - [Legacy domains](#legacy-domains)
  - [Domains](#domains)
  - [Execution-layer triggered requests](#execution-layer-triggered-requests)
- [Presets](#presets)
  - [Misc](#misc)
  - [Execution](#execution)
  - [Max operations per block](#max-operations-per-block)
- [Configs](#configs)
  - [Live validators](#live-validators)
  - [Attesting set](#attesting-set)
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
    - [`WithdrawalRequest`](#withdrawalrequest)
  - [New containers](#new-containers)
    - [`AttestingSet`](#attestingset)
    - [`ValidatorPreregistrationRequest`](#validatorpreregistrationrequest)
    - [`ValidatorPreregistration`](#validatorpreregistration)
    - [`BuilderPreregistrationRequest`](#builderpreregistrationrequest)
    - [`BuilderPreregistration`](#builderpreregistration)
    - [`VoluntaryExitRequest`](#voluntaryexitrequest)
- [Helpers](#helpers)
  - [Crypto](#crypto)
    - [New `shake256`](#new-shake256)
    - [New `xmss_sign`](#new-xmss_sign)
    - [New `xmss_verify`](#new-xmss_verify)
  - [Misc](#misc-1)
    - [Modified `compute_signing_root`](#modified-compute_signing_root)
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
    - [New `get_validator_xmss_pubkey`](#new-get_validator_xmss_pubkey)
    - [New `get_validator_execution_address`](#new-get_validator_execution_address)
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
    - [New `get_attesting_set`](#new-get_attesting_set)
    - [Modified `get_active_validator_indices`](#modified-get_active_validator_indices)
    - [Modified `get_eligible_validator_indices`](#modified-get_eligible_validator_indices)
    - [New `get_attesting_candidates`](#new-get_attesting_candidates)
    - [New `get_total_active_stake`](#new-get_total_active_stake)
    - [New `get_total_core_balance`](#new-get_total_core_balance)
    - [New `get_core_target_balance`](#new-get_core_target_balance)
    - [Modified `get_beacon_proposer_indices`](#modified-get_beacon_proposer_indices)
    - [New `get_core_entry_churn_limit`](#new-get_core_entry_churn_limit)
    - [New `get_core_rank`](#new-get_core_rank)
    - [New `get_orbit_attestation_signature_count`](#new-get_orbit_attestation_signature_count)
    - [Modified `get_base_reward_per_increment`](#modified-get_base_reward_per_increment)
    - [New `get_attester_base_reward`](#new-get_attester_base_reward)
  - [Beacon state mutators](#beacon-state-mutators)
    - [Modified `initiate_validator_exit`](#modified-initiate_validator_exit)
    - [Modified `initiate_validator_consolidation`](#modified-initiate_validator_consolidation)
    - [Modified `initiate_builder_exit`](#modified-initiate_builder_exit)
    - [New `remove_validator_preregistration`](#new-remove_validator_preregistration)
    - [New `remove_builder_preregistration`](#new-remove_builder_preregistration)
    - [New `compute_core_indices_and_update_churn`](#new-compute_core_indices_and_update_churn)
    - [New `compute_orbit_indices`](#new-compute_orbit_indices)
- [Beacon chain state transition function](#beacon-chain-state-transition-function)
  - [Modified `verify_block_signature`](#modified-verify_block_signature)
  - [Epoch processing](#epoch-processing)
    - [Modified `process_epoch`](#modified-process_epoch)
    - [Modified `process_justification_and_finalization`](#modified-process_justification_and_finalization)
    - [Modified `get_flag_index_deltas`](#modified-get_flag_index_deltas)
    - [New `process_pq_registrations`](#new-process_pq_registrations)
    - [New `process_attesting_set_update`](#new-process_attesting_set_update)
    - [Pending deposits](#pending-deposits)
    - [Modified `process_inactivity_updates`](#modified-process_inactivity_updates)
    - [Modified `process_rewards_and_penalties`](#modified-process_rewards_and_penalties)
    - [Modified `process_slashings`](#modified-process_slashings)
    - [New `process_preregistration_expiry`](#new-process_preregistration_expiry)
    - [Modified `apply_pending_deposit`](#modified-apply_pending_deposit)
    - [Modified `process_pending_deposits`](#modified-process_pending_deposits)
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
      - [Modified `process_attestation`](#modified-process_attestation)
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
      - [Deferred PQ registration requests](#deferred-pq-registration-requests)
        - [Modified `process_validator_pq_registration_request`](#modified-process_validator_pq_registration_request)
    - [Parent execution payload](#parent-execution-payload)
      - [Modified `apply_parent_execution_payload`](#modified-apply_parent_execution_payload)
      - [Modified `process_parent_execution_payload`](#modified-process_parent_execution_payload)

<!-- mdformat-toc end -->

## Introduction

Izar is a consensus-layer upgrade containing a number of features. Including:

- [EIP-8205](https://github.com/ethereum/EIPs/blob/26eb9245919439fad389fc6802a34f9589aa1929/EIPS/eip-8205.md):
  Withdrawal credentials preregistration
- [EIP-8390](https://github.com/ethereum/EIPs/blob/432053151fc6498519e0f118b38bac4f07b6b5ae/EIPS/eip-8390.md):
  Remove the Sync Committee
- [EIP-8530](https://github.com/ethereum/EIPs/blob/94433ac718cc93de3a0cc1ce674c019ccd4d1d5f/EIPS/eip-8530.md):
  Post-Quantum Consensus Signatures
- [EIP-8531](https://github.com/frisitano/EIPs/blob/caebdb20acad081f068a882f6b834838aa5fe421/EIPS/eip-8531.md):
  EL-Triggered Validator Voluntary Exits
- [EIP-8558](https://github.com/ethereum/EIPs/blob/92808c5065daa5690cd46c1e6973bd30e8ae6be2/EIPS/eip-8558.md):
  Post-Quantum Orbit Consensus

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

### New `VRFRoots`

*[New in Izar:phase0-validator]*

```python
class VRFRoots(ProgressiveList[VRFRoot]):
    """
    Each validator's VRF root.
    """

    LIMIT = VALIDATOR_REGISTRY_LIMIT
```

### New `AttestingSetIndices`

*[New in Izar:EIP8558]*

```python
class AttestingSetIndices(ProgressiveList[ValidatorIndex]):
    """
    Validator indices of a core or an orbit.
    """

    LIMIT = ATTESTING_SET_LIMIT
```

### New `AttestingSets`

*[New in Izar:EIP8558]*

```python
class AttestingSets(Vector[AttestingSet]):
    """
    The attesting sets of the previous, current and next epochs, indexed by
    epoch modulo ``ATTESTING_SET_EPOCHS``.
    """

    LENGTH = ATTESTING_SET_EPOCHS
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

### Domains

*[New in Izar:EIP8558]*

| Name           | Value                      |
| -------------- | -------------------------- |
| `DOMAIN_ORBIT` | `DomainType("0x12000000")` |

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

## Presets

### Misc

*[New in Izar]*

| Name            | Value                 |
| --------------- | --------------------- |
| `PTC_SIZE_IZAR` | `Uint64(2**5)` (= 32) |

*[New in Izar:EIP8558]*

| Name                   | Value                      |
| ---------------------- | -------------------------- |
| `ATTESTING_SET_EPOCHS` | `Uint64(3)`                |
| `ATTESTING_SET_LIMIT`  | `Uint64(2**14)` (= 16,384) |

*Note*: `CORE_SIZE + ORBIT_SIZE` must not exceed `ATTESTING_SET_LIMIT`.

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

### Max operations per block

*[New in Izar:EIP8558]*

| Name                                         | Value                     |
| -------------------------------------------- | ------------------------- |
| `MAX_ATTESTATION_SIGNATURES_PER_BLOCK`       | `Uint64(2**10)` (= 1,024) |
| `MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK` | `Uint64(2**7)` (= 128)    |
| `MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK` | `Uint64(2**6)` (= 64)     |

*Note*: `MAX_ATTESTATION_SIGNATURES_PER_BLOCK` counts the signatures of
attestations and attester slashings, and attester slashings take at most
`MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK` of them. With every validator of
the attesting set voting once per epoch, a block fits two slots of votes beside
its attester slashings while `2 * (CORE_SIZE + ORBIT_SIZE) // SLOTS_PER_EPOCH`
is at most
`MAX_ATTESTATION_SIGNATURES_PER_BLOCK - MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK`.

*Note*: `MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK` bounds the signatures of
orbit validators in the attestations of a block, so that after missed slots the
rest is left to the core, whose votes count toward justification. It is two
slots of orbit votes, `2 * ORBIT_SIZE // SLOTS_PER_EPOCH`, as the block budget
is two slots of all votes.

## Configs

### Live validators

*[New in Izar:V-early]*

| Name                    | Value                                       |
| ----------------------- | ------------------------------------------- |
| `LIVE_SET_CUTOFF_EPOCH` | `Epoch(18446744073709551615)` **TBD**       |
| `REENTRY_CHURN_LIMIT`   | `Gwei(2**11 * 10**9)` (= 2,048,000,000,000) |

*Note*: The upgrade makes every validator with a counted registration live and
freezes every other validator. A frozen validator keeps its balance and has no
duties until its finalized registration binds it to its XMSS key, see
`process_pq_registrations`, or a later fork lets it exit.

*Note*: `LIVE_SET_CUTOFF_EPOCH` seals the registrations that make a validator
live at the upgrade, and so the candidates for the first core, before the
upgrade epoch is announced. Later registrations make their validators live after
the upgrade, and these enter the core only within its entry churn.

*Note*: `REENTRY_CHURN_LIMIT` is the effective balance of frozen validators that
`process_pq_registrations` makes live per epoch, 460,800 ETH a day. It is
provisional. It must be at least `MAX_EFFECTIVE_BALANCE_ELECTRA`, so that any
validator can re-enter in an epoch. It paces who becomes an attesting candidate,
not the core: core entry and exits keep their own churn, and only the core's
votes count for justification and fork choice.

### Attesting set

*[New in Izar:EIP8558]*

| Name         | Value                           |
| ------------ | ------------------------------- |
| `CORE_SIZE`  | `Uint64(13 * 2**10)` (= 13,312) |
| `ORBIT_SIZE` | `Uint64(2**10)` (= 1,024)       |

*Note*: Every live validator is an attesting candidate: it proposes, and it is
drawn into the orbit when it is outside the core. Only the core's votes count
for justification and fork choice. `CORE_SIZE + ORBIT_SIZE` is the earlier
live-validator limit,
`(MAX_ATTESTATION_SIGNATURES_PER_BLOCK - MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK) * SLOTS_PER_EPOCH // 2`
(= 14,336), so a block still carries two slots of votes beside a full load of
attester slashings.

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
    ACTIVE_FIELDS = active_fields(width=54, gaps=(8, 9, 10, 22, 23, 28, 47))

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
    # [New in Izar:phase0-validator]
    vrf_roots: VRFRoots
    # [New in Izar:V-early]
    upgrade_total_active_balance: Gwei
    # [New in Izar:EIP8558]
    attesting_sets: AttestingSets
    # [New in Izar:EIP8558]
    core_entry_balance: Gwei
```

*Note*: `upgrade_total_active_balance` is the Heze total active balance at the
upgrade, against which validators slashed before the upgrade are charged.

*Note*: `Validator` keeps its phase0 layout. A validator that signs with XMSS
holds `XMSS_DEPOSIT_PREFIX` followed by its XMSS public key in `pubkey`, the
form that deposit and withdrawal requests name it by, and its VRF root in
`vrf_roots` at its index. Every other validator keeps its BLS public key and its
withdrawal credentials, including `0x00` ones.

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

*[Modified in Izar:EIP8205:EIP8531]*

*Note*: The PQ registration request lists are kept but no longer processed. They
let the first block after the upgrade carry the requests of a full parent from
before it, and are empty for every later parent, since the execution layer no
longer produces them.

```python
class ExecutionRequests(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=10)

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

#### `AttestingSet`

*[New in Izar:EIP8558]*

*Note*: `core` is in core rank order, best first, as of the last update that
ranked it. `orbit` is sorted by validator index. `orbit_candidate_count` is the
number of candidates the orbit was drawn from.

```python
class AttestingSet(Container):
    epoch: Epoch
    core: AttestingSetIndices
    orbit: AttestingSetIndices
    orbit_candidate_count: Uint64
```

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

#### `VoluntaryExitRequest`

*[New in Izar:EIP8531]*

```python
class VoluntaryExitRequest(Container):
    pubkey: XMSSPubkey
```

## Helpers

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
    # [Modified in Izar:phase0-validator]
    return value == state.vrf_roots[validator_index]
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
        if not xmss_verify(
            get_validator_xmss_pubkey(state.validators[index]), signing_root, signature
        ):
            return False
    return True
```

#### New `get_validator_xmss_pubkey`

*[New in Izar:phase0-validator]*

```python
def get_validator_xmss_pubkey(validator: Validator) -> XMSSPubkey:
    """
    Return the XMSS public key of ``validator``: the key in its ``pubkey``, or,
    while it holds a BLS public key, the key derived from it, which no one can
    sign with.
    """
    if is_legacy_pubkey(validator.pubkey):
        return compute_legacy_xmss_pubkey(validator.pubkey)
    return XMSSPubkey(validator.pubkey[8:])
```

#### New `get_validator_execution_address`

*[New in Izar:phase0-validator]*

```python
def get_validator_execution_address(validator: Validator) -> ExecutionAddress:
    """
    Return the execution address of the withdrawal credentials of
    ``validator``, or the zero address for ``0x00`` credentials.
    """
    if has_execution_withdrawal_credential(validator):
        return ExecutionAddress(validator.withdrawal_credentials[12:])
    return ExecutionAddress()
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
        and get_validator_execution_address(validator) != ExecutionAddress()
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
    has_max_effective_balance = validator.effective_balance == get_max_effective_balance(validator)
    # [Modified in Izar]
    has_excess_balance = balance > get_max_effective_balance(validator)
    # [Modified in Izar]
    return (
        has_max_effective_balance
        and has_excess_balance
        # [New in Izar:V-early]
        and not is_frozen_validator(validator)
        # [New in Izar:V-early]
        and get_validator_execution_address(validator) != ExecutionAddress()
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

#### New `get_attesting_set`

*[New in Izar:EIP8558]*

```python
def get_attesting_set(state: BeaconState, epoch: Epoch) -> AttestingSet:
    """
    Return the attesting set of ``epoch``.
    """
    attesting_set = state.attesting_sets[epoch % ATTESTING_SET_EPOCHS]
    assert attesting_set.epoch == epoch
    return attesting_set
```

#### Modified `get_active_validator_indices`

*[Modified in Izar:EIP8558]*

*Note*: Committees, and the stake totals that `get_total_active_balance` gives,
are drawn from the attesting set. `get_total_active_stake` gives the stake of
all active validators.

```python
def get_active_validator_indices(state: BeaconState, epoch: Epoch) -> Sequence[ValidatorIndex]:
    """
    Return the attesting set (core and orbit) of ``epoch``.
    """
    # [Modified in Izar:EIP8558]
    attesting_set = get_attesting_set(state, epoch)
    return sorted(list(attesting_set.core) + list(attesting_set.orbit))
```

#### Modified `get_eligible_validator_indices`

*[Modified in Izar:EIP8558]*

```python
def get_eligible_validator_indices(state: BeaconState) -> Sequence[ValidatorIndex]:
    previous_epoch = get_previous_epoch(state)
    # [New in Izar:EIP8558]
    attesting_indices = set(get_active_validator_indices(state, previous_epoch))
    return [
        ValidatorIndex(index)
        for index, validator in enumerate(state.validators)
        # [Modified in Izar:EIP8558]
        if index in attesting_indices
        or (validator.slashed and previous_epoch + 1 < validator.withdrawable_epoch)
    ]
```

#### New `get_attesting_candidates`

*[New in Izar:EIP8558]*

*Note*: The candidates are the live validators: a frozen validator's exit epoch
is the upgrade epoch, so it is not active after the upgrade.

```python
def get_attesting_candidates(state: BeaconState, epoch: Epoch) -> Sequence[ValidatorIndex]:
    """
    Return the validators that can be in the attesting set at ``epoch``.
    """
    return [
        ValidatorIndex(index)
        for index, validator in enumerate(state.validators)
        if is_active_validator(validator, epoch) and not validator.slashed
    ]
```

#### New `get_total_active_stake`

*[New in Izar:EIP8558]*

```python
def get_total_active_stake(state: BeaconState) -> Gwei:
    """
    Return the combined effective balance of all active validators, including
    those outside the attesting set.
    """
    epoch = get_current_epoch(state)
    return get_total_balance(
        state,
        {
            ValidatorIndex(index)
            for index, validator in enumerate(state.validators)
            if is_active_validator(validator, epoch)
        },
    )
```

#### New `get_total_core_balance`

*[New in Izar:EIP8558]*

```python
def get_total_core_balance(state: BeaconState) -> Gwei:
    """
    Return the combined effective balance of the core of the current epoch.
    """
    return get_total_balance(state, set(get_attesting_set(state, get_current_epoch(state)).core))
```

#### New `get_core_target_balance`

*[New in Izar:EIP8558]*

```python
def get_core_target_balance(state: BeaconState, epoch: Epoch) -> Gwei:
    """
    Return the combined effective balance of the core of ``epoch`` that voted
    for the target.
    """
    participants = get_unslashed_participating_indices(state, TIMELY_TARGET_FLAG_INDEX, epoch)
    core_participants = participants.intersection(get_attesting_set(state, epoch).core)
    return get_total_balance(state, core_participants)
```

#### Modified `get_beacon_proposer_indices`

*[Modified in Izar:EIP8558]*

*Note*: Proposers are drawn from all attesting candidates, not only the
attesting set.

```python
def get_beacon_proposer_indices(state: BeaconState, epoch: Epoch) -> ProposerIndices:
    """
    Return the proposer indices for the given ``epoch``.
    """
    # [Modified in Izar:EIP8558]
    indices = get_attesting_candidates(state, epoch)
    seed = get_seed(state, epoch, DOMAIN_BEACON_PROPOSER)
    return compute_proposer_indices(state, epoch, seed, indices)
```

#### New `get_core_entry_churn_limit`

*[New in Izar:EIP8558]*

*Note*: The limit is in units of quorum drift: an entrant's effective balance
counts once and a displaced core validator's twice. See
`compute_core_indices_and_update_churn` for the full entry budget.

```python
def get_core_entry_churn_limit(state: BeaconState) -> Gwei:
    """
    Return the per-epoch churn limit for core entry.
    """
    return get_exit_churn_limit(state)
```

#### New `get_core_rank`

*[New in Izar:EIP8558]*

*Note*: Ties in effective balance are broken by a per-epoch hash so tied
validators rotate through the core. The maximum effective balance stays
`MAX_EFFECTIVE_BALANCE_ELECTRA`.

```python
def get_core_rank(
    state: BeaconState,
    epoch: Epoch,
    index: ValidatorIndex,
) -> tuple[Gwei, Uint64, ValidatorIndex]:
    """
    Return the rank of validator ``index`` for the core of ``epoch``, lowest
    first.
    """
    seed = get_seed(state, epoch, DOMAIN_ORBIT)
    return (
        Gwei(MAX_EFFECTIVE_BALANCE_ELECTRA - state.validators[index].effective_balance),
        bytes_to_uint64(sha256(seed + uint_to_bytes(index))[0:8]),
        index,
    )
```

#### New `get_orbit_attestation_signature_count`

*[New in Izar:EIP8558]*

```python
def get_orbit_attestation_signature_count(state: BeaconState, body: BeaconBlockBody) -> Uint64:
    """
    Return the number of signatures of orbit validators that the attestations
    of ``body`` carry.
    """
    count = 0
    for attestation in body.attestations:
        orbit = set(get_attesting_set(state, attestation.data.target.epoch).orbit)
        count += len(get_attesting_indices(state, attestation).intersection(orbit))
    return Uint64(count)
```

#### Modified `get_base_reward_per_increment`

*[Modified in Izar:EIP8558]*

*Note*: The base reward is computed from the stake of all live validators, not
only the attesting set.

```python
def get_base_reward_per_increment(state: BeaconState) -> Gwei:
    return Gwei(
        EFFECTIVE_BALANCE_INCREMENT
        * BASE_REWARD_FACTOR
        # [Modified in Izar:EIP8558]
        // integer_squareroot(get_total_active_stake(state))
    )
```

#### New `get_attester_base_reward`

*[New in Izar:EIP8558]*

*Note*: The proposer reward for an orbit validator's attestation is scaled as
that validator's flag rewards are, see `get_flag_index_deltas`.

```python
def get_attester_base_reward(state: BeaconState, index: ValidatorIndex, epoch: Epoch) -> Gwei:
    """
    Return the base reward of the validator at ``index`` for attesting at
    ``epoch``, multiplied for a validator of the orbit as its flag rewards are.
    """
    base_reward = get_base_reward(state, index)
    attesting_set = get_attesting_set(state, epoch)
    if index not in attesting_set.orbit:
        return base_reward
    return Gwei(base_reward * attesting_set.orbit_candidate_count // len(attesting_set.orbit))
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

#### New `compute_core_indices_and_update_churn`

*[New in Izar:EIP8558]*

*Note*: Core validators stay in the core while active, slashed ones until their
exit epoch, as active validators do, so a departure frees a seat but adds no
entry budget. A displacement costs twice the displaced validator's effective
balance on top of the entrant's, since a leaving validator moves the quorum
twice as much as an entering one. The carried budget stays below
`3 * MAX_EFFECTIVE_BALANCE_ELECTRA`.

```python
def compute_core_indices_and_update_churn(
    state: BeaconState,
    epoch: Epoch,
) -> Sequence[ValidatorIndex]:
    """
    Update ``state.core_entry_balance`` and return the core of ``epoch``.
    """
    previous_core = get_attesting_set(state, Epoch(epoch - 1)).core
    # Core validators stay while active, slashed ones until their exit epoch
    core = {index for index in previous_core if is_active_validator(state.validators[index], epoch)}
    # During an inactivity leak no validator enters a non-empty core
    if is_in_inactivity_leak(state) and len(core) > 0:
        return [index for index in previous_core if index in core]
    budget = state.core_entry_balance + get_core_entry_churn_limit(state)

    # The target core is the top of the core and the non-exiting candidates
    candidates = get_attesting_candidates(state, epoch)
    eligible = core.union(
        index for index in candidates if state.validators[index].exit_epoch == FAR_FUTURE_EPOCH
    )
    target = sorted(eligible, key=lambda index: get_core_rank(state, epoch, index))[:CORE_SIZE]
    # Target validators outside the core enter in rank order while the budget lasts
    entrants = [index for index in target if index not in core]
    staying = sorted(core, key=lambda index: get_core_rank(state, epoch, index))
    admitted: list[ValidatorIndex] = []
    for index in entrants:
        # Each entrant takes a free seat or displaces the lowest-ranked core
        # validator, which counts twice
        cost = state.validators[index].effective_balance
        displaces = len(staying) + len(admitted) >= CORE_SIZE
        if displaces:
            cost += 2 * state.validators[staying[-1]].effective_balance
        if cost > budget:
            break
        if displaces:
            staying.pop()
        admitted.append(index)
        budget -= cost
    # The leftover budget is kept only while an entrant waits
    state.core_entry_balance = budget if len(admitted) < len(entrants) else Gwei(0)
    return sorted(staying + admitted, key=lambda index: get_core_rank(state, epoch, index))
```

#### New `compute_orbit_indices`

*[New in Izar:EIP8558]*

```python
def compute_orbit_indices(
    state: BeaconState,
    epoch: Epoch,
    orbit_candidates: Sequence[ValidatorIndex],
) -> Sequence[ValidatorIndex]:
    """
    Return ``ORBIT_SIZE`` validators of ``orbit_candidates``, the candidates
    outside the core, drawn uniformly without replacement, in the order of
    their indices.
    """
    seed = get_seed(state, epoch, DOMAIN_ORBIT)
    total = Uint64(len(orbit_candidates))
    orbit = []
    for i in range(min(ORBIT_SIZE, total)):
        orbit.append(orbit_candidates[compute_shuffled_index(Uint64(i), total, seed)])
    return sorted(orbit)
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
    return xmss_verify(get_validator_xmss_pubkey(proposer), signing_root, signed_block.signature)
```

### Epoch processing

#### Modified `process_epoch`

*[Modified in Izar:EIP8205:EIP8390:EIP8558:V-early]*

*Note*: `process_attesting_set_update` runs after
`process_effective_balance_updates` and before `process_ptc_window`, which reads
the committees of the epoch after next.

```python
def process_epoch(state: BeaconState) -> None:
    process_justification_and_finalization(state)
    process_inactivity_updates(state)
    process_rewards_and_penalties(state)
    process_registry_updates(state)
    # [New in Izar:V-early]
    process_pq_registrations(state)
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
    # [New in Izar:EIP8558]
    process_attesting_set_update(state)
    process_ptc_window(state)
    # [New in Izar:EIP8205]
    process_preregistration_expiry(state)
```

#### Modified `process_justification_and_finalization`

*[Modified in Izar:EIP8558]*

*Note*: Only target votes of the core count, against the stake of the current
epoch's core. The first two epochs are still skipped, since the initial
checkpoints have a `0x00` stub for `root`.

```python
def process_justification_and_finalization(state: BeaconState) -> None:
    if get_current_epoch(state) <= GENESIS_EPOCH + 1:
        return
    weigh_justification_and_finalization(
        state,
        get_total_core_balance(state),
        get_core_target_balance(state, get_previous_epoch(state)),
        get_core_target_balance(state, get_current_epoch(state)),
    )
```

#### Modified `get_flag_index_deltas`

*[Modified in Izar:EIP8558]*

*Note*: Participation in the previous epoch is weighed against the stake of the
previous epoch's attesting set. The rewards and penalties of an orbit validator
are multiplied by `orbit_candidate_count` over the orbit size, so that a live
validator outside the core earns in expectation what a core validator does;
inactivity penalties are not multiplied.

```python
def get_flag_index_deltas(
    state: BeaconState,
    flag_index: int,
) -> tuple[Sequence[Gwei], Sequence[Gwei]]:
    """
    Return the deltas for a given ``flag_index`` by scanning through the
    participation flags.
    """
    rewards = [Gwei(0)] * len(state.validators)
    penalties = [Gwei(0)] * len(state.validators)
    previous_epoch = get_previous_epoch(state)
    unslashed_participating_indices = get_unslashed_participating_indices(
        state, flag_index, previous_epoch
    )
    weight = PARTICIPATION_FLAG_WEIGHTS[flag_index]
    unslashed_participating_balance = get_total_balance(state, unslashed_participating_indices)
    unslashed_participating_increments = (
        unslashed_participating_balance // EFFECTIVE_BALANCE_INCREMENT
    )
    # [Modified in Izar:EIP8558]
    previous_attesting_balance = get_total_balance(
        state, set(get_active_validator_indices(state, previous_epoch))
    )
    active_increments = previous_attesting_balance // EFFECTIVE_BALANCE_INCREMENT
    for index in get_eligible_validator_indices(state):
        base_reward = get_base_reward(state, index)
        if index in unslashed_participating_indices:
            if not is_in_inactivity_leak(state):
                reward_numerator = base_reward * weight * unslashed_participating_increments
                rewards[index] += reward_numerator // (active_increments * WEIGHT_DENOMINATOR)
        elif flag_index != TIMELY_HEAD_FLAG_INDEX:
            penalties[index] += base_reward * weight // WEIGHT_DENOMINATOR
    # [New in Izar:EIP8558]
    attesting_set = get_attesting_set(state, previous_epoch)
    orbit = attesting_set.orbit
    count = attesting_set.orbit_candidate_count
    for index in orbit:
        rewards[index] = Gwei(rewards[index] * count // len(orbit))
        penalties[index] = Gwei(penalties[index] * count // len(orbit))
    return rewards, penalties
```

#### New `process_pq_registrations`

*[New in Izar:V-early]*

*Note*: A frozen validator whose registration for itself is finalized becomes
live: its `pubkey` becomes `XMSS_DEPOSIT_PREFIX` followed by its registered XMSS
public key, its VRF root the registered one, and it is active from the epoch
that `compute_activation_exit_epoch` gives, like a validator activated by
`process_registry_updates`. From then it is an attesting candidate: it proposes,
it is drawn into the orbit, and it enters the core within the core's entry
churn, see `compute_core_indices_and_update_churn`. Becoming live changes no
vote that justification or fork choice counts, so its pace,
`REENTRY_CHURN_LIMIT`, is separate from and larger than the activation churn.

*Note*: A registration counts once finalized, as at the upgrade, so branches
that agree on finality bind each validator to the same key. A validator stays
frozen until then, so it can still write a new registration or request a full
exit, after which it is no longer frozen and is skipped. A validator that never
reached the activation balance is skipped too. A key that is the `pubkey` of a
validator, or derived from the BLS public key of one, is skipped, since deposits
for a frozen validator name its derived key. Pending deposits that name the
bound validator's derived key are renamed to its new `pubkey`. A later deposit
naming its BLS public key names an unknown key, as for every live validator.
Once live, the validator exits through the exit queue like any live validator,
no longer outside the churn as a frozen validator does.

*Note*: The registrations are visited in order, and validators are bound while
their effective balances fit in `REENTRY_CHURN_LIMIT` for the epoch; the rest
wait, in order, for the next epoch. An unused budget is not carried over. The
registrations stay in `validator_pq_registrations`, as the targets that
consolidation registrations name.

```python
def process_pq_registrations(state: BeaconState) -> None:
    validator_pubkeys = [validator.pubkey for validator in state.validators]
    legacy_pubkeys = {
        compute_legacy_xmss_pubkey(pubkey)
        for pubkey in validator_pubkeys
        if is_legacy_pubkey(pubkey)
    }
    finalized_slot = compute_start_slot_at_epoch(state.finalized_checkpoint.epoch)
    reentry_balance = REENTRY_CHURN_LIMIT
    renamed_deposit_pubkeys: dict[Bytes48, Bytes48] = {}
    for registration in state.validator_pq_registrations:
        index = registration.validator_index
        validator = state.validators[index]
        # Only finalized registrations of frozen validators for themselves
        if registration.target_index != index:
            continue
        if registration.slot > finalized_slot:
            continue
        if not is_frozen_validator(validator):
            continue
        if validator.activation_eligibility_epoch == FAR_FUTURE_EPOCH:
            continue
        xmss_pubkey = XMSSPubkey(registration.pq_data[:40])
        pubkey = Bytes48(XMSS_DEPOSIT_PREFIX + xmss_pubkey)
        if pubkey in validator_pubkeys or xmss_pubkey in legacy_pubkeys:
            continue
        # The rest wait for the next epoch once the budget is spent
        if validator.effective_balance > reentry_balance:
            break
        reentry_balance -= validator.effective_balance

        # Pending deposits for the validator name the key derived from its BLS public key
        deposit_pubkey = Bytes48(XMSS_DEPOSIT_PREFIX + compute_legacy_xmss_pubkey(validator.pubkey))
        renamed_deposit_pubkeys[deposit_pubkey] = pubkey
        validator.pubkey = pubkey
        validator_pubkeys[index] = pubkey
        state.vrf_roots[index] = VRFRoot(registration.pq_data[40:])
        validator.activation_epoch = compute_activation_exit_epoch(get_current_epoch(state))
        validator.exit_epoch = FAR_FUTURE_EPOCH

    if len(renamed_deposit_pubkeys) > 0:
        for deposit in state.pending_deposits:
            if deposit.pubkey in renamed_deposit_pubkeys:
                deposit.pubkey = renamed_deposit_pubkeys[deposit.pubkey]
```

#### New `process_attesting_set_update`

*[New in Izar:EIP8558]*

```python
def process_attesting_set_update(state: BeaconState) -> None:
    """
    Fix the attesting set of the epoch after next.
    """
    epoch = Epoch(get_current_epoch(state) + MIN_SEED_LOOKAHEAD + 1)
    core = compute_core_indices_and_update_churn(state, epoch)
    core_indices = set(core)
    orbit_candidates = [
        index for index in get_attesting_candidates(state, epoch) if index not in core_indices
    ]
    state.attesting_sets[epoch % ATTESTING_SET_EPOCHS] = AttestingSet(
        epoch=epoch,
        core=AttestingSetIndices(data=core),
        orbit=AttestingSetIndices(data=compute_orbit_indices(state, epoch, orbit_candidates)),
        orbit_candidate_count=Uint64(len(orbit_candidates)),
    )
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
    validator_pubkeys = [get_validator_xmss_pubkey(validator) for validator in state.validators]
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
        validator_pubkeys = [
            get_validator_xmss_pubkey(validator) for validator in state.validators
        ]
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
                    address=get_validator_execution_address(validator),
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
                    address=get_validator_execution_address(validator),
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
                    address=get_validator_execution_address(validator),
                    # [Modified in Izar]
                    amount=balance - get_max_effective_balance(validator),
                )
            )
            withdrawal_index += 1

        validator_index = (validator_index + 1) % len(state.validators)
        processed_count += 1

    return withdrawals, withdrawal_index, processed_count
```

#### Execution payload

##### Modified `get_execution_requests_list`

*[Modified in Izar:EIP8205:EIP8531]*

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
        pubkey = get_validator_xmss_pubkey(state.validators[validator_index])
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

*[Modified in Izar:EIP8530:EIP8531:EIP8558]*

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
    # [New in Izar:EIP8558]
    orbit_signature_count = get_orbit_attestation_signature_count(state, body)
    assert orbit_signature_count <= MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK
    # [Modified in Izar:EIP8531]
    # Removed `process_voluntary_exit`
    # [Modified in Izar:EIP8530]
    # Removed `process_bls_to_execution_change`
    # [Modified in Izar:EIP8530]
    # Removed `process_payload_attestation`
```

##### Modified `process_attestation`

*[Modified in Izar:EIP8558]*

*Note*: The proposer reward counts each attester's base reward through
`get_attester_base_reward`.

```python
def process_attestation(
    state: BeaconState,
    attestation: Attestation,
    parent_slot: Slot,
) -> None:
    data = attestation.data
    assert data.target.epoch in (get_previous_epoch(state), get_current_epoch(state))
    assert data.target.epoch == compute_epoch_at_slot(data.slot)
    assert data.slot + MIN_ATTESTATION_INCLUSION_DELAY <= state.slot

    assert data.index < 2
    committee_indices = get_committee_indices(attestation.committee_bits)
    committee_offset = 0
    for committee_index in committee_indices:
        assert committee_index < get_committee_count_per_slot(state, data.target.epoch)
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
    participation_flag_indices = get_attestation_participation_flag_indices(
        state, data, state.slot - data.slot, parent_slot
    )

    # Verify signature
    assert is_valid_indexed_attestation(state, get_indexed_attestation(state, attestation))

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
        had_no_participation = epoch_participation[index] == 0b0000_0000
        will_set_new_flag = False

        for flag_index, weight in enumerate(PARTICIPATION_FLAG_WEIGHTS):
            if flag_index in participation_flag_indices and not has_flag(
                epoch_participation[index], flag_index
            ):
                epoch_participation[index] = add_flag(epoch_participation[index], flag_index)
                # [Modified in Izar:EIP8558]
                proposer_reward_numerator += (
                    get_attester_base_reward(state, index, data.target.epoch) * weight
                )
                will_set_new_flag = True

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

    # Update builder payment weight
    if current_epoch_target:
        state.builder_pending_payments[SLOTS_PER_EPOCH + data.slot % SLOTS_PER_EPOCH] = payment
    else:
        state.builder_pending_payments[data.slot % SLOTS_PER_EPOCH] = payment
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
        assert xmss_verify(
            get_validator_xmss_pubkey(proposer), signing_root, signed_header.signature
        )

    slash_validator(state, header_1.proposer_index)
```

##### Deposit requests

###### Modified `process_deposit_request`

*[Modified in Izar:EIP8205:EIP8530:V-early]*

*Note*: A deposit request that names a BLS public key is queued, not dropped, so
its amount is kept for a later fork. When it names the BLS public key of a
frozen validator, which keeps it, the deposit is queued for the key derived from
it, `get_validator_xmss_pubkey(validator)`, as `compute_pending_deposits` does
at the upgrade, so that a later fork credits it to that validator. Otherwise it
keeps the BLS public key.

```python
def process_deposit_request(state: BeaconState, deposit_request: DepositRequest) -> None:
    # [Modified in Izar:V-early]
    if is_legacy_pubkey(deposit_request.pubkey):
        # [Modified in Izar:phase0-validator]
        deposit_pubkey = deposit_request.pubkey
        if deposit_request.pubkey in [validator.pubkey for validator in state.validators]:
            legacy_pubkey = compute_legacy_xmss_pubkey(deposit_request.pubkey)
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

*[Modified in Izar:EIP8530:phase0-validator]*

```python
def get_validator_from_deposit(
    # [Modified in Izar:EIP8530]
    pubkey: XMSSPubkey,
    withdrawal_credentials: Bytes32,
    amount: Gwei,
) -> Validator:
    validator = Validator(
        # [Modified in Izar:phase0-validator]
        pubkey=Bytes48(XMSS_DEPOSIT_PREFIX + pubkey),
        withdrawal_credentials=withdrawal_credentials,
        effective_balance=Gwei(0),
        slashed=Boolean(False),
        activation_eligibility_epoch=FAR_FUTURE_EPOCH,
        activation_epoch=FAR_FUTURE_EPOCH,
        exit_epoch=FAR_FUTURE_EPOCH,
        withdrawable_epoch=FAR_FUTURE_EPOCH,
    )

    # [Modified in Izar:phase0-validator]
    # Effective balances keep their Heze bound
    max_effective_balance = get_max_effective_balance(validator)
    validator.effective_balance = min(
        amount - amount % EFFECTIVE_BALANCE_INCREMENT, max_effective_balance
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
    validator = get_validator_from_deposit(pubkey, withdrawal_credentials, amount)
    set_or_append_list(state.validators, index, validator)
    # [New in Izar:phase0-validator]
    set_or_append_list(state.vrf_roots, index, vrf_root)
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
    # [Modified in Izar:phase0-validator]
    # A live validator is named by its prefixed XMSS public key, a frozen one by
    # its BLS public key
    request_pubkey = withdrawal_request.validator_pubkey
    if request_pubkey not in validator_pubkeys:
        return
    index = ValidatorIndex(validator_pubkeys.index(request_pubkey))
    validator = state.validators[index]

    # Verify the execution address
    # [Modified in Izar]
    execution_address = get_validator_execution_address(validator)
    if execution_address == ExecutionAddress():
        return
    if execution_address != withdrawal_request.source_address:
        return
    # [New in Izar:V-early]
    # A frozen validator's exit is already at the upgrade; a full exit request
    # makes it withdrawable, outside the exit churn, which frozen stake does not vote with
    if is_frozen_validator(validator):
        if is_full_exit_request:
            validator.withdrawable_epoch = Epoch(
                get_current_epoch(state) + MIN_VALIDATOR_WITHDRAWABILITY_DELAY
            )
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
    request_source_pubkey = consolidation_request.source_pubkey
    # [Modified in Izar:EIP8530]
    request_target_pubkey = consolidation_request.target_pubkey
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
    if get_validator_execution_address(source_validator) != consolidation_request.source_address:
        return

    # [New in Izar]
    consolidated_balance = state.balances[source_index] + state.balances[target_index]
    if consolidated_balance > get_max_effective_balance(target_validator) + EFFECTIVE_BALANCE_INCREMENT:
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
    # [Modified in Izar:phase0-validator]
    request_pubkey = Bytes48(XMSS_DEPOSIT_PREFIX + request.pubkey)
    if request_pubkey not in validator_pubkeys:
        return
    index = ValidatorIndex(validator_pubkeys.index(request_pubkey))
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

##### Deferred PQ registration requests

###### Modified `process_validator_pq_registration_request`

*[Modified in Izar:V-early]*

*Note*: Registrations stay open after the upgrade, but only as a record for a
later fork: a request never changes the key of a validator. Only a frozen
validator, which still holds its BLS public key, can register, so the keys
installed by the upgrade are never written. A request is the Heze record, naming
the validator by its BLS public key, and comes from the execution address of the
validator. The latest request of a validator replaces its earlier one, as in
Heze, and records its slot.

*Note*: A request for a consolidation is recorded as in Heze, for the fork after
Izar to apply together with the other registrations; it moves no balance and
changes no key. It names its target as the target's `pubkey` does: a live
validator by its prefixed XMSS public key, a frozen one by its BLS public key.
The target must be registered for itself and either live and not exiting, or
frozen. Initiating an exit no longer removes a registration, so the check on the
target's exit epoch stands in for that removal; a frozen validator that
requested a full exit is no longer frozen and cannot be a target.

```python
def process_validator_pq_registration_request(
    state: BeaconState, request: ValidatorPQRegistrationRequest
) -> None:
    validator_pubkeys = [validator.pubkey for validator in state.validators]
    # [Modified in Izar:phase0-validator]
    if request.validator_pubkey not in validator_pubkeys:
        return
    validator_index = ValidatorIndex(validator_pubkeys.index(request.validator_pubkey))
    validator = state.validators[validator_index]

    # Verify the validator is frozen
    if not is_frozen_validator(validator):
        return

    # Verify the request comes from the validator's execution address
    if get_validator_execution_address(validator) == ExecutionAddress():
        return
    if get_validator_execution_address(validator) != request.source_address:
        return

    # A request is a consolidation if the first 32 bytes of its PQ data are zero
    if request.pq_data[:32] != Bytes32():
        target_index = validator_index
        pq_data = request.pq_data

        # Verify the PQ public key is not the key of a validator or registered by another
        if Bytes48(XMSS_DEPOSIT_PREFIX + request.pq_data[:40]) in validator_pubkeys:
            return
        for registration in state.validator_pq_registrations:
            if registration.validator_index == validator_index:
                continue
            if registration.pq_data[:40] == request.pq_data[:40]:
                return
    else:
        # The last 48 bytes of the PQ data are the target's `pubkey`
        target_pubkey = Bytes48(request.pq_data[32:])
        if target_pubkey not in validator_pubkeys:
            return
        target_index = ValidatorIndex(validator_pubkeys.index(target_pubkey))
        pq_data = Bytes80()

        # Verify the target is another validator
        if target_index == validator_index:
            return

        # Verify the sweep threshold is zero
        if request.sweep_threshold != 0:
            return

        # Verify the target is live and not exiting, or frozen
        target_validator = state.validators[target_index]
        is_live_target = (
            is_active_validator(target_validator, get_current_epoch(state))
            and target_validator.exit_epoch == FAR_FUTURE_EPOCH
        )
        if not (is_live_target or is_frozen_validator(target_validator)):
            return

        # Verify the target has registered for itself
        registered_indices = [
            registration.validator_index
            for registration in state.validator_pq_registrations
            if registration.target_index == registration.validator_index
        ]
        if target_index not in registered_indices:
            return

    # Overwrite an existing registration for the validator
    for registration in state.validator_pq_registrations:
        if registration.validator_index == validator_index:
            registration.pq_data = pq_data
            registration.target_index = target_index
            registration.sweep_threshold = request.sweep_threshold
            registration.slot = state.slot
            return

    state.validator_pq_registrations.append(
        ValidatorPQRegistration(
            validator_index=validator_index,
            pq_data=pq_data,
            target_index=target_index,
            sweep_threshold=request.sweep_threshold,
            slot=state.slot,
        )
    )
```

#### Parent execution payload

##### Modified `apply_parent_execution_payload`

*[Modified in Izar:EIP8205:EIP8530:EIP8531]*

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

    # Update parent payload availability and latest block hash
    state.execution_payload_availability[parent_slot % SLOTS_PER_HISTORICAL_ROOT] = Boolean(True)
    state.latest_block_hash = parent_bid.block_hash
```

##### Modified `process_parent_execution_payload`

*[Modified in Izar:EIP8205:EIP8530:EIP8531]*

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
        # [Modified in Izar:EIP8530]
        requests_root = compute_pre_fork_execution_requests_root(requests)
    else:
        requests_root = hash_tree_root(requests)

    # Parent was FULL -- verify the bid commitment and apply the payload
    assert requests_root == parent_bid.execution_requests_root
    apply_parent_execution_payload(state, requests)
```
