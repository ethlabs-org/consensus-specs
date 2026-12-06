# PQ -- The Beacon Chain

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Types](#types)
  - [Modified `CommitteeBits`](#modified-committeebits)
  - [New `VRFProof`](#new-vrfproof)
  - [New `XMSSPubkey`](#new-xmsspubkey)
  - [New `XMSSSignature`](#new-xmsssignature)
  - [New `XMSSSignatures`](#new-xmsssignatures)
  - [New `ValidatorPreregistrationRequests`](#new-validatorpreregistrationrequests)
  - [New `BuilderPreregistrationRequests`](#new-builderpreregistrationrequests)
  - [New `ValidatorPreregistrations`](#new-validatorpreregistrations)
  - [New `BuilderPreregistrations`](#new-builderpreregistrations)
  - [New `VoluntaryExitRequests`](#new-voluntaryexitrequests)
  - [New `Seats`](#new-seats)
  - [New `DynastySeats`](#new-dynastyseats)
- [Constants](#constants)
  - [Misc](#misc)
  - [Domain types](#domain-types)
  - [XMSS](#xmss)
  - [VRF](#vrf)
  - [Deposits](#deposits)
  - [Legacy domains](#legacy-domains)
  - [Execution-layer triggered requests](#execution-layer-triggered-requests)
- [Presets](#presets)
  - [Misc](#misc-1)
  - [Time parameters](#time-parameters)
  - [XMSS](#xmss-1)
  - [Max operations per block](#max-operations-per-block)
  - [Execution](#execution)
- [Configs](#configs)
  - [Misc](#misc-2)
  - [Attestation signatures](#attestation-signatures)
  - [Experimental committee rotation](#experimental-committee-rotation)
  - [Time parameters](#time-parameters-1)
  - [Seats](#seats)
  - [Parked validators](#parked-validators)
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
    - [`VoluntaryExitRequest`](#voluntaryexitrequest)
- [Dataclasses](#dataclasses)
  - [New dataclasses](#new-dataclasses)
    - [`XMSSAggregateStatement`](#xmssaggregatestatement)
- [Helpers](#helpers)
  - [Crypto](#crypto)
    - [New `xmss_sign`](#new-xmss_sign)
    - [New `xmss_verify`](#new-xmss_verify)
    - [New `xmss_verify_statements`](#new-xmss_verify_statements)
  - [Misc](#misc-3)
    - [New `compute_legacy_xmss_pubkey`](#new-compute_legacy_xmss_pubkey)
    - [New `compute_legacy_vrf_root`](#new-compute_legacy_vrf_root)
    - [New `compute_deposit_pubkey`](#new-compute_deposit_pubkey)
    - [New `compute_vrf_leaf`](#new-compute_vrf_leaf)
    - [New `compute_deposit_vrf_root`](#new-compute_deposit_vrf_root)
    - [New `compute_seat_holders`](#new-compute_seat_holders)
    - [Modified `compute_ptc`](#modified-compute_ptc)
    - [New `compute_pre_fork_execution_requests_root`](#new-compute_pre_fork_execution_requests_root)
  - [Predicates](#predicates)
    - [New `is_legacy_pubkey`](#new-is_legacy_pubkey)
    - [New `is_valid_vrf_proof`](#new-is_valid_vrf_proof)
    - [Modified `is_pending_validator`](#modified-is_pending_validator)
    - [Modified `is_eligible_for_activation_queue`](#modified-is_eligible_for_activation_queue)
    - [Modified `is_eligible_for_activation`](#modified-is_eligible_for_activation)
    - [Modified `is_valid_indexed_attestation`](#modified-is_valid_indexed_attestation)
    - [New `is_exited_by_fork`](#new-is_exited_by_fork)
    - [New `is_parked_validator`](#new-is_parked_validator)
    - [New `has_seat_quorum`](#new-has_seat_quorum)
  - [Beacon state accessors](#beacon-state-accessors)
    - [Modified `get_attestation_participation_flag_indices`](#modified-get_attestation_participation_flag_indices)
    - [Modified `get_attesting_indices`](#modified-get_attesting_indices)
    - [Modified `get_beacon_committee`](#modified-get_beacon_committee)
    - [Modified `get_committee_count_per_slot`](#modified-get_committee_count_per_slot)
    - [New `get_parked_validator_indices`](#new-get_parked_validator_indices)
    - [New `get_total_parked_balance`](#new-get_total_parked_balance)
    - [Modified `get_base_reward_per_increment`](#modified-get_base_reward_per_increment)
    - [New `get_seat_lists`](#new-get_seat_lists)
    - [New `get_signer_indices`](#new-get_signer_indices)
    - [New `get_seat_counts`](#new-get_seat_counts)
    - [New `get_seat_weights`](#new-get_seat_weights)
    - [New `get_total_seat_weight`](#new-get_total_seat_weight)
    - [Modified `get_builder_payment_quorum_threshold`](#modified-get_builder_payment_quorum_threshold)
    - [Modified `get_indexed_attestation`](#modified-get_indexed_attestation)
    - [New `get_attestation_statements`](#new-get_attestation_statements)
    - [New `get_latest_block_slot`](#new-get_latest_block_slot)
    - [New `get_validator_preregistration`](#new-get_validator_preregistration)
    - [New `get_builder_preregistration`](#new-get_builder_preregistration)
  - [Beacon state mutators](#beacon-state-mutators)
    - [Modified `queue_excess_active_balance`](#modified-queue_excess_active_balance)
    - [Modified `initiate_validator_exit`](#modified-initiate_validator_exit)
    - [Modified `initiate_validator_consolidation`](#modified-initiate_validator_consolidation)
    - [Modified `initiate_builder_exit`](#modified-initiate_builder_exit)
    - [New `remove_validator_preregistration`](#new-remove_validator_preregistration)
    - [New `remove_builder_preregistration`](#new-remove_builder_preregistration)
- [Beacon chain state transition function](#beacon-chain-state-transition-function)
  - [Modified `verify_block_signature`](#modified-verify_block_signature)
  - [Epoch processing](#epoch-processing)
    - [Modified `process_epoch`](#modified-process_epoch)
    - [Justification and finalization](#justification-and-finalization)
      - [Modified `process_justification_and_finalization`](#modified-process_justification_and_finalization)
      - [Modified `weigh_justification_and_finalization`](#modified-weigh_justification_and_finalization)
    - [Inactivity scores](#inactivity-scores)
      - [Modified `process_inactivity_updates`](#modified-process_inactivity_updates)
    - [Rewards and penalties](#rewards-and-penalties)
      - [Modified `get_flag_index_deltas`](#modified-get_flag_index_deltas)
      - [Modified `get_inactivity_penalty_deltas`](#modified-get_inactivity_penalty_deltas)
    - [Slashings](#slashings)
      - [Modified `process_slashings`](#modified-process_slashings)
    - [Effective balances updates](#effective-balances-updates)
      - [Modified `process_effective_balance_updates`](#modified-process_effective_balance_updates)
    - [Dynasties](#dynasties)
      - [New `is_dynasty_ready_to_advance`](#new-is_dynasty_ready_to_advance)
      - [New `process_dynasty_rotation`](#new-process_dynasty_rotation)
    - [New `process_preregistration_expiry`](#new-process_preregistration_expiry)
    - [Modified `apply_pending_deposit`](#modified-apply_pending_deposit)
    - [Modified `process_pending_deposits`](#modified-process_pending_deposits)
  - [Block processing](#block-processing)
    - [Modified `process_block`](#modified-process_block)
    - [Modified `process_randao`](#modified-process_randao)
    - [Execution payload](#execution-payload)
      - [Modified `get_execution_requests_list`](#modified-get_execution_requests_list)
      - [Modified `verify_execution_payload_envelope_signature`](#modified-verify_execution_payload_envelope_signature)
    - [Execution payload bid](#execution-payload-bid)
      - [Modified `verify_execution_payload_bid_signature`](#modified-verify_execution_payload_bid_signature)
      - [Modified `process_execution_payload_bid`](#modified-process_execution_payload_bid)
    - [Operations](#operations)
      - [Modified `process_operations`](#modified-process_operations)
      - [New `process_attestation_signatures`](#new-process_attestation_signatures)
      - [Modified `process_proposer_slashing`](#modified-process_proposer_slashing)
      - [Attestations](#attestations)
        - [Modified `process_attestation`](#modified-process_attestation)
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
        - [Modified `is_valid_switch_to_compounding_request`](#modified-is_valid_switch_to_compounding_request)
        - [Modified `process_consolidation_request`](#modified-process_consolidation_request)
      - [Validator PQ registration requests](#validator-pq-registration-requests)
        - [Modified `process_validator_pq_registration_request`](#modified-process_validator_pq_registration_request)
      - [Validator preregistration requests](#validator-preregistration-requests)
        - [New `process_validator_preregistration_request`](#new-process_validator_preregistration_request)
      - [Builder preregistration requests](#builder-preregistration-requests)
        - [New `process_builder_preregistration_request`](#new-process_builder_preregistration_request)
      - [Voluntary exit requests](#voluntary-exit-requests)
        - [New `process_voluntary_exit_request`](#new-process_voluntary_exit_request)
    - [Parent execution payload](#parent-execution-payload)
      - [Modified `apply_parent_execution_payload`](#modified-apply_parent_execution_payload)
      - [Modified `process_parent_execution_payload`](#modified-process_parent_execution_payload)

<!-- mdformat-toc end -->

## Introduction

This upgrade replaces the BLS signatures used by validators and builders with
leanXMSS, a hash-based signature scheme believed to be secure against a quantum
adversary.

This upgrade is meant as an emergency fork for when elliptic curve cryptography
can no longer be trusted, so it keeps only what consensus needs. It removes sync
committees, whose hundreds of signatures per slot serve only light clients, and
with them the light client protocol.

XMSS is a stateful scheme. A key covers a fixed number of one-time leaves, and
signing two different messages at the same leaf breaks the key. Each signature
carries its leaf index, and verification accepts a signature at any leaf. An
honest signer picks its leaves so that it never reuses one, see the
[honest validator guide](./validator.md#introduction).

XMSS has no native aggregation, and this upgrade does not depend on a STARK that
proves many XMSS signatures at once. A block instead carries the signature of
each attester it includes, see below.

XMSS signatures are not unique, so a proposer could grind a signature-based
RANDAO reveal. Each validator instead has a secret random value for each slot,
and registers as its VRF root the root of a Merkle tree whose leaf for a slot
commits to the slot's secret. Its RANDAO reveal is the secret for the slot with
the leaf's Merkle branch, a `VRFProof`, which the proposer committed to before
the fork. The branch holds only commitments, so it reveals no other secret.

Attestations are not aggregated. Validators broadcast their attestations on the
attestation subnets, and the proposer packs those with equal data into one
`Attestation`.

A validator's record carries the XMSS public key and VRF root it registered
before the fork in place of its BLS public key, and a builder's record the XMSS
public key it registered. Validators that did not register are exited at the
fork and become withdrawable `UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY`
epochs later, and builders that did not register are withdrawn at the fork. See
[the fork document](./fork.md) for details. Until it becomes withdrawable, a
validator the fork exited can rejoin with its index and balance by registering
from its withdrawal address, as before the fork.

A validator the fork exited that has an execution withdrawal address is parked
until it rejoins, leaves or becomes withdrawable. A parked validator has no
duties and is not active, but it is paid all but `1 / PARKED_REWARD_QUOTIENT` of
the attestation rewards an active validator without a seat earns. Being active
adds the rest, proposer rewards and execution layer fees. Base rewards are
computed over the effective balance of active and parked validators together, so
issuance follows today's curve over all of that stake, and parking changes no
active validator's rate. Its effective balance stays at its value from the fork,
so top-ups raise neither its pay nor the stake the curve counts, and its
withdrawal address can make it withdrawable sooner with a full exit request.

Execution layer requests keep their formats. A request's 48-byte public key
field is 16 zero bytes followed by an XMSS public key. Deposits no longer carry
a signature. Instead, the first 32 bytes of a deposit's 96-byte signature field
are the VRF root of the validator it creates. A legacy request made before the
fork names a BLS public key instead, whose first byte always has its top bit
set. A legacy deposit's validator takes the XMSS public key and VRF root that a
validator that did not register takes at the fork, and it is exited at once, so
the validator sweep refunds its balance after the withdrawability delay. A
legacy builder deposit's builder is keyed the same way and initiates its exit at
once. A legacy withdrawal or consolidation request is ignored.

Without deposit signatures, anyone who sees the first deposit for a new XMSS
public key could get in first with a deposit of their own withdrawal
credentials. As in [EIP-8205](../eip8205/beacon-chain.md), the holder of a key
can first bind the key to its withdrawal credentials, and for a validator its
VRF root, with a preregistration signed by the key. Validators and builders
preregister separately, each with a request type of its own. The system contract
verifies the signature, so the preregistration request it emits carries none.
While the binding is active, a deposit of the same kind for the key is discarded
unless it matches the binding.

Voluntary exits are execution layer requests. A validator signs its exit, and
the system contract verifies the signature, so the voluntary exit request it
emits carries none. Anyone can submit a signed exit, not only the validator's
withdrawal address. The block body no longer has `voluntary_exits`.

`BLSToExecutionChange` is disabled, because its BLS signature could be forged.

Blocks no longer carry payload attestations, which spares proposers from
aggregating them. The payload timeliness committee still broadcasts its votes,
which fork choice uses as before.

Attestations no longer carry a signature. A block instead lists the signatures
of the attesters of all its attestations in `attestation_signatures`, in the
order of its attestations and, within each, of its aggregation bits. The bits
thus say whose signature each one is, and verifying the list replaces verifying
each attestation's aggregate signature in turn. A block includes attestations
from at least `MIN_ATTESTATION_INCLUSION_DELAY_PQ` slots before it, one slot as
before PQ, so a slot's votes reach every node in the next block.

A block carries at most `MAX_ATTESTATION_SIGNATURES_PER_BLOCK` signatures, which
bounds its size at that many times `XMSS_SIGNATURE_SIZE` bytes and its
verification at that many XMSS verifications. The cap is a configuration value,
so a network sets it for its signature size and for the number of attesters per
slot. Votes that do not fit stay includable in later blocks until their target
epoch is no longer the current or previous one. On average, a cap of at least
twice the attesters per slot lets the chain include every vote while up to half
of the slots are missed. Misses clustered around an epoch boundary can still
leave the oldest votes unincluded when they expire.

`attestation_signatures` takes a new field index in `BeaconBlockBody`, and
`signatures` a new one in `IndexedAttestation`, so the indices of EIP-8530's
`proof` stay free for a later upgrade that aggregates with a STARK.

Only a small set of validators signs. The state keeps a list of `SEAT_COUNT`
seats, each held by a validator drawn by effective balance, so a validator can
hold several seats. Only seat holders are in beacon committees, and each
attestation counts once per seat its validator holds, in both justification and
fork choice. Every active validator is still paid, proposes blocks and serves on
the payload timeliness committee. Every unslashed validator is paid as one that
attested, and a seat holder that misses its duty pays for it per seat.

The seats rotate slowly in dynasties. When a checkpoint from the current dynasty
or later is finalized, the next dynasty replaces
`SEAT_COUNT // SEAT_ROTATION_QUOTIENT` seats, the next ones in round-robin
order, and takes effect at `compute_activation_exit_epoch`, the epoch at which
an activation would. The committees of an epoch whose shuffling is already fixed
therefore never change. Each seat weighs less as its holder's inactivity score
grows, so a finality stall heals although no dynasty starts during it.

*Note*: This specification is built upon [Heze](../../heze/beacon-chain.md).

## Types

### Modified `CommitteeBits`

*[Modified in PQ:EIP8530]*

```python
class CommitteeBits(BitVector):
    """
    Bits marking which committees of a slot participate in an attestation.
    """

    # [Modified in PQ:EIP8530]
    LENGTH = MAX_COMMITTEES_PER_SLOT_PQ
```

### New `VRFProof`

*[New in PQ:EIP8530]*

```python
class VRFProof(Vector[Bytes32]):
    """
    A secret committed to by a leaf of the tree under a validator's VRF root,
    followed by the leaf's Merkle branch.
    """

    LENGTH = VRF_TREE_DEPTH + 1
```

### New `XMSSPubkey`

*[New in PQ:EIP8530]*

```python
class XMSSPubkey(Bytes32):
    """
    A leanXMSS public key, the Merkle root followed by the public parameter.
    """
```

### New `XMSSSignature`

*[New in PQ:EIP8530]*

```python
class XMSSSignature(ByteVector):
    """
    A leanXMSS signature, the leaf index followed by one signature per layer.
    """

    LENGTH = XMSS_SIGNATURE_SIZE
```

### New `XMSSSignatures`

*[New in PQ:RawSignatures]*

```python
class XMSSSignatures(ProgressiveList[XMSSSignature]):
    """
    XMSS signatures, in the order of the public keys they are verified against.
    """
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

### New `BuilderPreregistrationRequests`

*[New in PQ:EIP8205]*

```python
class BuilderPreregistrationRequests(ProgressiveList[BuilderPreregistrationRequest]):
    """
    The builder preregistration requests pertaining to a single execution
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

### New `BuilderPreregistrations`

*[New in PQ:EIP8205]*

```python
class BuilderPreregistrations(ProgressiveList[BuilderPreregistration]):
    """
    The builder preregistrations stored in the beacon state.
    """
```

### New `VoluntaryExitRequests`

*[New in PQ:EIPXXXX]*

```python
class VoluntaryExitRequests(ProgressiveList[VoluntaryExitRequest]):
    """
    The voluntary exit requests pertaining to a single execution payload.
    """
```

### New `Seats`

*[New in PQ]*

```python
class Seats(ProgressiveList[ValidatorIndex]):
    """
    The holder of each seat of a dynasty, in seat order.
    """
```

### New `DynastySeats`

*[New in PQ]*

```python
class DynastySeats(Vector[Seats]):
    """
    The seats of the last ``DYNASTY_SEATS_LENGTH`` dynasties, the seats of
    dynasty ``d`` at index ``d % DYNASTY_SEATS_LENGTH``.
    """

    LENGTH = DYNASTY_SEATS_LENGTH
```

## Constants

### Misc

*[New in PQ]*

| Name                   | Value       |
| ---------------------- | ----------- |
| `DYNASTY_SEATS_LENGTH` | `Uint64(3)` |

### Domain types

*[New in PQ]*

| Name          | Value                      |
| ------------- | -------------------------- |
| `DOMAIN_SEAT` | `DomainType("0x0F000000")` |

### XMSS

*[New in PQ:EIP8530]*

| Name                  | Value          |
| --------------------- | -------------- |
| `XMSS_SIGNATURE_SIZE` | `Uint64(2404)` |

### VRF

*[New in PQ:EIP8530]*

| Name              | Value         |
| ----------------- | ------------- |
| `VRF_TREE_DEPTH`  | `Uint64(31)`  |
| `VRF_LEAF_DOMAIN` | `b"VRF_LEAF"` |

### Deposits

*[New in PQ:EIP8530]*

| Name                  | Value       |
| --------------------- | ----------- |
| `XMSS_DEPOSIT_PREFIX` | `Bytes16()` |

### Legacy domains

*[New in PQ:EIP8530]*

| Name                        | Value            |
| --------------------------- | ---------------- |
| `LEGACY_XMSS_PUBKEY_DOMAIN` | `Bytes1("0x00")` |
| `LEGACY_VRF_ROOT_DOMAIN`    | `Bytes1("0x01")` |

### Execution-layer triggered requests

*[New in PQ:EIP8205]*

| Name                                     | Value            |
| ---------------------------------------- | ---------------- |
| `VALIDATOR_PREREGISTRATION_REQUEST_TYPE` | `Bytes1("0x07")` |
| `BUILDER_PREREGISTRATION_REQUEST_TYPE`   | `Bytes1("0x08")` |

*[New in PQ:EIPXXXX]*

| Name                          | Value            |
| ----------------------------- | ---------------- |
| `VOLUNTARY_EXIT_REQUEST_TYPE` | `Bytes1("0x09")` |

## Presets

### Misc

*[New in PQ:EIP8530]*

| Name                         | Value                 |
| ---------------------------- | --------------------- |
| `MAX_COMMITTEES_PER_SLOT_PQ` | `Uint64(2**4)` (= 16) |

### Time parameters

*[New in PQ:EIP8530]*

| Name                                 | Value              |
| ------------------------------------ | ------------------ |
| `MIN_ATTESTATION_INCLUSION_DELAY_PQ` | `Slot(2**0)` (= 1) |

*Note*: EIP-8530 sets `MIN_ATTESTATION_INCLUSION_DELAY_PQ` to two slots to give
the proposer time to merge aggregate proofs. Without aggregation the proposer
needs no extra slot, so PQ:RawSignatures sets it back to one.

### XMSS

*[New in PQ:RawSignatures]*

| Name                       | Value                  |
| -------------------------- | ---------------------- |
| `MAX_INDEXED_ATTESTERS_PQ` | `Uint64(2**9)` (= 512) |

*Note*: An indexed attestation carries one signature per attester, so
`MAX_INDEXED_ATTESTERS_PQ` bounds the size of an attester slashing. Since each
signature stands alone, a slasher keeps only the attesters of the two
attestations that it slashes, and splits a larger set over several slashings.

### Max operations per block

*[New in PQ:EIP8530]*

| Name                  | Value                 |
| --------------------- | --------------------- |
| `MAX_ATTESTATIONS_PQ` | `Uint64(2**4)` (= 16) |

### Execution

*[New in PQ:EIP8205]*

| Name                                                 | Value                       |
| ---------------------------------------------------- | --------------------------- |
| `MAX_VALIDATOR_PREREGISTRATION_REQUESTS_PER_PAYLOAD` | `Uint64(2**6)` (= 64)       |
| `MAX_BUILDER_PREREGISTRATION_REQUESTS_PER_PAYLOAD`   | `Uint64(2**2)` (= 4)        |
| `PREREGISTRATIONS_LIMIT`                             | `Uint64(2**19)` (= 524,288) |
| `PREREGISTRATION_EXPIRY_EPOCHS`                      | `Epoch(2**13)` (= 8,192)    |

*[New in PQ:EIPXXXX]*

| Name                                      | Value                 |
| ----------------------------------------- | --------------------- |
| `MAX_VOLUNTARY_EXIT_REQUESTS_PER_PAYLOAD` | `Uint64(2**4)` (= 16) |

## Configs

### Misc

*[New in PQ:EIP8530]*

| Name                             | Value                    |
| -------------------------------- | ------------------------ |
| `X_MAX_COMMITTEE_COUNT_PER_SLOT` | `Uint64(2**4)` (= 16)    |
| `X_COMMITTEE_COUNTS`             | `tuple[Uint64, ...](())` |

*Note*: `X_MAX_COMMITTEE_COUNT_PER_SLOT` is temporary and only for testing. A
devnet may lower it to put its validators into fewer, larger committees than its
size would otherwise allow. It must not exceed `MAX_COMMITTEES_PER_SLOT_PQ`, the
number of bits in `CommitteeBits`.

For example, with the mainnet `SLOTS_PER_EPOCH` of 32 and
`TARGET_COMMITTEE_SIZE` of 128, the committees of each slot are laid out as
follows:

| Active validators | `X_MAX_COMMITTEE_COUNT_PER_SLOT` | Committees per slot | Validators per committee |
| :---------------: | :------------------------------: | :-----------------: | :----------------------: |
|       4,096       |                16                |          1          |           128            |
|      16,384       |                16                |          4          |           128            |
|      16,384       |                1                 |          1          |           512            |
|      65,536       |                16                |         16          |           128            |
|      65,536       |                4                 |          4          |           512            |
|      65,536       |                1                 |          1          |          2,048           |

### Attestation signatures

*[New in PQ:RawSignatures]*

| Name                                   | Value         |
| -------------------------------------- | ------------- |
| `MAX_ATTESTATION_SIGNATURES_PER_BLOCK` | `Uint64(640)` |

*Note*: A block's attestation signatures take at most
`MAX_ATTESTATION_SIGNATURES_PER_BLOCK * XMSS_SIGNATURE_SIZE` bytes. A network
sets the cap to at least twice the attesters per slot, and low enough that a
block with every other field at its maximum, about 4.65 MB on mainnet, still
fits in `MAX_PAYLOAD_SIZE`. That leaves room for 2,426 signatures of 2,404 bytes
or 4,006 of 1,456 bytes.

*Note*: Committees list each seat holder once, so a slot has at most
`ceil(len(get_signer_indices(state, epoch)) / SLOTS_PER_EPOCH)` attesters. With
`SEAT_COUNT` of 10,000 that is at most 313 when every seat has its own holder,
or 315 with `SEAT_QUORUM_DYNASTIES` of 2, whose committees also hold the dynasty
before's departing holders. A cap of 640 is twice that, 1.54 MB of signatures of
2,404 bytes. Seats drawn by effective balance spread over fewer holders when
balances are unequal: with the balances of a fully consolidated validator set,
about 54,000 validators of which about 18,500 hold 2,048 ETH and the rest less,
10,000 seats have about 8,150 distinct holders, a slot about 255 attesters, and
the cap absorbs more missed slots.

### Experimental committee rotation

*[New in PQ:EIP8530]*

`X_COMMITTEE_COUNTS` is an ordered list of actual committee counts per slot. It
defaults to an empty list, which preserves the static cap rule. A nonempty list
enables an experimental rotation from genesis, holding each entry for exactly
eight epochs and then wrapping to the first entry. It is supported only on a
fresh PQ-from-genesis devnet with immutable configuration. It is not a runtime
node setting or a change to other forks.

For example, a devnet with 65,536 active validators may use:

```yaml
X_MAX_COMMITTEE_COUNT_PER_SLOT: 16
X_COMMITTEE_COUNTS: [16, 8, 4, 2, 1]
```

On the mainnet preset this gives 16 x 128, 8 x 256, 4 x 512, 2 x 1,024 and 1 x
2,048 validators per committee, for epochs 0-7, 8-15, 16-23, 24-31 and 32-39
respectively. Epoch 40 repeats the first stage. With 8,192 active validators,
`[2, 1]` gives 2 x 128 then 1 x 256. A one-element list is valid.

The canonical deployment YAML encoding is an inline list of integers, as above.
The config API JSON encoding is an array of decimal strings:

```json
{"X_COMMITTEE_COUNTS": ["16", "8", "4", "2", "1"]}
```

The empty value is `[]` in both encodings. Clients MUST accept and emit these
forms, preserve entry order, and reject invalid entries rather than silently
retain defaults. Clients MAY accept additional YAML sequence syntax, but shared
deployment tooling MUST use the inline form.

Every configured count MUST be a power of two (including 1). Deployment tooling
MAY generate the list by taking descending powers of two no larger than the
ordinary static count and omitting stages exceeding the experimental size limit.
For 12,288 active validators this yields `[2, 1]`, not `[3, 2, 1]`. The static
fallback with rotation disabled is unchanged and need not be a power of two.

Recommendation generation belongs exclusively to deployment tooling; clients
need only parse, validate and execute the explicit list. The resulting list MUST
be shared by every client. Clients MUST NOT sort, clamp, filter or regenerate it
during consensus execution. A custom subset or ordering of valid powers of two
is allowed. A generator finding no feasible stage MUST fail setup, not silently
emit the empty disabled list.

Before generating or accepting an enabled experiment genesis, validate:

- `PQ_FORK_EPOCH == GENESIS_EPOCH`.
- `1 <= X_MAX_COMMITTEE_COUNT_PER_SLOT <= MAX_COMMITTEES_PER_SLOT_PQ`.
- Entries are distinct positive uint64 powers of two (`C & (C - 1) == 0`), each
  no greater than
  `max(1, min(X_MAX_COMMITTEE_COUNT_PER_SLOT, N // SLOTS_PER_EPOCH // TARGET_COMMITTEE_SIZE))`,
  where `N` is the genesis active validator count.
- `N >= SLOTS_PER_EPOCH * max(X_COMMITTEE_COUNTS)`.
- For each entry `C`, `ceil(N / (SLOTS_PER_EPOCH * C))` is at most
  `MAX_VALIDATORS_PER_COMMITTEE`.

Validate scalar/list types, positivity, powers of two, uniqueness and preset/cap
bounds when reading configuration. Validate PQ-from-genesis and active-set size
constraints once when generating or accepting experiment genesis. These are
setup checks, not new per-block assertions. Implementations MUST reject invalid
explicit configurations rather than repair them. Use checked integer arithmetic.
The committee-size limit is an experimental eligibility limit (2,048 for the
mainnet preset), not a PQ progressive-bitlist encoding limit. No SSZ container
or proof validity bound changes.

The study assumes a fixed active validator count. If it changes, the configured
list and cycle phase remain unchanged; flag the affected measurements as outside
the fixed-size experiment. Do not crash, re-filter stages or select a fallback
count because the assumption changed. Existing consensus validity rules continue
to apply.

All count consumers MUST use the queried vote/duty epoch, including duty APIs,
subnet assignments, and validation of older attestations. The same slot's
shuffled validator range is partitioned into more or fewer committees; each
validator still receives one attestation duty per epoch. Existing previous-epoch
inclusion rules and signature verification apply across geometry boundaries. No
new gossip topics, stagger rules or inclusion delays are introduced. Use a
distinct agreed network/fork identity and never reuse a database under different
rotation configuration.

Before deployment, participating clients MUST compare shared boundary fixtures:
committee counts and exact assignments, lookahead from epoch 7 into epoch 8,
cycle wrap, next-epoch duties/subnets, and a block containing eligible votes
from both geometries. Prepared boundary states can exercise these cases without
running an entire proving-network cycle.

Geometry-dependent gossip-scoring assumptions are a client integration concern,
not new consensus rules. Clients SHOULD document their expected-rate policy and
check for geometry-induced false penalties, including transition/decay behavior.
This amendment does not prescribe identical cross-client scoring constants or a
new scoring algorithm. Existing epoch/seed/dependent-root cache identities are
sufficient within an immutable network; do not add stage state or per-entry
configuration hashes solely for rotation.

### Time parameters

*[New in PQ:EIP8530]*

| Name                                           | Value                     |
| ---------------------------------------------- | ------------------------- |
| `UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY` | `Epoch(2**16)` (= 65,536) |

*[New in PQ]*

| Name                                     | Value                    |
| ---------------------------------------- | ------------------------ |
| `MIN_VALIDATOR_WITHDRAWABILITY_DELAY_PQ` | `Epoch(2**11)` (= 2,048) |

*Note*: Safety is counted in seats, while exits, consolidations and partial
withdrawals are paced in stake, so the cheapest seat holders can leave far
faster than a third of the stake can. A validator stays slashable until it is
withdrawable, and so does a balance until its partial withdrawal, so
`MIN_VALIDATOR_WITHDRAWABILITY_DELAY_PQ`, about 9.1 days, bounds the weak
subjectivity period from below whatever leaves. It must differ from
`UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY`, which marks the validators the
fork exited.

*Note*: `UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY` is also how long a
validator exited at the fork for not registering can still rejoin, and is
parked, about 291 days. A later fork can extend it. It is finite so that the
balance of a validator whose withdrawal address cannot send an exit request is
withdrawn in the end.

### Seats

*[New in PQ]*

| Name                        | Value                  |
| --------------------------- | ---------------------- |
| `SEAT_COUNT`                | `Uint64(10000)`        |
| `SEAT_ROTATION_QUOTIENT`    | `Uint64(2**7)` (= 128) |
| `SEAT_QUORUM_DYNASTIES`     | `Uint64(1)`            |
| `SEAT_INACTIVITY_SCORE_CAP` | `Uint64(23170)`        |

*Note*: `SEAT_COUNT` sets how many signatures a slot carries, about
`SEAT_COUNT // SLOTS_PER_EPOCH` seats' worth, and fewer distinct signers since a
validator can hold several seats. Each dynasty replaces
`SEAT_COUNT // SEAT_ROTATION_QUOTIENT` seats, at least one.

*Note*: With `SEAT_QUORUM_DYNASTIES` of 1, justification needs two thirds of the
seat weight of the dynasty in effect. With 2, it also needs two thirds of the
seat weight of the dynasty before, and the holders of both dynasties' seats are
in committees. No other value is valid.

*Note*: A seat's weight falls with the square of its holder's inactivity score
and reaches zero at `SEAT_INACTIVITY_SCORE_CAP`. 23,170 is about `2**14.5`, at
which a seat loses half its weight after 4,096 epochs of absence in a leak, as
an effective balance does from the inactivity penalty. A value of 0 turns the
discount off.

### Parked validators

*[New in PQ]*

| Name                     | Value        |
| ------------------------ | ------------ |
| `PARKED_REWARD_QUOTIENT` | `Uint64(10)` |

*Note*: A parked validator earns the attestation reward of an active validator
without a seat less `1 / PARKED_REWARD_QUOTIENT` of it, 9/10 of it with 10.
Since base rewards count parked stake, total issuance is at most the curve over
all of it. The exception is the epoch in which the window ends: the validators
still parked stop counting towards the base reward in that epoch, but are paid
once more for the epoch before.

## Containers

### Modified containers

#### `Attestation`

*[Modified in PQ:EIP8530]*

```python
class Attestation(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=4, gaps=(2,))

    aggregation_bits: AggregationBits
    data: AttestationData
    # [Modified in PQ:EIP8530]
    # Removed `signature`
    committee_bits: CommitteeBits
```

#### `BeaconBlockBody`

*[Modified in PQ:EIP8530:EIPXXXX:RawSignatures]*

```python
class BeaconBlockBody(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=15, gaps=(1, 6, 7, 8, 9, 11, 13))

    # [Modified in PQ:EIP8530]
    randao_reveal: VRFProof
    graffiti: Bytes32
    proposer_slashings: ProposerSlashings
    attester_slashings: AttesterSlashings
    attestations: Attestations
    # [Modified in PQ:EIPXXXX]
    # Removed `voluntary_exits`
    # [Modified in PQ:EIP8530]
    # Removed `sync_aggregate`
    # [Modified in PQ:EIP8530]
    # Removed `bls_to_execution_changes`
    signed_execution_payload_bid: SignedExecutionPayloadBid
    # [Modified in PQ:EIP8530]
    # Removed `payload_attestations`
    parent_execution_requests: ExecutionRequests
    # [Modified in PQ:RawSignatures]
    # Removed `proof`
    # [New in PQ:RawSignatures]
    attestation_signatures: XMSSSignatures
```

#### `BeaconState`

*[Modified in PQ:EIP8205:EIP8530:RawSignatures]*

```python
class BeaconState(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=54, gaps=(8, 9, 10, 22, 23, 28, 46, 47, 50))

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
    # [Modified in PQ:EIP8530]
    # Removed `current_sync_committee`
    # [Modified in PQ:EIP8530]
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
    # [Modified in PQ:EIP8530]
    # Removed `validator_pq_registrations`
    # [Modified in PQ:EIP8530]
    # Removed `builder_pq_registrations`
    # [New in PQ:EIP8205]
    validator_preregistrations: ValidatorPreregistrations
    # [New in PQ:EIP8205]
    builder_preregistrations: BuilderPreregistrations
    # [Modified in PQ:RawSignatures]
    # Removed `aggregation_committee_window`
    # [New in PQ]
    dynasty: Uint64
    # [New in PQ]
    dynasty_start_epoch: Epoch
    # [New in PQ]
    dynasty_seats: DynastySeats
```

#### `Builder`

*[Modified in PQ:EIP8530]*

```python
class Builder(Container):
    # [Modified in PQ:EIP8530]
    pubkey: XMSSPubkey
    version: Uint8
    execution_address: ExecutionAddress
    balance: Gwei
    deposit_epoch: Epoch
    withdrawable_epoch: Epoch
```

#### `BuilderDepositRequest`

*[Modified in PQ:EIP8530]*

```python
class BuilderDepositRequest(Container):
    # [Modified in PQ:EIP8530]
    pubkey: Bytes48
    withdrawal_credentials: Bytes32
    amount: Gwei
    # [Modified in PQ:EIP8530]
    signature: Bytes96
```

#### `BuilderExitRequest`

*[Modified in PQ:EIP8530]*

```python
class BuilderExitRequest(Container):
    source_address: ExecutionAddress
    # [Modified in PQ:EIP8530]
    pubkey: Bytes48
```

#### `ConsolidationRequest`

*[Modified in PQ:EIP8530]*

```python
class ConsolidationRequest(Container):
    source_address: ExecutionAddress
    # [Modified in PQ:EIP8530]
    source_pubkey: Bytes48
    # [Modified in PQ:EIP8530]
    target_pubkey: Bytes48
```

#### `DepositRequest`

*[Modified in PQ:EIP8530]*

```python
class DepositRequest(Container):
    # [Modified in PQ:EIP8530]
    pubkey: Bytes48
    withdrawal_credentials: Bytes32
    amount: Gwei
    # [Modified in PQ:EIP8530]
    signature: Bytes96
    index: Uint64
```

#### `ExecutionRequests`

*[Modified in PQ:EIP8205:EIPXXXX]*

*Note*: The PQ registration request lists are kept. Validator registrations are
still produced by the execution layer and are processed to let a validator
exited at the fork rejoin, see
[`process_validator_pq_registration_request`](#modified-process_validator_pq_registration_request).
Builder registrations are no longer processed. That list lets the first PQ block
carry the requests of a full parent from before the fork, and is empty for every
later parent, since the execution layer no longer produces them.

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
    # [New in PQ:EIP8205]
    validator_preregistrations: ValidatorPreregistrationRequests
    # [New in PQ:EIP8205]
    builder_preregistrations: BuilderPreregistrationRequests
    # [New in PQ:EIPXXXX]
    voluntary_exits: VoluntaryExitRequests
```

#### `IndexedAttestation`

*[Modified in PQ:EIP8530:RawSignatures]*

```python
class IndexedAttestation(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=5, gaps=(2, 3))

    attesting_indices: AttestingIndices
    data: AttestationData
    # [Modified in PQ:EIP8530]
    # Removed `signature`
    # [New in PQ:RawSignatures]
    signatures: XMSSSignatures
```

#### `PayloadAttestationMessage`

*[Modified in PQ:EIP8530]*

```python
class PayloadAttestationMessage(Container):
    validator_index: ValidatorIndex
    data: PayloadAttestationData
    # [Modified in PQ:EIP8530]
    signature: XMSSSignature
```

#### `PendingDeposit`

*[Modified in PQ:EIP8530]*

```python
class PendingDeposit(Container):
    # [Modified in PQ:EIP8530]
    pubkey: Bytes48
    withdrawal_credentials: Bytes32
    amount: Gwei
    # [Modified in PQ:EIP8530]
    signature: Bytes96
    slot: Slot
```

#### `SignedBeaconBlock`

*[Modified in PQ:EIP8530]*

```python
class SignedBeaconBlock(Container):
    message: BeaconBlock
    # [Modified in PQ:EIP8530]
    signature: XMSSSignature
```

#### `SignedBeaconBlockHeader`

*[Modified in PQ:EIP8530]*

```python
class SignedBeaconBlockHeader(Container):
    message: BeaconBlockHeader
    # [Modified in PQ:EIP8530]
    signature: XMSSSignature
```

#### `SignedExecutionPayloadBid`

*[Modified in PQ:EIP8530]*

```python
class SignedExecutionPayloadBid(Container):
    message: ExecutionPayloadBid
    # [Modified in PQ:EIP8530]
    signature: XMSSSignature
```

#### `SignedExecutionPayloadEnvelope`

*[Modified in PQ:EIP8530]*

```python
class SignedExecutionPayloadEnvelope(Container):
    message: ExecutionPayloadEnvelope
    # [Modified in PQ:EIP8530]
    signature: XMSSSignature
```

#### `SingleAttestation`

*[Modified in PQ:EIP8530]*

```python
class SingleAttestation(Container):
    committee_index: CommitteeIndex
    attester_index: ValidatorIndex
    data: AttestationData
    # [Modified in PQ:EIP8530]
    signature: XMSSSignature
```

#### `Validator`

*[Modified in PQ:EIP8530]*

```python
class Validator(Container):
    # [Modified in PQ:EIP8530]
    pubkey: XMSSPubkey
    # [New in PQ:EIP8530]
    vrf_root: Root
    withdrawal_credentials: Bytes32
    effective_balance: Gwei
    slashed: Boolean
    activation_eligibility_epoch: Epoch
    activation_epoch: Epoch
    exit_epoch: Epoch
    withdrawable_epoch: Epoch
```

#### `WithdrawalRequest`

*[Modified in PQ:EIP8530]*

```python
class WithdrawalRequest(Container):
    source_address: ExecutionAddress
    # [Modified in PQ:EIP8530]
    validator_pubkey: Bytes48
    amount: Gwei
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

#### `BuilderPreregistrationRequest`

*[New in PQ:EIP8205]*

*Note*: Before it emits a request, the system contract verifies that the binding
is signed by `pubkey`. A builder has no VRF root, so the binding has none.

```python
class BuilderPreregistrationRequest(Container):
    pubkey: XMSSPubkey
    withdrawal_credentials: Bytes32
```

#### `BuilderPreregistration`

*[New in PQ:EIP8205]*

```python
class BuilderPreregistration(Container):
    pubkey: XMSSPubkey
    withdrawal_credentials: Bytes32
    expiry_epoch: Epoch
```

#### `VoluntaryExitRequest`

*[New in PQ:EIPXXXX]*

*Note*: Before it emits a request, the system contract verifies that the exit is
signed by `pubkey`. The request therefore carries no signature.

```python
class VoluntaryExitRequest(Container):
    pubkey: XMSSPubkey
```

## Dataclasses

### New dataclasses

#### `XMSSAggregateStatement`

*[New in PQ:EIP8530]*

```python
@dataclass
class XMSSAggregateStatement:
    pubkeys: Sequence[XMSSPubkey]
    message: Bytes32
```

## Helpers

### Crypto

#### New `xmss_sign`

*[New in PQ:EIP8530]*

```python
def xmss_sign(privkey: Bytes32, leaf_index: Uint64, message: Bytes32) -> XMSSSignature:
    """
    Return the signature of ``message`` at ``leaf_index``.
    """
    return XMSSSignature(xmss.Sign(privkey, leaf_index, message))
```

#### New `xmss_verify`

*[New in PQ:EIP8530]*

```python
def xmss_verify(pubkey: XMSSPubkey, message: Bytes32, signature: XMSSSignature) -> bool:
    """
    Return ``True`` only if ``signature`` is a signature of ``message`` by
    ``pubkey`` at the leaf that ``signature`` carries.
    """
    return xmss.Verify(pubkey, message, signature)
```

#### New `xmss_verify_statements`

*[New in PQ:RawSignatures]*

```python
def xmss_verify_statements(
    statements: Sequence[XMSSAggregateStatement],
    signatures: Sequence[XMSSSignature],
) -> bool:
    """
    Return ``True`` only if ``signatures`` holds, for each of ``statements`` in
    order and each of its public keys in order, one signature that
    ``xmss_verify(pubkey, statement.message, signature)`` accepts.
    """
    claims = [
        (pubkey, statement.message) for statement in statements for pubkey in statement.pubkeys
    ]
    if len(claims) != len(signatures):
        return False
    for index, (pubkey, message) in enumerate(claims):
        if not xmss_verify(pubkey, message, signatures[index]):
            return False
    return True
```

### Misc

#### New `compute_legacy_xmss_pubkey`

*[New in PQ:EIP8530]*

```python
def compute_legacy_xmss_pubkey(pubkey: Bytes48) -> XMSSPubkey:
    """
    Return the XMSS public key derived from the BLS public key ``pubkey``.
    """
    return XMSSPubkey(keccak256(pubkey + LEGACY_XMSS_PUBKEY_DOMAIN))
```

#### New `compute_legacy_vrf_root`

*[New in PQ:EIP8530]*

```python
def compute_legacy_vrf_root(pubkey: Bytes48) -> Root:
    """
    Return the VRF root derived from the BLS public key ``pubkey``.
    """
    return Root(keccak256(pubkey + LEGACY_VRF_ROOT_DOMAIN))
```

#### New `compute_deposit_pubkey`

*[New in PQ:EIP8530]*

```python
def compute_deposit_pubkey(pubkey: Bytes48) -> XMSSPubkey:
    """
    Return the XMSS public key that a deposit naming ``pubkey`` is for.
    """
    if is_legacy_pubkey(pubkey):
        return compute_legacy_xmss_pubkey(pubkey)
    return XMSSPubkey(pubkey[16:])
```

#### New `compute_vrf_leaf`

*[New in PQ:EIP8530]*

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

#### New `compute_deposit_vrf_root`

*[New in PQ:EIP8530]*

```python
def compute_deposit_vrf_root(deposit: PendingDeposit) -> Root:
    """
    Return the VRF root of the validator that ``deposit`` creates.
    """
    if is_legacy_pubkey(deposit.pubkey):
        return compute_legacy_vrf_root(deposit.pubkey)
    return Root(deposit.signature[:32])
```

#### New `compute_seat_holders`

*[New in PQ]*

*Note*: The seed mixes in the RANDAO of the current epoch, as the proposer
lookahead does. In a rotation the seats it draws take effect at `start_epoch`,
`MAX_SEED_LOOKAHEAD + 1` epochs later. It also mixes in the dynasty, so two
dynasties drawn with the same RANDAO, such as the fork's and the next one on a
chain without blocks, draw different holders.

```python
def compute_seat_holders(
    state: BeaconState, start_epoch: Epoch, count: Uint64
) -> Sequence[ValidatorIndex]:
    """
    Return the holders of ``count`` new seats of dynasty ``state.dynasty``,
    each drawn by effective balance from the unslashed validators active at
    ``start_epoch``, or none if there is no such validator. The returned list
    can contain duplicates.
    """
    candidates = [
        index
        for index in get_active_validator_indices(state, start_epoch)
        if not state.validators[index].slashed
    ]
    if len(candidates) == 0:
        return []
    epoch = Epoch(get_current_epoch(state) + MIN_SEED_LOOKAHEAD + 1)
    seed = sha256(get_seed(state, epoch, DOMAIN_SEAT) + uint_to_bytes(state.dynasty))
    return compute_balance_weighted_selection(
        state, candidates, seed, size=count, shuffle_indices=True
    )
```

#### Modified `compute_ptc`

*[Modified in PQ]*

*Note*: The payload timeliness committee is drawn uniformly from the seats of
the dynasty in effect whose holders are active, without repeating a seat, so a
validator serves in proportion to the seats it holds. Seats are drawn by
effective balance, so this keeps the committee in proportion to stake, as in
Gloas, where it is drawn by balance from committees that hold every active
validator. Drawing by balance again from the seat holders would count balance
twice. A seat needs no rejection sampling, so the draw stays cheap however many
small validators are active. If no seat in effect has an active holder, as once
every holder has exited, or if no unslashed validator was active when the seats
were drawn, the committee is drawn by balance from all active validators. With
no active validator at all, as after a fork at which nobody registered, neither
this draw nor the proposer draw can proceed. The go or no-go threshold on
registered stake rules that state out, as it does for proposers.

```python
def compute_ptc(state: BeaconState, slot: Slot) -> PayloadTimelinessCommittee:
    """
    Get the payload timeliness committee, with possible duplicates, for the given ``slot``.
    """
    epoch = compute_epoch_at_slot(slot)
    seed = sha256(get_seed(state, epoch, DOMAIN_PTC_ATTESTER) + uint_to_bytes(slot))
    # [Modified in PQ]
    seats = [
        index
        for index in get_seat_lists(state, epoch)[-1]
        if is_active_validator(state.validators[index], epoch)
    ]
    if len(seats) == 0:
        # No seat in effect has an active holder, so draw by balance from all
        # active validators instead
        return PayloadTimelinessCommittee(
            data=compute_balance_weighted_selection(
                state,
                get_active_validator_indices(state, epoch),
                seed,
                size=PTC_SIZE,
                shuffle_indices=True,
            )
        )
    count = Uint64(len(seats))
    return PayloadTimelinessCommittee(
        data=[
            seats[compute_shuffled_index(Uint64(i) % count, count, seed)] for i in range(PTC_SIZE)
        ]
    )
```

#### New `compute_pre_fork_execution_requests_root`

*[New in PQ:EIP8530]*

*Note*: PQ modifies the other request containers without changing their layout,
so each of those lists is moved to the pre-fork type by serializing and
deserializing it.

```python
def compute_pre_fork_execution_requests_root(requests: ExecutionRequests) -> Root:
    """
    Return the root of ``requests`` as the pre-fork ``ExecutionRequests``.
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

*[New in PQ:EIP8530]*

*Note*: A request made after the upgrade names 16 zero bytes followed by an XMSS
public key. A request made before it names a compressed BLS public key, whose
first byte always has its top bit set as the compression flag.

```python
def is_legacy_pubkey(pubkey: Bytes48) -> bool:
    """
    Check if ``pubkey`` is a BLS public key rather than an XMSS public key.
    """
    return pubkey[:16] != XMSS_DEPOSIT_PREFIX
```

#### New `is_valid_vrf_proof`

*[New in PQ:EIP8530]*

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
    return value == state.validators[validator_index].vrf_root
```

#### Modified `is_pending_validator`

*[Modified in PQ:EIP8530]*

*Note*: Deposits carry no signature, so any pending deposit for the key counts.

```python
def is_pending_validator(
    pending_deposits: Sequence[PendingDeposit],
    # [Modified in PQ:EIP8530]
    pubkey: XMSSPubkey,
) -> bool:
    """
    Check if a pending deposit is in the queue for the given pubkey.
    """
    for pending_deposit in pending_deposits:
        # [Modified in PQ:EIP8530]
        if compute_deposit_pubkey(pending_deposit.pubkey) == pubkey:
            return True
    return False
```

#### Modified `is_eligible_for_activation_queue`

*[Modified in PQ]*

*Note*: Validators created after the fork are exited at once, see
[`apply_pending_deposit`](#modified-apply_pending_deposit), so an exited
validator must not enter the activation queue, or it would become active after
its exit and slashable until withdrawable.

```python
def is_eligible_for_activation_queue(validator: Validator) -> bool:
    """
    Check if ``validator`` is eligible to be placed into the activation queue.
    """
    return (
        validator.activation_eligibility_epoch == FAR_FUTURE_EPOCH
        and validator.effective_balance >= MIN_ACTIVATION_BALANCE
        # [New in PQ]
        and validator.exit_epoch == FAR_FUTURE_EPOCH
    )
```

#### Modified `is_eligible_for_activation`

*[Modified in PQ]*

*Note*: A validator the fork exited may already have been placed in the
activation queue, and must not be activated after its exit.

```python
def is_eligible_for_activation(state: BeaconState, validator: Validator) -> bool:
    """
    Check if ``validator`` is eligible for activation.
    """
    return (
        # Placement in queue is finalized
        validator.activation_eligibility_epoch <= state.finalized_checkpoint.epoch
        # Has not yet been activated
        and validator.activation_epoch == FAR_FUTURE_EPOCH
        # [New in PQ]
        # Has not been exited
        and validator.exit_epoch == FAR_FUTURE_EPOCH
    )
```

#### Modified `is_valid_indexed_attestation`

*[Modified in PQ:EIP8530:RawSignatures]*

*Note*: The `signatures` of an indexed attestation are those of its attesting
indices, in order.

```python
def is_valid_indexed_attestation(
    state: BeaconState,
    indexed_attestation: IndexedAttestation,
) -> bool:
    """
    Check if ``indexed_attestation`` is not empty, has sorted and unique
    indices and has a valid signature for each of them.
    """
    indices = indexed_attestation.attesting_indices
    if (
        len(indices) == 0
        # [Modified in PQ:RawSignatures]
        or len(indices) > MAX_INDEXED_ATTESTERS_PQ
        or list(indices) != sorted(set(indices))
    ):
        return False
    pubkeys = [state.validators[index].pubkey for index in indices]
    domain = get_domain(state, DOMAIN_BEACON_ATTESTER, indexed_attestation.data.target.epoch)
    signing_root = compute_signing_root(indexed_attestation.data, domain)
    # [New in PQ:EIP8530]
    statement = XMSSAggregateStatement(pubkeys=pubkeys, message=signing_root)
    # [Modified in PQ:RawSignatures]
    return xmss_verify_statements([statement], indexed_attestation.signatures)
```

#### New `is_exited_by_fork`

*[New in PQ]*

*Note*: The fork exits a validator that did not register, and makes it
withdrawable exactly `UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY` epochs later
only if it was active, unslashed and not already exiting, since it makes
validators that were already exiting withdrawable earlier, see
[the fork document](./fork.md). No later exit has the fork epoch as its exit
epoch. A validator that rejoins no longer has these epochs. A validator's
withdrawable epoch is never before its exit epoch.

```python
def is_exited_by_fork(validator: Validator, epoch: Epoch) -> bool:
    """
    Check if the fork exited ``validator``, which was active, unslashed and not
    exiting at the fork, and it is exited but not withdrawable at ``epoch``.
    """
    return (
        not validator.slashed
        and validator.activation_epoch <= PQ_FORK_EPOCH
        and validator.exit_epoch == PQ_FORK_EPOCH
        and validator.withdrawable_epoch - validator.exit_epoch
        == UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
        and validator.exit_epoch <= epoch < validator.withdrawable_epoch
    )
```

#### New `is_parked_validator`

*[New in PQ]*

```python
def is_parked_validator(validator: Validator, epoch: Epoch) -> bool:
    """
    Check if ``validator`` is parked at ``epoch``: the fork exited it, it has
    an execution withdrawal address, and it has not rejoined, asked for a full
    exit or become withdrawable.
    """
    return is_exited_by_fork(validator, epoch) and has_execution_withdrawal_credential(validator)
```

#### New `has_seat_quorum`

*[New in PQ]*

*Note*: A new dynasty needs a finalized checkpoint at or after the start of the
current one, which is later than any checkpoint two forked branches share. So
before either branch finalizes a checkpoint of its own, each enters at most one
dynasty after the fork, replacing the same seats, and the seat lists that judge
the two branches' votes differ in at most
`max(1, SEAT_COUNT // SEAT_ROTATION_QUOTIENT)` positions. With
`SEAT_QUORUM_DYNASTIES` of 1, two conflicting finalized checkpoints then make
validators holding at least `1/3 - 1/SEAT_ROTATION_QUOTIENT` of the seats
slashable (for `SEAT_COUNT` at least `SEAT_ROTATION_QUOTIENT`), less the seats
whose holders exited in between. The bound counts seats, not stake. With 2, the
lists of both branches share a whole list and the bound is a third. These bounds
are exact for weights without the inactivity discount. With the discount, scores
can differ between branches, so a quorum on one branch can count fewer seats
than two thirds, which is the safety cost the inactivity leak already has. Even
with equal scores, after a leak that lowered the seat weight of a dynasty to a
share `w` of its full weight, the entrants of the next dynasty weigh
`1/SEAT_ROTATION_QUOTIENT` against `w`, and with `SEAT_QUORUM_DYNASTIES` of 1
two quorums in consecutive dynasties need not overlap once `w` is at most
`2/SEAT_ROTATION_QUOTIENT`.

```python
def has_seat_quorum(state: BeaconState, epoch: Epoch) -> bool:
    """
    Check if the unslashed validators with a timely target vote for ``epoch``
    hold two thirds of the seat weight of each seat list that counts at
    ``epoch``.
    """
    participating_indices = get_unslashed_participating_indices(
        state, TIMELY_TARGET_FLAG_INDEX, epoch
    )
    for seats in get_seat_lists(state, epoch):
        seat_weights = get_seat_weights(state, seats, epoch)
        total_weight = sum(seat_weights)
        participating_weight = sum(seat_weights[index] for index in participating_indices)
        if participating_weight == 0 or participating_weight * 3 < total_weight * 2:
            return False
    return True
```

### Beacon state accessors

#### Modified `get_attestation_participation_flag_indices`

*[Modified in PQ:EIP8530]*

*Note*: A timely attestation cast in a missed slot votes for the block of an
earlier slot. Its payload availability is looked up at that block's slot, which
`get_latest_block_slot` finds.

```python
def get_attestation_participation_flag_indices(
    state: BeaconState,
    data: AttestationData,
    inclusion_delay: Uint64,
    parent_slot: Slot,
) -> Sequence[int]:
    """
    Return the flag indices that are satisfied by an attestation.
    """
    if data.target.epoch == get_current_epoch(state):
        justified_checkpoint = state.current_justified_checkpoint
    else:
        justified_checkpoint = state.previous_justified_checkpoint
    is_matching_source = data.source == justified_checkpoint

    target_root = get_block_root(state, data.target.epoch)
    target_root_matches = data.target.root == target_root
    is_matching_target = is_matching_source and target_root_matches

    if is_attestation_same_slot(state, data):
        assert data.index == 0
        payload_matches = True
    else:
        # [New in PQ:EIP8530]
        block_slot = get_latest_block_slot(state, data.slot, parent_slot)
        # [Modified in PQ:EIP8530]
        slot_index = block_slot % SLOTS_PER_HISTORICAL_ROOT
        payload_index = state.execution_payload_availability[slot_index]
        payload_matches = Uint64(data.index) == Uint64(payload_index)

    head_root = get_block_root_at_slot(state, data.slot)
    head_root_matches = data.beacon_block_root == head_root
    is_matching_head = is_matching_target and head_root_matches and payload_matches

    assert is_matching_source

    participation_flag_indices = []
    if is_matching_source and inclusion_delay <= integer_squareroot(SLOTS_PER_EPOCH):
        participation_flag_indices.append(TIMELY_SOURCE_FLAG_INDEX)
    if is_matching_target:
        participation_flag_indices.append(TIMELY_TARGET_FLAG_INDEX)
    # [Modified in PQ:EIP8530]
    if is_matching_head and inclusion_delay == MIN_ATTESTATION_INCLUSION_DELAY_PQ:
        participation_flag_indices.append(TIMELY_HEAD_FLAG_INDEX)

    return participation_flag_indices
```

#### Modified `get_attesting_indices`

*[Modified in PQ:EIP8530]*

*Note*: The body is unchanged, but `committee_bits` now has
`MAX_COMMITTEES_PER_SLOT_PQ` bits, and each committee comes from the modified
`get_beacon_committee`.

<!-- eth_consensus_specs: skip -->

```python
def get_attesting_indices(state: BeaconState, attestation: Attestation) -> set[ValidatorIndex]:
    """
    Return the set of attesting indices corresponding to ``aggregation_bits``
    and ``committee_bits``.
    """
    output: set[ValidatorIndex] = set()
    # [Modified in PQ:EIP8530]
    committee_indices = get_committee_indices(attestation.committee_bits)
    committee_offset = 0
    for committee_index in committee_indices:
        # [Modified in PQ:EIP8530]
        committee = get_beacon_committee(state, attestation.data.slot, committee_index)
        committee_attesters = {
            attester_index
            for index, attester_index in enumerate(committee)
            if attestation.aggregation_bits[committee_offset + index]
        }
        output = output.union(committee_attesters)

        committee_offset += len(committee)

    return output
```

#### Modified `get_beacon_committee`

*[Modified in PQ:EIP8530]*

*Note*: Committee count comes from the queried epoch's rotation stage when
enabled, or from the static cap otherwise. Do not use the state's current epoch
in place of the slot's epoch. Committees shuffle the seat holders of the epoch,
each listed once however many seats it holds.

```python
def get_beacon_committee(
    state: BeaconState,
    slot: Slot,
    index: CommitteeIndex,
) -> Sequence[ValidatorIndex]:
    """
    Return the beacon committee at ``slot`` for ``index``.
    """
    epoch = compute_epoch_at_slot(slot)
    # [Modified in PQ:EIP8530]
    committees_per_slot = get_committee_count_per_slot(state, epoch)
    return compute_committee(
        # [Modified in PQ]
        indices=get_signer_indices(state, epoch),
        seed=get_seed(state, epoch, DOMAIN_BEACON_ATTESTER),
        index=Uint64(slot % SLOTS_PER_EPOCH) * committees_per_slot + index,
        count=committees_per_slot * Uint64(SLOTS_PER_EPOCH),
    )
```

#### Modified `get_committee_count_per_slot`

*[Modified in PQ:EIP8530]*

```python
def get_committee_count_per_slot(state: BeaconState, epoch: Epoch) -> Uint64:
    """
    Return the number of committees in each slot for the given ``epoch``.
    """
    # [New in PQ:EIP8530]
    if len(X_COMMITTEE_COUNTS) > 0:
        stage = (epoch // 8) % len(X_COMMITTEE_COUNTS)
        return Uint64(X_COMMITTEE_COUNTS[stage])
    return max(
        Uint64(1),
        min(
            # [Modified in PQ:EIP8530]
            X_MAX_COMMITTEE_COUNT_PER_SLOT,
            # [Modified in PQ]
            Uint64(len(get_signer_indices(state, epoch)))
            // Uint64(SLOTS_PER_EPOCH)
            // TARGET_COMMITTEE_SIZE,
        ),
    )
```

#### New `get_parked_validator_indices`

*[New in PQ]*

```python
def get_parked_validator_indices(state: BeaconState, epoch: Epoch) -> Sequence[ValidatorIndex]:
    """
    Return the indices of the parked validators at ``epoch``.
    """
    return [
        ValidatorIndex(index)
        for index, validator in enumerate(state.validators)
        if is_parked_validator(validator, epoch)
    ]
```

#### New `get_total_parked_balance`

*[New in PQ]*

*Note*: Parked validators' effective balances do not change, so this total
changes only when a block makes one rejoin or leave, and when the window ends.
Clients can keep it rather than recompute it. It counts the parked validators at
the current epoch, as the total active balance counts the active ones, while
rewards pay those parked in the previous epoch. A validator that rejoins or
leaves drops out of both at once, so the two differ only in the fork epoch, when
the validators just parked count but are paid as active for the epoch before,
and in the epoch the window ends.

```python
def get_total_parked_balance(state: BeaconState) -> Gwei:
    """
    Return the combined effective balance of the parked validators at the
    current epoch.
    """
    return Gwei(
        sum(
            state.validators[index].effective_balance
            for index in get_parked_validator_indices(state, get_current_epoch(state))
        )
    )
```

#### Modified `get_base_reward_per_increment`

*[Modified in PQ]*

*Note*: The base reward follows today's curve over the stake of active and
parked validators together. Parking a validator therefore leaves every other
validator's base reward unchanged.

```python
def get_base_reward_per_increment(state: BeaconState) -> Gwei:
    return Gwei(
        EFFECTIVE_BALANCE_INCREMENT
        * BASE_REWARD_FACTOR
        # [Modified in PQ]
        // integer_squareroot(get_total_active_balance(state) + get_total_parked_balance(state))
    )
```

#### New `get_seat_lists`

*[New in PQ]*

*Note*: A dynasty takes effect at `state.dynasty_start_epoch`, so before it the
dynasty before is in effect. A new dynasty is entered only once a checkpoint at
or after `state.dynasty_start_epoch` is finalized, so the previous epoch is
never older than the dynasty before, and with `SEAT_QUORUM_DYNASTIES` of 2 the
list before that is still stored. The state does not keep the start of the
dynasty before, so for an epoch before it the result is that dynasty rather than
an older one. Consensus never asks for such an epoch.

```python
def get_seat_lists(state: BeaconState, epoch: Epoch) -> Sequence[Seats]:
    """
    Return the seat lists that count at ``epoch``, oldest first. The last is
    the list of the dynasty in effect at ``epoch``. With
    ``SEAT_QUORUM_DYNASTIES`` of 2, the list of the dynasty before it comes
    first.
    """
    newest = state.dynasty % DYNASTY_SEATS_LENGTH
    if epoch < state.dynasty_start_epoch:
        newest = (newest + DYNASTY_SEATS_LENGTH - 1) % DYNASTY_SEATS_LENGTH
    return [
        state.dynasty_seats[(newest + DYNASTY_SEATS_LENGTH - offset) % DYNASTY_SEATS_LENGTH]
        for offset in reversed(range(SEAT_QUORUM_DYNASTIES))
    ]
```

#### New `get_signer_indices`

*[New in PQ]*

```python
def get_signer_indices(state: BeaconState, epoch: Epoch) -> Sequence[ValidatorIndex]:
    """
    Return the sorted indices of the validators active at ``epoch`` that hold
    a seat in a seat list that counts at ``epoch``.
    """
    holders: set[ValidatorIndex] = set()
    for seats in get_seat_lists(state, epoch):
        for index in seats:
            if is_active_validator(state.validators[index], epoch):
                holders.add(index)
    return sorted(holders)
```

#### New `get_seat_counts`

*[New in PQ]*

```python
def get_seat_counts(state: BeaconState, seats: Seats, epoch: Epoch) -> Sequence[Uint64]:
    """
    Return the number of seats in ``seats`` that each validator holds, counting
    only holders active at ``epoch``.
    """
    seat_counts = [Uint64(0)] * len(state.validators)
    for index in seats:
        if is_active_validator(state.validators[index], epoch):
            seat_counts[index] += 1
    return seat_counts
```

#### New `get_seat_weights`

*[New in PQ]*

*Note*: As in EIP-8453's `get_dynasty_validator_weight`, a seat weighs
`SEAT_INACTIVITY_SCORE_CAP**2 - inactivity_score**2`, here divided by
`SEAT_INACTIVITY_SCORE_CAP` so that a seat weighs at most
`SEAT_INACTIVITY_SCORE_CAP`. In a leak, the inactivity score of a seat holder
that misses its target grows by `INACTIVITY_SCORE_BIAS` each epoch. Its seats
then lose weight, so the others reach two thirds and finality resumes, as the
inactivity leak brings it back today by lowering balances.

```python
def get_seat_weights(state: BeaconState, seats: Seats, epoch: Epoch) -> Sequence[Uint64]:
    """
    Return the weight of each validator in ``seats`` at ``epoch``: the number
    of seats it holds, discounted by its inactivity score.
    """
    seat_counts = get_seat_counts(state, seats, epoch)
    if SEAT_INACTIVITY_SCORE_CAP == 0:
        return seat_counts
    seat_weights = [Uint64(0)] * len(state.validators)
    for index in range(len(state.validators)):
        if seat_counts[index] > 0:
            score = min(state.inactivity_scores[index], SEAT_INACTIVITY_SCORE_CAP)
            discounted = SEAT_INACTIVITY_SCORE_CAP * SEAT_INACTIVITY_SCORE_CAP - score * score
            seat_weights[index] = seat_counts[index] * discounted // SEAT_INACTIVITY_SCORE_CAP
    return seat_weights
```

#### New `get_total_seat_weight`

*[New in PQ]*

```python
def get_total_seat_weight(state: BeaconState, epoch: Epoch) -> Uint64:
    """
    Return the total seat weight of the dynasty in effect at ``epoch``, at
    least 1 to avoid divisions by zero.
    """
    seats = get_seat_lists(state, epoch)[-1]
    return max(Uint64(1), Uint64(sum(get_seat_weights(state, seats, epoch))))
```

#### Modified `get_builder_payment_quorum_threshold`

*[Modified in PQ]*

*Note*: Builder payments are processed for the previous epoch, so the quorum is
measured in that epoch's seat weight, the unit in which `process_attestation`
adds to `payment.weight`.

```python
def get_builder_payment_quorum_threshold(state: BeaconState) -> Gwei:
    """
    Calculate the quorum threshold for builder payments.
    """
    # [Modified in PQ]
    per_slot_weight = get_total_seat_weight(state, get_previous_epoch(state)) // Uint64(
        SLOTS_PER_EPOCH
    )
    quorum = per_slot_weight * BUILDER_PAYMENT_THRESHOLD_NUMERATOR
    # [New in PQ]
    # A payment needs at least one vote, however small the seat weight
    return max(Gwei(1), Gwei(quorum // BUILDER_PAYMENT_THRESHOLD_DENOMINATOR))
```

#### Modified `get_indexed_attestation`

*[Modified in PQ:EIP8530:RawSignatures]*

```python
def get_indexed_attestation(
    state: BeaconState,
    attestation: Attestation,
    # [New in PQ:RawSignatures]
    signatures: XMSSSignatures,
) -> IndexedAttestation:
    """
    Return the indexed attestation corresponding to ``attestation`` and the
    ``signatures`` of its attesters, in the order of their indices.
    """
    attesting_indices = get_attesting_indices(state, attestation)

    return IndexedAttestation(
        attesting_indices=AttestingIndices(data=sorted(attesting_indices)),
        data=attestation.data,
        # [Modified in PQ:RawSignatures]
        signatures=signatures,
    )
```

#### New `get_attestation_statements`

*[New in PQ:EIP8530]*

*Note*: The statements list the attesters of an attestation in the order of its
aggregation bits, which is the order of their signatures in a block's
`attestation_signatures`.

```python
def get_attestation_statements(
    state: BeaconState,
    attestation: Attestation,
) -> Sequence[XMSSAggregateStatement]:
    """
    Return, for each committee of ``attestation`` in order, the statement
    that the signatures of its attesters in that committee prove.
    """
    domain = get_domain(state, DOMAIN_BEACON_ATTESTER, attestation.data.target.epoch)
    message = compute_signing_root(attestation.data, domain)
    statements = []
    committee_offset = 0
    for committee_index in get_committee_indices(attestation.committee_bits):
        committee = get_beacon_committee(state, attestation.data.slot, committee_index)
        pubkeys = [
            state.validators[validator_index].pubkey
            for i, validator_index in enumerate(committee)
            if attestation.aggregation_bits[committee_offset + i]
        ]
        statements.append(XMSSAggregateStatement(pubkeys=pubkeys, message=message))
        committee_offset += len(committee)
    return statements
```

#### New `get_latest_block_slot`

*[New in PQ:EIP8530]*

*Note*: Block roots are only kept for `SLOTS_PER_HISTORICAL_ROOT` slots, so the
search stops at the oldest one kept.

```python
def get_latest_block_slot(state: BeaconState, slot: Slot, parent_slot: Slot) -> Slot:
    """
    Return the slot of the latest block at or before ``slot``, where
    ``parent_slot`` is the slot of the parent of the block being processed.
    """
    if parent_slot <= slot:
        return parent_slot
    block_root = get_block_root_at_slot(state, slot)
    while (
        slot > 0
        and slot + SLOTS_PER_HISTORICAL_ROOT > state.slot
        and get_block_root_at_slot(state, Slot(slot - 1)) == block_root
    ):
        slot = Slot(slot - 1)
    return slot
```

#### New `get_validator_preregistration`

*[New in PQ:EIP8205]*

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

*[New in PQ:EIP8205]*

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

#### Modified `queue_excess_active_balance`

*[Modified in PQ:EIP8530]*

```python
def queue_excess_active_balance(state: BeaconState, index: ValidatorIndex) -> None:
    balance = state.balances[index]
    if balance > MIN_ACTIVATION_BALANCE:
        excess_balance = balance - MIN_ACTIVATION_BALANCE
        state.balances[index] = MIN_ACTIVATION_BALANCE
        validator = state.validators[index]
        state.pending_deposits.append(
            PendingDeposit(
                # [Modified in PQ:EIP8530]
                pubkey=Bytes48(XMSS_DEPOSIT_PREFIX + validator.pubkey),
                withdrawal_credentials=validator.withdrawal_credentials,
                amount=excess_balance,
                # [Modified in PQ:EIP8530]
                signature=Bytes96(),
                slot=GENESIS_SLOT,
            )
        )
```

#### Modified `initiate_validator_exit`

*[Modified in PQ:EIP8530]*

*Note*: PQ removes the PQ registrations from the state, so an exit no longer
removes one. A validator becomes withdrawable
`MIN_VALIDATOR_WITHDRAWABILITY_DELAY_PQ` epochs after its exit.

```python
def initiate_validator_exit(state: BeaconState, index: ValidatorIndex) -> None:
    """
    Initiate the exit of the validator with index ``index``.
    """
    validator = state.validators[index]
    if validator.exit_epoch != FAR_FUTURE_EPOCH:
        return

    exit_queue_epoch = compute_exit_epoch_and_update_churn(state, validator.effective_balance)

    validator.exit_epoch = exit_queue_epoch
    # [Modified in PQ]
    validator.withdrawable_epoch = validator.exit_epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY_PQ
```

#### Modified `initiate_validator_consolidation`

*[Modified in PQ:EIP8530]*

*Note*: PQ removes the PQ registrations from the state, so a consolidation no
longer removes one. The source becomes withdrawable
`MIN_VALIDATOR_WITHDRAWABILITY_DELAY_PQ` epochs after its exit, as after any
exit, since its balance may move to a validator with fewer seats.

```python
def initiate_validator_consolidation(
    state: BeaconState,
    source_index: ValidatorIndex,
    target_index: ValidatorIndex,
) -> None:
    """
    Initiate the consolidation of the validator with index ``source_index`` into
    the validator with index ``target_index``.
    """
    source_validator = state.validators[source_index]
    source_validator.exit_epoch = compute_consolidation_epoch_and_update_churn(
        state, source_validator.effective_balance
    )
    # [Modified in PQ]
    source_validator.withdrawable_epoch = (
        source_validator.exit_epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY_PQ
    )
    state.pending_consolidations.append(
        PendingConsolidation(source_index=source_index, target_index=target_index)
    )
```

#### Modified `initiate_builder_exit`

*[Modified in PQ:EIP8530]*

*Note*: PQ removes the PQ registrations from the state, so an exit no longer
removes one.

```python
def initiate_builder_exit(state: BeaconState, builder_index: BuilderIndex) -> None:
    """
    Initiate the exit of the builder with index ``index``.
    """
    builder = state.builders[builder_index]
    builder.withdrawable_epoch = get_current_epoch(state) + MIN_BUILDER_WITHDRAWABILITY_DELAY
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

#### New `remove_builder_preregistration`

*[New in PQ:EIP8205]*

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

*[Modified in PQ:EIP8530]*

```python
def verify_block_signature(state: BeaconState, signed_block: SignedBeaconBlock) -> bool:
    proposer = state.validators[signed_block.message.proposer_index]
    signing_root = compute_signing_root(
        signed_block.message, get_domain(state, DOMAIN_BEACON_PROPOSER)
    )
    # [Modified in PQ:EIP8530]
    return xmss_verify(proposer.pubkey, signing_root, signed_block.signature)
```

### Epoch processing

#### Modified `process_epoch`

*[Modified in PQ:EIP8205:EIP8530:RawSignatures]*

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
    # [Modified in PQ:EIP8530]
    # Removed `process_sync_committee_updates`
    # [New in PQ]
    process_dynasty_rotation(state)
    process_proposer_lookahead(state)
    process_ptc_window(state)
    # [Modified in PQ:RawSignatures]
    # Removed `process_aggregation_committee_window`
    # [New in PQ:EIP8205]
    process_preregistration_expiry(state)
```

#### Justification and finalization

##### Modified `process_justification_and_finalization`

*[Modified in PQ]*

*Note*: The previous and the current epoch are measured each in its own seat
lists, which differ when a dynasty takes effect at the current epoch.

```python
def process_justification_and_finalization(state: BeaconState) -> None:
    # Initial FFG checkpoint values have a `0x00` stub for `root`.
    # Skip FFG updates in the first two epochs to avoid corner cases that might result in modifying this stub.
    if get_current_epoch(state) <= GENESIS_EPOCH + 1:
        return
    # [Modified in PQ]
    weigh_justification_and_finalization(
        state,
        has_seat_quorum(state, get_previous_epoch(state)),
        has_seat_quorum(state, get_current_epoch(state)),
    )
```

##### Modified `weigh_justification_and_finalization`

*[Modified in PQ]*

```python
def weigh_justification_and_finalization(
    state: BeaconState,
    # [Modified in PQ]
    # Removed `total_active_balance`
    # [Modified in PQ]
    previous_epoch_has_quorum: bool,
    # [Modified in PQ]
    current_epoch_has_quorum: bool,
) -> None:
    previous_epoch = get_previous_epoch(state)
    current_epoch = get_current_epoch(state)
    old_previous_justified_checkpoint = state.previous_justified_checkpoint
    old_current_justified_checkpoint = state.current_justified_checkpoint

    # Process justifications
    state.previous_justified_checkpoint = state.current_justified_checkpoint
    state.justification_bits[1:] = state.justification_bits[: JUSTIFICATION_BITS_LENGTH - 1]
    state.justification_bits[0] = Boolean(False)
    # [Modified in PQ]
    if previous_epoch_has_quorum:
        state.current_justified_checkpoint = Checkpoint(
            epoch=previous_epoch, root=get_block_root(state, previous_epoch)
        )
        state.justification_bits[1] = Boolean(True)
    # [Modified in PQ]
    if current_epoch_has_quorum:
        state.current_justified_checkpoint = Checkpoint(
            epoch=current_epoch, root=get_block_root(state, current_epoch)
        )
        state.justification_bits[0] = Boolean(True)

    # Process finalizations
    bits = state.justification_bits
    # The 2nd/3rd/4th most recent epochs are justified, the 2nd using the 4th as source
    if all(bits[1:4]) and old_previous_justified_checkpoint.epoch + 3 == current_epoch:
        state.finalized_checkpoint = old_previous_justified_checkpoint
    # The 2nd/3rd most recent epochs are justified, the 2nd using the 3rd as source
    if all(bits[1:3]) and old_previous_justified_checkpoint.epoch + 2 == current_epoch:
        state.finalized_checkpoint = old_previous_justified_checkpoint
    # The 1st/2nd/3rd most recent epochs are justified, the 1st using the 3rd as source
    if all(bits[0:3]) and old_current_justified_checkpoint.epoch + 2 == current_epoch:
        state.finalized_checkpoint = old_current_justified_checkpoint
    # The 1st/2nd most recent epochs are justified, the 1st using the 2nd as source
    if all(bits[0:2]) and old_current_justified_checkpoint.epoch + 1 == current_epoch:
        state.finalized_checkpoint = old_current_justified_checkpoint
```

#### Inactivity scores

##### Modified `process_inactivity_updates`

*[Modified in PQ]*

*Note*: A validator without a seat in the previous epoch had no attestation
duty, so its score neither grows nor falls for participation, unless it is
slashed, which counts as missing its duty as before. Every score still recovers
outside a leak.

```python
def process_inactivity_updates(state: BeaconState) -> None:
    # Skip the genesis epoch as score updates are based on the previous epoch participation
    if get_current_epoch(state) == GENESIS_EPOCH:
        return

    previous_epoch = get_previous_epoch(state)
    # [New in PQ]
    signer_indices = get_signer_indices(state, previous_epoch)
    for index in get_eligible_validator_indices(state):
        # [Modified in PQ]
        if index in signer_indices or state.validators[index].slashed:
            # Increase the inactivity score of inactive validators
            if index in get_unslashed_participating_indices(
                state, TIMELY_TARGET_FLAG_INDEX, previous_epoch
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

#### Rewards and penalties

##### Modified `get_flag_index_deltas`

*[Modified in PQ]*

*Note*: Participation is measured as a share of the seat weight, in the seat
lists that count at the previous epoch, summed over the lists. Every unslashed
validator, with or without a seat, earns the reward of a validator that has the
flag, on its own balance. A seat holder that misses the flag gives that reward
back and pays the penalty, at a fixed amount per unit of seat weight: each unit
stands for an equal share of all active validators' base rewards, as in the
proposer reward of `process_attestation`.

*Note*: Seats are drawn by effective balance, so a validator's expected seat
weight is proportional to its balance. In expectation over seat draws, a
validator that misses a share of its votes therefore earns what it would today
with the same misses, and issuance at a participation share `p` of seat weight
is today's at participation `p`. A validator without a seat bears others'
absence only through `p`, as an attesting validator does today. Charged on its
own balance instead, a miss would cost only while the validator holds a seat,
about 1% of the time for 32 ETH on mainnet, so a validator that never votes
would keep nearly all of its income. A holder whose seat weight the inactivity
discount has removed is paid as one without a seat.

*Note*: A parked validator holds no seat, so it earns the reward a validator
without a seat earns, less `1 / PARKED_REWARD_QUOTIENT` of it, on its effective
balance from the fork, and nothing in a leak.

```python
def get_flag_index_deltas(
    state: BeaconState, flag_index: int
) -> tuple[Sequence[Gwei], Sequence[Gwei]]:
    """
    Return the deltas for a given ``flag_index`` by scanning through the participation flags.
    """
    rewards = [Gwei(0)] * len(state.validators)
    penalties = [Gwei(0)] * len(state.validators)
    previous_epoch = get_previous_epoch(state)
    unslashed_participating_indices = get_unslashed_participating_indices(
        state, flag_index, previous_epoch
    )
    weight = PARTICIPATION_FLAG_WEIGHTS[flag_index]
    # [New in PQ]
    active_increments = get_total_active_balance(state) // EFFECTIVE_BALANCE_INCREMENT
    total_base_reward = get_base_reward_per_increment(state) * active_increments
    seat_weights = [Uint64(0)] * len(state.validators)
    for seats in get_seat_lists(state, previous_epoch):
        weights = get_seat_weights(state, seats, previous_epoch)
        for index in range(len(state.validators)):
            seat_weights[index] += weights[index]
    total_seat_weight = max(Uint64(1), Uint64(sum(seat_weights)))
    participating_seat_weight = sum(
        seat_weights[index] for index in unslashed_participating_indices
    )
    # [Modified in PQ]
    indices = list(get_eligible_validator_indices(state))
    indices += get_parked_validator_indices(state, previous_epoch)
    for index in indices:
        base_reward = get_base_reward(state, index)
        # [Modified in PQ]
        reward = Gwei(0)
        if not is_in_inactivity_leak(state):
            reward = (
                base_reward
                * weight
                // WEIGHT_DENOMINATOR
                * participating_seat_weight
                // total_seat_weight
            )
        penalty = Gwei(0)
        if flag_index != TIMELY_HEAD_FLAG_INDEX:
            penalty = base_reward * weight // WEIGHT_DENOMINATOR
        # [Modified in PQ]
        if state.validators[index].slashed:
            penalties[index] += penalty
            continue
        # [New in PQ]
        if is_parked_validator(state.validators[index], previous_epoch):
            reward -= reward // PARKED_REWARD_QUOTIENT
        rewards[index] += reward
        # [New in PQ]
        # A seat holder that missed the flag gives back the reward and pays the
        # penalty, per unit of seat weight
        if seat_weights[index] > 0 and index not in unslashed_participating_indices:
            # `total_base_reward * seat_weights[index] // total_seat_weight`, split
            # so that no product reaches 2**64
            seat_base_reward = (
                total_base_reward // total_seat_weight * seat_weights[index]
                + total_base_reward % total_seat_weight * seat_weights[index] // total_seat_weight
            )
            seat_reward = Gwei(0)
            if not is_in_inactivity_leak(state):
                seat_reward = (
                    seat_base_reward
                    * weight
                    // WEIGHT_DENOMINATOR
                    * participating_seat_weight
                    // total_seat_weight
                )
            seat_penalty = Gwei(0)
            if flag_index != TIMELY_HEAD_FLAG_INDEX:
                seat_penalty = seat_base_reward * weight // WEIGHT_DENOMINATOR
            penalties[index] += seat_reward + seat_penalty
    return rewards, penalties
```

##### Modified `get_inactivity_penalty_deltas`

*[Modified in PQ]*

```python
def get_inactivity_penalty_deltas(state: BeaconState) -> tuple[Sequence[Gwei], Sequence[Gwei]]:
    """
    Return the inactivity penalty deltas by considering timely target participation flags and inactivity scores.
    """
    rewards = [Gwei(0)] * len(state.validators)
    penalties = [Gwei(0)] * len(state.validators)
    previous_epoch = get_previous_epoch(state)
    matching_target_indices = get_unslashed_participating_indices(
        state, TIMELY_TARGET_FLAG_INDEX, previous_epoch
    )
    # [New in PQ]
    signer_indices = get_signer_indices(state, previous_epoch)
    for index in get_eligible_validator_indices(state):
        # [Modified in PQ]
        if (
            index in signer_indices or state.validators[index].slashed
        ) and index not in matching_target_indices:
            penalty_numerator = (
                state.validators[index].effective_balance * state.inactivity_scores[index]
            )
            penalty_denominator = INACTIVITY_SCORE_BIAS * INACTIVITY_PENALTY_QUOTIENT_BELLATRIX
            penalties[index] += penalty_numerator // penalty_denominator
    return rewards, penalties
```

#### Slashings

##### Modified `process_slashings`

*[Modified in PQ]*

*Note*: The correlation penalty is measured against the effective balance of the
validators that hold a seat, so that slashing a third of the seat holders'
balance burns all of it, as slashing a third of all stake does without seats. A
third of the seats is about a third of that balance only when seats are spread
in proportion to it, so seats held by low-balance validators weigh less here.

```python
def process_slashings(state: BeaconState) -> None:
    epoch = get_current_epoch(state)
    # [Modified in PQ]
    total_balance = get_total_balance(state, set(get_signer_indices(state, epoch)))
    adjusted_total_slashing_balance = min(
        Gwei(sum(state.slashings)) * PROPORTIONAL_SLASHING_MULTIPLIER_BELLATRIX, total_balance
    )
    increment = (
        EFFECTIVE_BALANCE_INCREMENT  # Factored out from total balance to avoid Uint64 overflow
    )
    penalty_per_effective_balance_increment = adjusted_total_slashing_balance // (
        total_balance // increment
    )
    for index, validator in enumerate(state.validators):
        if (
            validator.slashed
            and epoch + EPOCHS_PER_SLASHINGS_VECTOR // 2 == validator.withdrawable_epoch
        ):
            effective_balance_increments = validator.effective_balance // increment
            penalty = penalty_per_effective_balance_increment * effective_balance_increments
            decrease_balance(state, ValidatorIndex(index), penalty)
```

#### Effective balances updates

##### Modified `process_effective_balance_updates`

*[Modified in PQ]*

*Note*: A parked validator keeps its effective balance from the fork, so that
neither top-ups nor its own rewards raise its pay.

```python
def process_effective_balance_updates(state: BeaconState) -> None:
    # Update effective balances with hysteresis
    for index, validator in enumerate(state.validators):
        # [New in PQ]
        if is_parked_validator(validator, get_current_epoch(state)):
            continue
        balance = state.balances[index]
        HYSTERESIS_INCREMENT = Uint64(EFFECTIVE_BALANCE_INCREMENT // HYSTERESIS_QUOTIENT)
        DOWNWARD_THRESHOLD = HYSTERESIS_INCREMENT * HYSTERESIS_DOWNWARD_MULTIPLIER
        UPWARD_THRESHOLD = HYSTERESIS_INCREMENT * HYSTERESIS_UPWARD_MULTIPLIER
        max_effective_balance = get_max_effective_balance(validator)

        if (
            balance + DOWNWARD_THRESHOLD < validator.effective_balance
            or validator.effective_balance + UPWARD_THRESHOLD < balance
        ):
            validator.effective_balance = min(
                balance - balance % EFFECTIVE_BALANCE_INCREMENT, max_effective_balance
            )
```

#### Dynasties

##### New `is_dynasty_ready_to_advance`

*[New in PQ]*

*Note*: This is EIP-8453's condition at epoch granularity: the current dynasty
is in effect, and a checkpoint from it or later is finalized. A checkpoint
finalizes at most once per epoch, so at most one dynasty waits to take effect.

```python
def is_dynasty_ready_to_advance(state: BeaconState) -> bool:
    return state.finalized_checkpoint.epoch >= state.dynasty_start_epoch
```

##### New `process_dynasty_rotation`

*[New in PQ]*

*Note*: The next dynasty replaces the next
`SEAT_COUNT // SEAT_ROTATION_QUOTIENT` seats in round-robin order, so each seat
keeps its holder for at least `SEAT_ROTATION_QUOTIENT` dynasties. It takes
effect at the epoch at which an activation made now would, after every epoch
whose committees are already fixed. It runs after
`process_justification_and_finalization`, so the epoch that finalizes is counted
under the seats it had.

```python
def process_dynasty_rotation(state: BeaconState) -> None:
    if not is_dynasty_ready_to_advance(state):
        return
    seats = list(state.dynasty_seats[state.dynasty % DYNASTY_SEATS_LENGTH])
    start_epoch = compute_activation_exit_epoch(get_current_epoch(state))
    if len(seats) == 0:
        # No validator was a candidate when the seats were last drawn
        state.dynasty += 1
        seats = list(compute_seat_holders(state, start_epoch, SEAT_COUNT))
    else:
        seats_per_step = max(Uint64(1), Uint64(len(seats)) // SEAT_ROTATION_QUOTIENT)
        first_seat = state.dynasty * seats_per_step % len(seats)
        state.dynasty += 1
        entrants = compute_seat_holders(state, start_epoch, seats_per_step)
        for offset, holder in enumerate(entrants):
            seats[(first_seat + offset) % len(seats)] = holder
    state.dynasty_seats[state.dynasty % DYNASTY_SEATS_LENGTH] = Seats(data=seats)
    state.dynasty_start_epoch = start_epoch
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

*[Modified in PQ:EIP8530]*

*Note*: Deposits carry no signature, so a deposit for a new validator is not
verified. Its validator, legacy or not, is exited at once without consuming exit
churn, since it was never active, and the validator sweep refunds it. It becomes
withdrawable after `MIN_VALIDATOR_WITHDRAWABILITY_DELAY` epochs rather than
`MIN_VALIDATOR_WITHDRAWABILITY_DELAY_PQ`, since it never held a seat or voted.
No validator is activated after the fork, other than one the fork exited that
rejoins, so a validator that exits to avoid a seat cannot come back. Deposits to
existing validators still top them up.

```python
def apply_pending_deposit(state: BeaconState, deposit: PendingDeposit) -> None:
    """
    Applies ``deposit`` to the ``state`` without creating validators with BLS withdrawal credentials.
    """
    # [New in PQ:EIP8530]
    pubkey = compute_deposit_pubkey(deposit.pubkey)
    validator_pubkeys = [validator.pubkey for validator in state.validators]
    # [Modified in PQ:EIP8530]
    if pubkey not in validator_pubkeys:
        # Do not create validators with BLS withdrawal credentials
        if deposit.withdrawal_credentials[:1] == BLS_WITHDRAWAL_PREFIX:
            return
        # [New in PQ:EIP8530]
        index = get_index_for_new_validator(state)
        add_validator_to_registry(
            state,
            # [Modified in PQ:EIP8530]
            pubkey,
            # [New in PQ:EIP8530]
            compute_deposit_vrf_root(deposit),
            deposit.withdrawal_credentials,
            deposit.amount,
        )
        # [New in PQ]
        # No new validator is activated, so it is exited at once
        epoch = get_current_epoch(state)
        validator = state.validators[index]
        validator.exit_epoch = epoch
        validator.withdrawable_epoch = epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    else:
        # [Modified in PQ:EIP8530]
        validator_index = ValidatorIndex(validator_pubkeys.index(pubkey))
        increase_balance(state, validator_index, deposit.amount)
```

#### Modified `process_pending_deposits`

*[Modified in PQ:EIP8530]*

*Note*: A deposit for a validator the fork exited is applied as for an active
one, rather than postponed until it is withdrawable, so that deposits to these
validators cannot hold up the queue for months. A parked validator's effective
balance does not change while it is parked.

*Note*: A legacy deposit consumes churn like any other deposit. This holds even
when it creates a validator, which is exited at once and never becomes active,
so that one rule covers all deposits. Such a deposit is refunded only after the
queue reaches it, which for a deposit pending at the fork is when it would have
been processed anyway. Exempting legacy deposits from churn would let anyone
make a regular deposit for the XMSS public key derived from a BLS public key,
then top it up with legacy deposits without consuming churn.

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
        if deposit.slot > finalized_slot:
            break

        if next_deposit_index >= MAX_PENDING_DEPOSITS_PER_EPOCH:
            break

        is_validator_exited = False
        is_validator_withdrawn = False
        # [New in PQ:EIP8530]
        pubkey = compute_deposit_pubkey(deposit.pubkey)
        validator_pubkeys = [validator.pubkey for validator in state.validators]
        # [Modified in PQ:EIP8530]
        if pubkey in validator_pubkeys:
            # [Modified in PQ:EIP8530]
            validator = state.validators[ValidatorIndex(validator_pubkeys.index(pubkey))]
            # [Modified in PQ]
            is_validator_exited = validator.exit_epoch < FAR_FUTURE_EPOCH and not (
                is_exited_by_fork(validator, get_current_epoch(state))
            )
            is_validator_withdrawn = validator.withdrawable_epoch < next_epoch

        if is_validator_withdrawn:
            apply_pending_deposit(state, deposit)
        elif is_validator_exited:
            deposits_to_postpone.append(deposit)
        else:
            is_churn_limit_reached = processed_amount + deposit.amount > available_for_processing
            if is_churn_limit_reached:
                break

            processed_amount += deposit.amount
            apply_pending_deposit(state, deposit)

        next_deposit_index += 1

    state.pending_deposits = state.pending_deposits[next_deposit_index:] + deposits_to_postpone

    if is_churn_limit_reached:
        state.deposit_balance_to_consume = available_for_processing - processed_amount
    else:
        state.deposit_balance_to_consume = Gwei(0)
```

### Block processing

#### Modified `process_block`

*[Modified in PQ:EIP8530]*

*Note*: Without sync aggregates, the sync committee rewards are no longer
issued, which lowers issuance by `SYNC_REWARD_WEIGHT / WEIGHT_DENOMINATOR`.

```python
def process_block(state: BeaconState, block: BeaconBlock) -> None:
    parent_slot = state.latest_block_header.slot
    process_parent_execution_payload(state, block)
    process_block_header(state, block)
    process_withdrawals(state)
    process_execution_payload_bid(state, block.body.signed_execution_payload_bid)
    process_randao(state, block.body)
    process_operations(state, block.body, parent_slot)
    # [Modified in PQ:EIP8530]
    # Removed `process_sync_aggregate`
```

#### Modified `process_randao`

*[Modified in PQ:EIP8530]*

*Note*: The reveal is the proposer's VRF proof for the slot, and the secret it
reveals is mixed in. The proposer committed to its secrets when it registered
its VRF root, so it cannot grind the reveal and can only withhold its block, as
with BLS.

```python
def process_randao(state: BeaconState, body: BeaconBlockBody) -> None:
    epoch = get_current_epoch(state)
    # [Modified in PQ:EIP8530]
    assert is_valid_vrf_proof(
        state,
        get_beacon_proposer_index(state),
        state.slot,
        body.randao_reveal,
    )
    # [New in PQ:EIP8530]
    prev_randao = get_randao_mix(state, epoch)
    # [Modified in PQ:EIP8530]
    mix = sha256(prev_randao + body.randao_reveal[0] + DOMAIN_RANDAO)
    state.randao_mixes[epoch % EPOCHS_PER_HISTORICAL_VECTOR] = mix
```

#### Execution payload

##### Modified `get_execution_requests_list`

*[Modified in PQ:EIP8205:EIPXXXX]*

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
        # [New in PQ:EIP8205]
        (BUILDER_PREREGISTRATION_REQUEST_TYPE, execution_requests.builder_preregistrations),
        # [New in PQ:EIPXXXX]
        (VOLUNTARY_EXIT_REQUEST_TYPE, execution_requests.voluntary_exits),
    ]

    return [
        request_type + ssz_serialize(request_data)
        for request_type, request_data in requests
        if len(request_data) != 0
    ]
```

##### Modified `verify_execution_payload_envelope_signature`

*[Modified in PQ:EIP8530]*

```python
def verify_execution_payload_envelope_signature(
    state: BeaconState,
    signed_envelope: SignedExecutionPayloadEnvelope,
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
    # [Modified in PQ:EIP8530]
    return xmss_verify(pubkey, signing_root, signed_envelope.signature)
```

#### Execution payload bid

##### Modified `verify_execution_payload_bid_signature`

*[Modified in PQ:EIP8530]*

```python
def verify_execution_payload_bid_signature(
    state: BeaconState,
    signed_bid: SignedExecutionPayloadBid,
) -> bool:
    builder = state.builders[signed_bid.message.builder_index]
    signing_root = compute_signing_root(
        signed_bid.message, get_domain(state, DOMAIN_BEACON_BUILDER)
    )
    # [Modified in PQ:EIP8530]
    return xmss_verify(builder.pubkey, signing_root, signed_bid.signature)
```

##### Modified `process_execution_payload_bid`

*[Modified in PQ:EIP8530]*

```python
def process_execution_payload_bid(
    state: BeaconState,
    signed_bid: SignedExecutionPayloadBid,
) -> None:
    bid = signed_bid.message
    builder_index = bid.builder_index
    amount = bid.value

    if builder_index == BUILDER_INDEX_SELF_BUILD:
        assert amount == 0
        # [Modified in PQ:EIP8530]
        assert signed_bid.signature == XMSSSignature()
    else:
        assert is_active_builder(state, builder_index)
        assert state.builders[builder_index].version == PAYLOAD_BUILDER_VERSION
        assert can_builder_cover_bid(state, builder_index, amount)
        assert verify_execution_payload_bid_signature(state, signed_bid)

    assert (
        len(bid.blob_kzg_commitments)
        <= get_blob_parameters(get_current_epoch(state)).max_blobs_per_block
    )

    assert bid.slot == state.slot
    assert state.slot > GENESIS_SLOT
    assert bid.parent_block_hash == state.latest_block_hash
    assert bid.block_hash != bid.parent_block_hash
    assert bid.parent_block_root == get_block_root_at_slot(state, state.slot - 1)
    assert bid.prev_randao == get_randao_mix(state, get_current_epoch(state))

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

    state.latest_execution_payload_bid = bid
```

#### Operations

##### Modified `process_operations`

*[Modified in PQ:EIP8530:EIPXXXX:RawSignatures]*

```python
def process_operations(state: BeaconState, body: BeaconBlockBody, parent_slot: Slot) -> None:
    def for_ops(operations: Sequence[Any], fn: Callable[..., None], *args: Any) -> None:
        for operation in operations:
            fn(state, operation, *args)

    assert len(body.proposer_slashings) <= MAX_PROPOSER_SLASHINGS
    assert len(body.attester_slashings) <= MAX_ATTESTER_SLASHINGS_ELECTRA
    # [Modified in PQ:EIP8530]
    assert len(body.attestations) <= MAX_ATTESTATIONS_PQ
    # [New in PQ:RawSignatures]
    assert len(body.attestation_signatures) <= MAX_ATTESTATION_SIGNATURES_PER_BLOCK
    # [Modified in PQ:EIPXXXX]
    # Removed the voluntary exit limit
    # [Modified in PQ:EIP8530]
    # Removed the BLS to execution change limit
    # [Modified in PQ:EIP8530]
    # Removed the payload attestation limit

    for_ops(body.proposer_slashings, process_proposer_slashing)
    for_ops(body.attester_slashings, process_attester_slashing)
    for_ops(body.attestations, process_attestation, parent_slot)
    # [New in PQ:RawSignatures]
    process_attestation_signatures(state, body)
    # [Modified in PQ:EIPXXXX]
    # Removed `process_voluntary_exit`
    # [Modified in PQ:EIP8530]
    # Removed `process_bls_to_execution_change`
    # [Modified in PQ:EIP8530]
    # Removed `process_payload_attestation`
```

##### New `process_attestation_signatures`

*[New in PQ:RawSignatures]*

```python
def process_attestation_signatures(state: BeaconState, body: BeaconBlockBody) -> None:
    """
    Verify ``body.attestation_signatures``, one signature for each attester of
    each of the block's attestations, in order.
    """
    statements = []
    for attestation in body.attestations:
        statements.extend(get_attestation_statements(state, attestation))
    assert xmss_verify_statements(statements, body.attestation_signatures)
```

##### Modified `process_proposer_slashing`

*[Modified in PQ:EIP8530]*

```python
def process_proposer_slashing(state: BeaconState, proposer_slashing: ProposerSlashing) -> None:
    header_1 = proposer_slashing.signed_header_1.message
    header_2 = proposer_slashing.signed_header_2.message

    assert header_1.slot == header_2.slot
    assert header_1.proposer_index == header_2.proposer_index
    assert header_1 != header_2
    proposer = state.validators[header_1.proposer_index]
    assert is_slashable_validator(proposer, get_current_epoch(state))
    for signed_header in (proposer_slashing.signed_header_1, proposer_slashing.signed_header_2):
        domain = get_domain(
            state, DOMAIN_BEACON_PROPOSER, compute_epoch_at_slot(signed_header.message.slot)
        )
        signing_root = compute_signing_root(signed_header.message, domain)
        # [Modified in PQ:EIP8530]
        assert xmss_verify(proposer.pubkey, signing_root, signed_header.signature)

    slash_validator(state, header_1.proposer_index)
```

##### Attestations

###### Modified `process_attestation`

*[Modified in PQ:EIP8530]*

*Note*: An attestation no longer carries a signature, so
`process_attestation_signatures` verifies the signatures of all attestations in
the block instead.

*Note*: Each seat stands for an equal share of the whole active balance, so the
proposer is rewarded for an attester in proportion to the seats it holds in the
seat lists that count, and the proposer rewards of an epoch with full
participation match those of every active validator attesting. A same-slot
attester adds its seat weight in the dynasty in effect to the builder's payment.

```python
def process_attestation(
    state: BeaconState,
    attestation: Attestation,
    parent_slot: Slot,
) -> None:
    data = attestation.data
    assert data.target.epoch in (get_previous_epoch(state), get_current_epoch(state))
    assert data.target.epoch == compute_epoch_at_slot(data.slot)
    # [Modified in PQ:EIP8530]
    assert data.slot + MIN_ATTESTATION_INCLUSION_DELAY_PQ <= state.slot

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

    assert len(attestation.aggregation_bits) == committee_offset

    participation_flag_indices = get_attestation_participation_flag_indices(
        state, data, state.slot - data.slot, parent_slot
    )

    if data.target.epoch == get_current_epoch(state):
        current_epoch_target = True
        epoch_participation = state.current_epoch_participation
        payment = state.builder_pending_payments[SLOTS_PER_EPOCH + data.slot % SLOTS_PER_EPOCH]
    else:
        current_epoch_target = False
        epoch_participation = state.previous_epoch_participation
        payment = state.builder_pending_payments[data.slot % SLOTS_PER_EPOCH]

    # [New in PQ]
    seat_lists = get_seat_lists(state, data.target.epoch)
    seat_counts = [Uint64(0)] * len(state.validators)
    for seats in seat_lists:
        counts = get_seat_counts(state, seats, data.target.epoch)
        for index in range(len(state.validators)):
            seat_counts[index] += counts[index]
    seat_weights = get_seat_weights(state, seat_lists[-1], data.target.epoch)
    total_seats = max(Uint64(1), Uint64(sum(seat_counts)))
    active_increments = get_total_active_balance(state) // EFFECTIVE_BALANCE_INCREMENT
    total_base_reward = get_base_reward_per_increment(state) * active_increments

    proposer_reward_numerator = 0
    for index in get_attesting_indices(state, attestation):
        had_no_participation = epoch_participation[index] == 0b0000_0000
        will_set_new_flag = False
        # [New in PQ]
        seat_base_reward = total_base_reward * seat_counts[index] // total_seats

        for flag_index, weight in enumerate(PARTICIPATION_FLAG_WEIGHTS):
            if flag_index in participation_flag_indices and not has_flag(
                epoch_participation[index], flag_index
            ):
                epoch_participation[index] = add_flag(epoch_participation[index], flag_index)
                # [Modified in PQ]
                proposer_reward_numerator += seat_base_reward * weight
                will_set_new_flag = True

        if (
            will_set_new_flag
            and had_no_participation
            and is_attestation_same_slot(state, data)
            and payment.withdrawal.amount > 0
        ):
            # [Modified in PQ]
            payment.weight += seat_weights[index]

    proposer_reward_denominator = (
        (WEIGHT_DENOMINATOR - PROPOSER_WEIGHT) * WEIGHT_DENOMINATOR // PROPOSER_WEIGHT
    )
    proposer_reward = Gwei(proposer_reward_numerator // proposer_reward_denominator)
    increase_balance(state, get_beacon_proposer_index(state), proposer_reward)

    if current_epoch_target:
        state.builder_pending_payments[SLOTS_PER_EPOCH + data.slot % SLOTS_PER_EPOCH] = payment
    else:
        state.builder_pending_payments[data.slot % SLOTS_PER_EPOCH] = payment
```

##### Deposit requests

###### Modified `process_deposit_request`

*[Modified in PQ:EIP8205:EIP8530]*

```python
def process_deposit_request(state: BeaconState, deposit_request: DepositRequest) -> None:
    # [New in PQ:EIP8530]
    pubkey = compute_deposit_pubkey(deposit_request.pubkey)
    # [New in PQ:EIP8205]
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

###### Modified `get_validator_from_deposit`

*[Modified in PQ:EIP8530]*

```python
def get_validator_from_deposit(
    # [Modified in PQ:EIP8530]
    pubkey: XMSSPubkey,
    # [New in PQ:EIP8530]
    vrf_root: Root,
    withdrawal_credentials: Bytes32,
    amount: Gwei,
) -> Validator:
    validator = Validator(
        pubkey=pubkey,
        # [New in PQ:EIP8530]
        vrf_root=vrf_root,
        withdrawal_credentials=withdrawal_credentials,
        effective_balance=Gwei(0),
        slashed=Boolean(False),
        activation_eligibility_epoch=FAR_FUTURE_EPOCH,
        activation_epoch=FAR_FUTURE_EPOCH,
        exit_epoch=FAR_FUTURE_EPOCH,
        withdrawable_epoch=FAR_FUTURE_EPOCH,
    )

    max_effective_balance = get_max_effective_balance(validator)
    validator.effective_balance = min(
        amount - amount % EFFECTIVE_BALANCE_INCREMENT, max_effective_balance
    )

    return validator
```

###### Modified `add_validator_to_registry`

*[Modified in PQ:EIP8530]*

```python
def add_validator_to_registry(
    state: BeaconState,
    # [Modified in PQ:EIP8530]
    pubkey: XMSSPubkey,
    # [New in PQ:EIP8530]
    vrf_root: Root,
    withdrawal_credentials: Bytes32,
    amount: Gwei,
) -> None:
    index = get_index_for_new_validator(state)
    # [Modified in PQ:EIP8530]
    validator = get_validator_from_deposit(pubkey, vrf_root, withdrawal_credentials, amount)
    set_or_append_list(state.validators, index, validator)
    set_or_append_list(state.balances, index, amount)
    set_or_append_list(state.previous_epoch_participation, index, ParticipationFlags(0b0000_0000))
    set_or_append_list(state.current_epoch_participation, index, ParticipationFlags(0b0000_0000))
    set_or_append_list(state.inactivity_scores, index, Uint64(0))
```

##### Builder deposit requests

###### Modified `add_builder_to_registry`

*[Modified in PQ:EIP8530]*

```python
def add_builder_to_registry(
    state: BeaconState,
    # [Modified in PQ:EIP8530]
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

*[Modified in PQ:EIP8205:EIP8530]*

*Note*: Builder deposits carry no signature, so a deposit for a new builder is
not verified. A builder has no VRF root, so `request.signature` is ignored. The
builder of a legacy deposit initiates its exit at once, so the builder sweep
refunds its balance.

```python
def process_builder_deposit_request(state: BeaconState, request: BuilderDepositRequest) -> None:
    if not is_builder_withdrawal_credential(request.withdrawal_credentials):
        return

    # [New in PQ:EIP8530]
    pubkey = compute_deposit_pubkey(request.pubkey)
    # [New in PQ:EIP8205]
    preregistration = get_builder_preregistration(state, pubkey)
    if preregistration is not None:
        if request.withdrawal_credentials != preregistration.withdrawal_credentials:
            return
        remove_builder_preregistration(state, pubkey)

    builder_pubkeys = [builder.pubkey for builder in state.builders]
    # [Modified in PQ:EIP8530]
    if pubkey not in builder_pubkeys:
        # [New in PQ:EIP8530]
        builder_index = get_index_for_new_builder(state)
        add_builder_to_registry(
            state,
            # [Modified in PQ:EIP8530]
            pubkey,
            PAYLOAD_BUILDER_VERSION,
            ExecutionAddress(request.withdrawal_credentials[12:]),
            request.amount,
            state.slot,
        )
        # [New in PQ:EIP8530]
        if is_legacy_pubkey(request.pubkey):
            initiate_builder_exit(state, builder_index)
    else:
        # [Modified in PQ:EIP8530]
        builder_index = BuilderIndex(builder_pubkeys.index(pubkey))
        builder = state.builders[builder_index]

        if builder.withdrawable_epoch != FAR_FUTURE_EPOCH and builder.balance == 0:
            epoch = get_current_epoch(state)
            builder.withdrawable_epoch = epoch + MIN_BUILDER_WITHDRAWABILITY_DELAY

        builder.balance += request.amount
```

##### Builder exit requests

###### Modified `process_builder_exit_request`

*[Modified in PQ:EIP8530]*

```python
def process_builder_exit_request(state: BeaconState, request: BuilderExitRequest) -> None:
    # [New in PQ:EIP8530]
    pubkey = XMSSPubkey(request.pubkey[16:])
    builder_pubkeys = [builder.pubkey for builder in state.builders]
    # [Modified in PQ:EIP8530]
    if pubkey not in builder_pubkeys:
        return

    # [Modified in PQ:EIP8530]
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

*[Modified in PQ:EIP8530]*

*Note*: A full exit request for a parked validator can name it by the BLS public
key it had before the fork, as a legacy request, since withdrawal contracts that
send exit requests store that key. Any other legacy request is ignored.

```python
def process_withdrawal_request(state: BeaconState, withdrawal_request: WithdrawalRequest) -> None:
    amount = withdrawal_request.amount
    is_full_exit_request = amount == FULL_EXIT_REQUEST_AMOUNT

    if (
        len(state.pending_partial_withdrawals) == PENDING_PARTIAL_WITHDRAWALS_LIMIT
        and not is_full_exit_request
    ):
        return

    validator_pubkeys = [validator.pubkey for validator in state.validators]
    # [Modified in PQ]
    request_pubkey = compute_deposit_pubkey(withdrawal_request.validator_pubkey)
    if request_pubkey not in validator_pubkeys:
        return
    index = ValidatorIndex(validator_pubkeys.index(request_pubkey))
    validator = state.validators[index]

    has_correct_credential = has_execution_withdrawal_credential(validator)
    is_correct_source_address = (
        validator.withdrawal_credentials[12:] == withdrawal_request.source_address
    )
    if not (has_correct_credential and is_correct_source_address):
        return
    # [New in PQ]
    # A parked validator left the active set at the fork, so its full exit
    # consumes no churn
    if is_parked_validator(validator, get_current_epoch(state)):
        if is_full_exit_request:
            # Earlier than the end of the window, so it is no longer parked
            validator.withdrawable_epoch = min(
                Epoch(validator.withdrawable_epoch - 1),
                Epoch(get_current_epoch(state) + MIN_VALIDATOR_WITHDRAWABILITY_DELAY),
            )
        return
    # [New in PQ:EIP8530]
    if is_legacy_pubkey(withdrawal_request.validator_pubkey):
        return
    if not is_active_validator(validator, get_current_epoch(state)):
        return
    if validator.exit_epoch != FAR_FUTURE_EPOCH:
        return
    if get_current_epoch(state) < validator.activation_epoch + SHARD_COMMITTEE_PERIOD:
        return

    pending_balance_to_withdraw = get_pending_balance_to_withdraw(state, index)

    if is_full_exit_request:
        if pending_balance_to_withdraw == 0:
            initiate_validator_exit(state, index)
        return

    has_sufficient_effective_balance = validator.effective_balance >= MIN_ACTIVATION_BALANCE
    has_excess_balance = (
        state.balances[index] > MIN_ACTIVATION_BALANCE + pending_balance_to_withdraw
    )

    if (
        has_compounding_withdrawal_credential(validator)
        and has_sufficient_effective_balance
        and has_excess_balance
    ):
        to_withdraw = min(
            state.balances[index] - MIN_ACTIVATION_BALANCE - pending_balance_to_withdraw, amount
        )
        exit_queue_epoch = compute_exit_epoch_and_update_churn(state, to_withdraw)
        # [Modified in PQ]
        withdrawable_epoch = exit_queue_epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY_PQ
        state.pending_partial_withdrawals.append(
            PendingPartialWithdrawal(
                validator_index=index,
                amount=to_withdraw,
                withdrawable_epoch=withdrawable_epoch,
            )
        )
```

##### Execution-layer consolidation requests

###### Modified `is_valid_switch_to_compounding_request`

*[Modified in PQ:EIP8530]*

```python
def is_valid_switch_to_compounding_request(
    state: BeaconState,
    consolidation_request: ConsolidationRequest,
) -> bool:
    if consolidation_request.source_pubkey != consolidation_request.target_pubkey:
        return False

    # [Modified in PQ:EIP8530]
    source_pubkey = XMSSPubkey(consolidation_request.source_pubkey[16:])
    validator_pubkeys = [validator.pubkey for validator in state.validators]
    if source_pubkey not in validator_pubkeys:
        return False

    source_validator = state.validators[ValidatorIndex(validator_pubkeys.index(source_pubkey))]

    if source_validator.withdrawal_credentials[12:] != consolidation_request.source_address:
        return False

    if not has_eth1_withdrawal_credential(source_validator):
        return False

    current_epoch = get_current_epoch(state)
    if not is_active_validator(source_validator, current_epoch):
        return False

    if source_validator.exit_epoch != FAR_FUTURE_EPOCH:
        return False

    return True
```

###### Modified `process_consolidation_request`

*[Modified in PQ:EIP8530]*

```python
def process_consolidation_request(
    state: BeaconState,
    consolidation_request: ConsolidationRequest,
) -> None:
    # [New in PQ:EIP8530]
    if is_legacy_pubkey(consolidation_request.source_pubkey):
        return
    if is_legacy_pubkey(consolidation_request.target_pubkey):
        return

    if is_valid_switch_to_compounding_request(state, consolidation_request):
        validator_pubkeys = [validator.pubkey for validator in state.validators]
        # [Modified in PQ:EIP8530]
        request_source_pubkey = XMSSPubkey(consolidation_request.source_pubkey[16:])
        source_index = ValidatorIndex(validator_pubkeys.index(request_source_pubkey))
        switch_to_compounding_validator(state, source_index)
        return

    if consolidation_request.source_pubkey == consolidation_request.target_pubkey:
        return
    if len(state.pending_consolidations) == PENDING_CONSOLIDATIONS_LIMIT:
        return
    if get_consolidation_churn_limit(state) <= MIN_ACTIVATION_BALANCE:
        return

    validator_pubkeys = [validator.pubkey for validator in state.validators]
    # [Modified in PQ:EIP8530]
    request_source_pubkey = XMSSPubkey(consolidation_request.source_pubkey[16:])
    request_target_pubkey = XMSSPubkey(consolidation_request.target_pubkey[16:])
    if request_source_pubkey not in validator_pubkeys:
        return
    if request_target_pubkey not in validator_pubkeys:
        return
    source_index = ValidatorIndex(validator_pubkeys.index(request_source_pubkey))
    target_index = ValidatorIndex(validator_pubkeys.index(request_target_pubkey))
    source_validator = state.validators[source_index]
    target_validator = state.validators[target_index]

    has_correct_credential = has_execution_withdrawal_credential(source_validator)
    is_correct_source_address = (
        source_validator.withdrawal_credentials[12:] == consolidation_request.source_address
    )
    if not (has_correct_credential and is_correct_source_address):
        return

    if not has_compounding_withdrawal_credential(target_validator):
        return

    current_epoch = get_current_epoch(state)
    if not is_active_validator(source_validator, current_epoch):
        return
    if not is_active_validator(target_validator, current_epoch):
        return
    if source_validator.exit_epoch != FAR_FUTURE_EPOCH:
        return
    if target_validator.exit_epoch != FAR_FUTURE_EPOCH:
        return
    if current_epoch < source_validator.activation_epoch + SHARD_COMMITTEE_PERIOD:
        return
    if get_pending_balance_to_withdraw(state, source_index) > 0:
        return

    initiate_validator_consolidation(state, source_index, target_index)
```

##### Validator PQ registration requests

###### Modified `process_validator_pq_registration_request`

*[Modified in PQ]*

*Note*: A validator that did not register before the fork is exited at it, see
[the fork document](./fork.md). Until it becomes withdrawable it can still
rejoin with the same index and balance: its withdrawal address sends a PQ
registration, as before the fork, and the validator takes the registered XMSS
public key and VRF root and is activated as a new validator would be once its
eligibility is finalized. It earns nothing until it is active.

*Note*: The rejoin consumes no activation churn. A validator gets seat weight
only when a dynasty draws it into a seat, so a validator that becomes active
does not change the weight of any quorum, and the dynasty rotation alone bounds
how fast the seats change. Waiting for finality fixes the set of validators a
dynasty can draw before the RANDAO it draws with is known.

*Note*: A rejoin is refused while the proposer lookahead and PTC window computed
before the fork still assign duties, which the validator's new key could
otherwise perform before it is active.

*Note*: The request names the BLS public key the validator had before the fork,
from which its current XMSS public key was derived. The registration system
contract verifies a proof of possession of the registered XMSS public key, so
the request carries none. Pending deposits for the validator are renamed to its
new XMSS public key, so they still top it up.

```python
def process_validator_pq_registration_request(
    state: BeaconState, request: ValidatorPQRegistrationRequest
) -> None:
    """
    Let the validator that did not register for ``request.validator_pubkey``,
    and was exited at the fork, rejoin with the registered XMSS public key and
    VRF root, if it is not withdrawable yet.
    """
    validator_pubkeys = [validator.pubkey for validator in state.validators]
    legacy_pubkey = compute_legacy_xmss_pubkey(request.validator_pubkey)
    if legacy_pubkey not in validator_pubkeys:
        return
    index = ValidatorIndex(validator_pubkeys.index(legacy_pubkey))
    validator = state.validators[index]
    current_epoch = get_current_epoch(state)

    if not is_exited_by_fork(validator, current_epoch):
        return
    # Verify the duties assigned before the fork have passed
    if current_epoch <= PQ_FORK_EPOCH + MIN_SEED_LOOKAHEAD:
        return

    # Verify the request comes from the validator's withdrawal address
    if not has_execution_withdrawal_credential(validator):
        return
    if validator.withdrawal_credentials[12:] != request.source_address:
        return

    # Verify the XMSS public key is not in use
    pubkey = XMSSPubkey(request.pq_data[:32])
    if pubkey in validator_pubkeys:
        return
    if get_validator_preregistration(state, pubkey) is not None:
        return
    if is_pending_validator(state.pending_deposits, pubkey):
        return

    validator.pubkey = pubkey
    validator.vrf_root = Root(request.pq_data[32:])
    validator.activation_eligibility_epoch = current_epoch + 1
    validator.activation_epoch = FAR_FUTURE_EPOCH
    validator.exit_epoch = FAR_FUTURE_EPOCH
    validator.withdrawable_epoch = FAR_FUTURE_EPOCH
    for deposit_index, deposit in enumerate(state.pending_deposits):
        if compute_deposit_pubkey(deposit.pubkey) == legacy_pubkey:
            deposit.pubkey = Bytes48(XMSS_DEPOSIT_PREFIX + pubkey)
            state.pending_deposits[deposit_index] = deposit
```

##### Validator preregistration requests

###### New `process_validator_preregistration_request`

*[New in PQ:EIP8205]*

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

*[New in PQ:EIP8205]*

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

*[New in PQ:EIPXXXX]*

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

#### Parent execution payload

##### Modified `apply_parent_execution_payload`

*[Modified in PQ:EIP8205:EIP8530:EIPXXXX]*

*Note*: This function queues the builder payment, processes the parent's
execution requests, updates payload availability, and updates the latest block
hash. It is called by `process_parent_execution_payload` during block processing
and by the validator during block production before computing withdrawals.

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
    # [New in PQ:EIP8205]
    assert (
        len(requests.validator_preregistrations)
        <= MAX_VALIDATOR_PREREGISTRATION_REQUESTS_PER_PAYLOAD
    )
    # [New in PQ:EIP8205]
    assert (
        len(requests.builder_preregistrations) <= MAX_BUILDER_PREREGISTRATION_REQUESTS_PER_PAYLOAD
    )
    # [New in PQ:EIPXXXX]
    assert len(requests.voluntary_exits) <= MAX_VOLUNTARY_EXIT_REQUESTS_PER_PAYLOAD

    if parent_epoch == get_current_epoch(state):
        payment_index = SLOTS_PER_EPOCH + parent_slot % SLOTS_PER_EPOCH
        settle_builder_payment(state, payment_index)
    elif parent_epoch == get_previous_epoch(state):
        payment_index = parent_slot % SLOTS_PER_EPOCH
        settle_builder_payment(state, payment_index)
    elif parent_bid.value > 0:
        state.builder_pending_withdrawals.append(
            BuilderPendingWithdrawal(
                fee_recipient=parent_bid.fee_recipient,
                amount=parent_bid.value,
                builder_index=parent_bid.builder_index,
            )
        )

    def for_ops(operations: Sequence[Any], fn: Callable[[BeaconState, Any], None]) -> None:
        for operation in operations:
            fn(state, operation)

    for_ops(requests.deposits, process_deposit_request)
    for_ops(requests.withdrawals, process_withdrawal_request)
    for_ops(requests.consolidations, process_consolidation_request)
    for_ops(requests.builder_deposits, process_builder_deposit_request)
    for_ops(requests.builder_exits, process_builder_exit_request)
    # [Modified in PQ]
    for_ops(requests.validator_pq_registrations, process_validator_pq_registration_request)
    # [Modified in PQ:EIP8530]
    # Removed `process_builder_pq_registration_request`
    # [New in PQ:EIP8205]
    for_ops(requests.validator_preregistrations, process_validator_preregistration_request)
    # [New in PQ:EIP8205]
    for_ops(requests.builder_preregistrations, process_builder_preregistration_request)
    # [New in PQ:EIPXXXX]
    for_ops(requests.voluntary_exits, process_voluntary_exit_request)

    state.execution_payload_availability[parent_slot % SLOTS_PER_HISTORICAL_ROOT] = Boolean(True)
    state.latest_block_hash = parent_bid.block_hash
```

##### Modified `process_parent_execution_payload`

*[Modified in PQ:EIP8205:EIP8530:EIPXXXX]*

*Note*: The bid of a full parent from before the fork commits to the pre-fork
`ExecutionRequests`, so the parent's execution requests are checked against that
type.

```python
def process_parent_execution_payload(state: BeaconState, block: BeaconBlock) -> None:
    bid = block.body.signed_execution_payload_bid.message
    parent_bid = state.latest_execution_payload_bid
    requests = block.body.parent_execution_requests

    if bid.parent_block_hash != parent_bid.block_hash:
        assert requests == ExecutionRequests.empty()
        return

    # [Modified in PQ:EIP8530]
    if compute_epoch_at_slot(parent_bid.slot) < PQ_FORK_EPOCH:
        # [New in PQ:EIP8205]
        assert len(requests.validator_preregistrations) == 0
        assert len(requests.builder_preregistrations) == 0
        # [New in PQ:EIPXXXX]
        assert len(requests.voluntary_exits) == 0
        # [Modified in PQ:EIP8530]
        requests_root = compute_pre_fork_execution_requests_root(requests)
    else:
        requests_root = hash_tree_root(requests)
    assert requests_root == parent_bid.execution_requests_root
    apply_parent_execution_payload(state, requests)
```
