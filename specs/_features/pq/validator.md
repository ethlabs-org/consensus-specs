# PQ -- Honest Validator

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Constants](#constants)
  - [Misc](#misc)
  - [XMSS](#xmss)
  - [XMSS leaf offsets](#xmss-leaf-offsets)
- [Helpers](#helpers)
  - [New `compute_xmss_attestation_leaf_index`](#new-compute_xmss_attestation_leaf_index)
  - [New `compute_xmss_leaf_index`](#new-compute_xmss_leaf_index)
- [Becoming a validator](#becoming-a-validator)
  - [Initialization](#initialization)
    - [VRF tree](#vrf-tree)
      - [New `compute_vrf_secret`](#new-compute_vrf_secret)
      - [New `compute_vrf_node`](#new-compute_vrf_node)
      - [New `compute_vrf_root`](#new-compute_vrf_root)
      - [New `compute_vrf_proof`](#new-compute_vrf_proof)
    - [XMSS public key](#xmss-public-key)
  - [Preregister](#preregister)
  - [Submit deposit](#submit-deposit)
- [Validator assignments](#validator-assignments)
  - [Modified `get_committee_assignment`](#modified-get_committee_assignment)
- [Beacon chain responsibilities](#beacon-chain-responsibilities)
  - [Block and sidecar proposal](#block-and-sidecar-proposal)
    - [Broadcasting `SignedProposerPreferences`](#broadcasting-signedproposerpreferences)
    - [Constructing the `BeaconBlockBody`](#constructing-the-beaconblockbody)
      - [Randao reveal](#randao-reveal)
      - [Attestations](#attestations)
      - [Attestation signatures](#attestation-signatures)
      - [Voluntary exits](#voluntary-exits)
      - [Sync committee](#sync-committee)
      - [BLS to execution changes](#bls-to-execution-changes)
      - [Payload attestations](#payload-attestations)
      - [Signed execution payload bid](#signed-execution-payload-bid)
      - [Parent execution requests](#parent-execution-requests)
      - [Execution requests](#execution-requests)
    - [Packaging into a `SignedBeaconBlock`](#packaging-into-a-signedbeaconblock)
      - [State root](#state-root)
      - [Signature](#signature)
  - [Attesting](#attesting)
    - [Construct attestation](#construct-attestation)
      - [Signature](#signature-1)
    - [Attestation subnet](#attestation-subnet)
      - [Modified `compute_subnet_for_attestation`](#modified-compute_subnet_for_attestation)
    - [Attestation subnet subscription](#attestation-subnet-subscription)
  - [Attestation aggregation](#attestation-aggregation)
  - [Sync committees](#sync-committees)
  - [Payload timeliness attestation](#payload-timeliness-attestation)
    - [Constructing the `PayloadAttestationMessage`](#constructing-the-payloadattestationmessage)
- [Protection best practices](#protection-best-practices)

<!-- mdformat-toc end -->

## Introduction

This document represents the changes to be made in the code of an "honest
validator" to implement PQ.

Validators sign with leanXMSS instead of BLS. Every message is signed at the
leaf that `compute_xmss_leaf_index` assigns to its slot and type, except an
attestation, which is signed at the leaf that
`compute_xmss_attestation_leaf_index` assigns to its target epoch, and a message
without a leaf of its own, such as a voluntary exit, which is signed at a
reserved leaf, see [Protection best practices](#protection-best-practices).

## Constants

### Misc

*[New in PQ:EIP8530]*

| Name                | Value           |
| ------------------- | --------------- |
| `VRF_SECRET_DOMAIN` | `b"VRF_SECRET"` |

### XMSS

*[New in PQ:EIP8530]*

| Name                      | Value                             |
| ------------------------- | --------------------------------- |
| `XMSS_RESERVED_LEAVES`    | `Uint64(2**15)` (= 32,768)        |
| `XMSS_ATTESTATION_LEAVES` | `Uint64(2**29)` (= 536,870,912)   |
| `XMSS_BUILDER_BID_LEAVES` | `Uint64(2**30)` (= 1,073,741,824) |
| `XMSS_LEAVES_PER_SLOT`    | `Uint64(2**3)` (= 8)              |

### XMSS leaf offsets

*[New in PQ:EIP8530]*

| Name                                     | Value       |
| ---------------------------------------- | ----------- |
| `LEAF_OFFSET_BEACON_PROPOSER`            | `Uint64(0)` |
| `LEAF_OFFSET_AGGREGATE_AND_PROOF`        | `Uint64(1)` |
| `LEAF_OFFSET_PTC_ATTESTER`               | `Uint64(2)` |
| `LEAF_OFFSET_PROPOSER_PREFERENCES`       | `Uint64(3)` |
| `LEAF_OFFSET_EXECUTION_PAYLOAD_ENVELOPE` | `Uint64(4)` |

*Note*: Attestations are not aggregated, so no message is signed at
`LEAF_OFFSET_AGGREGATE_AND_PROOF`. The offset keeps its value, so the leaf
layout matches EIP-8530's.

## Helpers

### New `compute_xmss_attestation_leaf_index`

*[New in PQ:EIP8530]*

*Note*: The attestation leaves follow the `XMSS_RESERVED_LEAVES` reserved
leaves. They hold one attestation per target epoch, since a validator that
attests twice for the same target epoch is slashed for a double vote.

```python
def compute_xmss_attestation_leaf_index(epoch: Epoch) -> Uint64:
    """
    Return the XMSS leaf at which an attestation is signed for target ``epoch``.
    """
    return Uint64(XMSS_RESERVED_LEAVES + epoch)
```

### New `compute_xmss_leaf_index`

*[New in PQ:EIP8530]*

```python
def compute_xmss_leaf_index(slot: Slot, leaf_offset: Uint64) -> Uint64:
    """
    Return the XMSS leaf at which a message of the type given by ``leaf_offset``
    is signed for ``slot``.
    """
    return Uint64(
        XMSS_RESERVED_LEAVES
        + XMSS_ATTESTATION_LEAVES
        + XMSS_BUILDER_BID_LEAVES
        + slot * XMSS_LEAVES_PER_SLOT
        + leaf_offset
    )
```

## Becoming a validator

### Initialization

#### VRF tree

*[New in PQ:EIP8530]*

A validator's VRF seed, `vrf_seed`, is a secret 32-byte value from which its VRF
tree is derived. It must be securely generated and kept secret, since anyone who
learns it can compute the validator's future RANDAO reveals.

The VRF seed is independent of the validator's XMSS private key. A validator's
VRF root cannot be changed, so the validator must keep its VRF seed for as long
as it validates and take it along when it moves to another client. A tree
derived from any other seed has a different root, so its proofs fail
verification and the validator's blocks are invalid.

The VRF tree is a Merkle tree of depth `VRF_TREE_DEPTH`, hashed with
`keccak256`, with one leaf for each slot. The leaf at index `slot` commits to
the validator's secret for the slot, `compute_vrf_secret(vrf_seed, slot)`. A
validator's VRF root is the root of its VRF tree, `compute_vrf_root(vrf_seed)`.
Its VRF proof for a slot, `compute_vrf_proof(vrf_seed, slot)`, is the secret for
the slot followed by the leaf's Merkle branch. It reveals the proof as its
RANDAO reveal when it proposes. The branch holds only commitments, so it reveals
no other secret. The tree is fixed in advance, so a validator cannot grind its
proofs, and nobody can predict them before they are revealed.

##### New `compute_vrf_secret`

*[New in PQ:EIP8530]*

```python
def compute_vrf_secret(vrf_seed: Bytes32, index: Uint64) -> Bytes32:
    """
    Return the secret for ``index`` of the VRF tree derived from ``vrf_seed``.
    """
    return keccak256(VRF_SECRET_DOMAIN + vrf_seed + uint_to_bytes(index))
```

##### New `compute_vrf_node`

*[New in PQ:EIP8530]*

```python
def compute_vrf_node(vrf_seed: Bytes32, height: Uint64, index: Uint64) -> Bytes32:
    """
    Return the node at ``index`` among the nodes ``height`` levels above the
    leaves of the VRF tree derived from ``vrf_seed``.
    """
    if height == 0:
        return compute_vrf_leaf(compute_vrf_secret(vrf_seed, index), index)
    left = compute_vrf_node(vrf_seed, height - 1, 2 * index)
    right = compute_vrf_node(vrf_seed, height - 1, 2 * index + 1)
    return keccak256(left + right)
```

##### New `compute_vrf_root`

*[New in PQ:EIP8530]*

```python
def compute_vrf_root(vrf_seed: Bytes32) -> Root:
    """
    Return the root of the VRF tree derived from ``vrf_seed``.
    """
    return Root(compute_vrf_node(vrf_seed, VRF_TREE_DEPTH, Uint64(0)))
```

##### New `compute_vrf_proof`

*[New in PQ:EIP8530]*

```python
def compute_vrf_proof(vrf_seed: Bytes32, slot: Slot) -> VRFProof:
    """
    Return the secret for ``slot`` of the VRF tree derived from ``vrf_seed``,
    followed by the Merkle branch of the leaf at index ``slot``.
    """
    branch = [
        compute_vrf_node(vrf_seed, Uint64(height), Uint64((slot // 2**height) ^ 1))
        for height in range(VRF_TREE_DEPTH)
    ]
    return VRFProof(data=[compute_vrf_secret(vrf_seed, Uint64(slot))] + branch)
```

#### XMSS public key

*[New in PQ:EIP8530]*

A validator's XMSS private key, `privkey`, is a 32-byte seed from which its
leanXMSS key is derived. It must be securely generated along with the resultant
XMSS public key. This `privkey` must be "hot", that is, constantly available to
sign data throughout the lifetime of the validator.

### Preregister

*[New in PQ:EIP8205]*

A deposit carries no signature, so anyone who sees the first deposit for a new
XMSS public key before it is included could get in first with a deposit of their
own withdrawal credentials and VRF root. To prevent this, a validator first
preregisters, binding its XMSS public key to its withdrawal credentials and VRF
root. It signs the binding at a reserved leaf and submits it with the signature
to the system contract, which verifies the signature and emits a
`ValidatorPreregistrationRequest` without it.

The validator waits until its binding is in `state.validator_preregistrations`,
then submits its deposit before the binding's `expiry_epoch`. If the binding is
not stored, a deposit for the key may already be pending, so the validator
generates a new key and preregisters that one instead.

To renew an expired binding, the validator resubmits the same request after the
binding's `expiry_epoch`. To change its binding, it generates a new key, since
anyone can resubmit the old binding once it expires.

### Submit deposit

*[Modified in PQ:EIP8530]*

After the upgrade, a deposit carries no signature. Its `pubkey` is
`XMSS_DEPOSIT_PREFIX`, 16 zero bytes, followed by the validator's XMSS public
key, and its `signature` holds the validator's VRF root followed by 64 zero
bytes. A deposit whose XMSS public key is already in `state.validators` tops up
that validator. While the key has a validator preregistration, a deposit for it
is discarded unless its withdrawal credentials and VRF root match the binding.

*Note*: A deposit whose `pubkey` does not start with 16 zero bytes is treated as
a legacy deposit, so the validator it creates is exited at once.

## Validator assignments

### Modified `get_committee_assignment`

*[Modified in PQ:EIP8530]*

*Note*: The body is unchanged, but each slot now has at most
`X_MAX_COMMITTEE_COUNT_PER_SLOT` committees, so a validator's committee and
committee index may differ. Committees hold only seat holders, so a validator
without a seat in the epoch has no assignment and does not attest. It still
proposes, serves on the payload timeliness committee and is paid, and it should
check its assignment each epoch, since a new dynasty can give it a seat from
`state.dynasty_start_epoch`.

<!-- eth_consensus_specs: skip -->

```python
def get_committee_assignment(
    state: BeaconState,
    epoch: Epoch,
    validator_index: ValidatorIndex,
) -> tuple[Sequence[ValidatorIndex], CommitteeIndex, Slot] | None:
    """
    Return the committee assignment in the ``epoch`` for ``validator_index``.
    ``assignment`` returned is a tuple of the following form:
        * ``assignment[0]`` is the list of validators in the committee
        * ``assignment[1]`` is the index to which the committee is assigned
        * ``assignment[2]`` is the slot at which the committee is assigned
    Return None if no assignment.
    """
    next_epoch = get_current_epoch(state) + 1
    assert epoch <= next_epoch

    start_slot = compute_start_slot_at_epoch(epoch)
    # [Modified in PQ:EIP8530]
    committee_count_per_slot = get_committee_count_per_slot(state, epoch)
    for slot in range(start_slot, start_slot + SLOTS_PER_EPOCH):
        for index in range(committee_count_per_slot):
            committee = get_beacon_committee(state, Slot(slot), CommitteeIndex(index))
            if validator_index in committee:
                return committee, CommitteeIndex(index), Slot(slot)
    return None
```

## Beacon chain responsibilities

All validator responsibilities remain unchanged other than those noted below.

### Block and sidecar proposal

#### Broadcasting `SignedProposerPreferences`

*[Modified in PQ:EIP8530]*

*Note*: Preferences for a proposal slot are always signed at the same leaf. A
validator MUST NOT sign two different preferences for the same proposal slot,
even if the dependent root changes.

```python
def get_signed_proposer_preferences(
    store: Store,
    state: BeaconState,
    head_root: Root,
    proposal_slot: Slot,
    validator_index: ValidatorIndex,
    fee_recipient: ExecutionAddress,
    target_gas_limit: Uint64,
    # [Modified in PQ:EIP8530]
    privkey: Bytes32,
) -> SignedProposerPreferences:
    proposal_epoch = compute_epoch_at_slot(proposal_slot)
    dependent_root = get_shuffling_dependent_root(store, head_root, proposal_epoch)
    preferences = ProposerPreferences(
        dependent_root=dependent_root,
        proposal_slot=proposal_slot,
        validator_index=validator_index,
        fee_recipient=fee_recipient,
        target_gas_limit=target_gas_limit,
    )
    domain = compute_domain(
        DOMAIN_PROPOSER_PREFERENCES,
        compute_fork_version(proposal_epoch),
        state.genesis_validators_root,
    )
    signing_root = compute_signing_root(preferences, domain)
    # [New in PQ:EIP8530]
    leaf_index = compute_xmss_leaf_index(proposal_slot, LEAF_OFFSET_PROPOSER_PREFERENCES)
    # [Modified in PQ:EIP8530]
    signature = xmss_sign(privkey, leaf_index, signing_root)
    return SignedProposerPreferences(message=preferences, signature=signature)
```

#### Constructing the `BeaconBlockBody`

##### Randao reveal

*[Modified in PQ:EIP8530]*

Set `block.body.randao_reveal` to `compute_vrf_proof(vrf_seed, block.slot)`, the
proposer's VRF proof for `block.slot`.

##### Attestations

*[Modified in PQ:RawSignatures]*

The proposer packs the `SingleAttestation`s it received with equal data, from
any committees of the slot, into one attestation with
`compute_on_chain_attestation`, which also returns the signatures of its
attesters in the order of its aggregation bits:

```python
def compute_on_chain_attestation(
    state: BeaconState,
    single_attestations: Sequence[SingleAttestation],
) -> tuple[Attestation, Sequence[XMSSSignature]]:
    """
    Return the attestation of ``single_attestations``, which share their data,
    and the signatures of its attesters in the order of its aggregation bits.
    """
    data = single_attestations[0].data
    signatures_by_attester: dict[ValidatorIndex, XMSSSignature] = {}
    for single_attestation in single_attestations:
        assert single_attestation.data == data
        signatures_by_attester[single_attestation.attester_index] = single_attestation.signature

    aggregation_bits: list[bool] = []
    signatures: list[XMSSSignature] = []
    committee_flags = [False] * MAX_COMMITTEES_PER_SLOT_PQ
    committees_per_slot = get_committee_count_per_slot(state, data.target.epoch)
    for index in range(committees_per_slot):
        committee = get_beacon_committee(state, data.slot, CommitteeIndex(index))
        bits = [validator_index in signatures_by_attester for validator_index in committee]
        if not any(bits):
            continue
        committee_flags[index] = True
        aggregation_bits.extend(bits)
        for validator_index in committee:
            if validator_index in signatures_by_attester:
                signatures.append(signatures_by_attester[validator_index])

    attestation = Attestation(
        aggregation_bits=AggregationBits(data=aggregation_bits),
        data=data,
        committee_bits=CommitteeBits(data=committee_flags),
    )
    return attestation, signatures
```

A block carries at most `MAX_ATTESTATION_SIGNATURES_PER_BLOCK` signatures and
`MAX_ATTESTATIONS_PQ` attestations. When the votes it could include exceed
these, the proposer prefers the votes that earn it the most reward per
signature. Each signature costs the same, and a vote earns in proportion to the
seats its validator holds and to the flags it can still earn: every flag for the
previous slot's votes, source and target within
`integer_squareroot(SLOTS_PER_EPOCH)` slots, and target alone after that. Among
votes that earn the same, the older ones go first, since their target epoch
leaves the includable range first. The proposer can split the attesters of one
data over several attestations to fit the cap.

##### Attestation signatures

*[New in PQ:RawSignatures]*

The proposer sets `body.attestation_signatures` to the signatures that
`compute_on_chain_attestation` returned for each of `body.attestations`, in the
order of the attestations. `process_attestation_signatures` then verifies them
against the statements that `get_attestation_statements` lists for the same
attestations.

##### Voluntary exits

*[Modified in PQ:EIPXXXX]*

The block body no longer has `voluntary_exits`. To exit, a validator signs its
exit at a reserved leaf and submits it with the signature to the system
contract, which verifies the signature and emits a `VoluntaryExitRequest`
without it. Anyone can submit a signed exit, not only the validator's withdrawal
address.

##### Sync committee

*[Modified in PQ:EIP8530]*

Sync committees are removed in PQ, so the block body no longer has a
`sync_aggregate`.

##### BLS to execution changes

*[Modified in PQ:EIP8530]*

`BLSToExecutionChange` is disabled in PQ, so the block body no longer has
`bls_to_execution_changes`.

##### Payload attestations

*[Modified in PQ:EIP8530]*

The block body no longer has `payload_attestations`, so the proposer does not
aggregate payload attestation messages.

##### Signed execution payload bid

*[Modified in PQ:EIP8530]*

For self-builds, the signature MUST be the empty `XMSSSignature()`, which is all
zero bytes, and the `bid.value` MUST be zero. All other conditions on
`signed_execution_payload_bid` are unchanged.

##### Parent execution requests

*[Modified in PQ:EIP8530]*

When building on a full parent from before the fork,
`store.payloads[head.root].execution_requests` has the Heze `ExecutionRequests`
type. The proposer converts it to the PQ type by copying its request lists and
leaving the preregistration and voluntary exit request lists empty, both for
`parent_execution_requests` and for the call to `apply_parent_execution_payload`
in `prepare_execution_payload`.

##### Execution requests

*[Modified in PQ:EIP8205:EIPXXXX]*

*Note*: The function `get_execution_requests` is modified to parse validator
preregistration, builder preregistration, and voluntary exit requests.

```python
def get_execution_requests(execution_requests_list: Sequence[bytes]) -> ExecutionRequests:
    deposits = DepositRequests()
    withdrawals = WithdrawalRequests()
    consolidations = ConsolidationRequests()
    builder_deposits = BuilderDepositRequests()
    builder_exits = BuilderExitRequests()
    validator_pq_registrations = ValidatorPQRegistrationRequests()
    builder_pq_registrations = BuilderPQRegistrationRequests()
    # [New in PQ:EIP8205]
    validator_preregistrations = ValidatorPreregistrationRequests()
    # [New in PQ:EIP8205]
    builder_preregistrations = BuilderPreregistrationRequests()
    # [New in PQ:EIPXXXX]
    voluntary_exits = VoluntaryExitRequests()

    request_types = [
        DEPOSIT_REQUEST_TYPE,
        WITHDRAWAL_REQUEST_TYPE,
        CONSOLIDATION_REQUEST_TYPE,
        BUILDER_DEPOSIT_REQUEST_TYPE,
        BUILDER_EXIT_REQUEST_TYPE,
        VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE,
        BUILDER_PQ_REGISTRATION_REQUEST_TYPE,
        # [New in PQ:EIP8205]
        VALIDATOR_PREREGISTRATION_REQUEST_TYPE,
        # [New in PQ:EIP8205]
        BUILDER_PREREGISTRATION_REQUEST_TYPE,
        # [New in PQ:EIPXXXX]
        VOLUNTARY_EXIT_REQUEST_TYPE,
    ]

    prev_request_type = None
    for request in execution_requests_list:
        request_type, request_data = request[0:1], request[1:]

        assert request_type in request_types
        assert len(request_data) != 0
        assert prev_request_type is None or prev_request_type < request_type
        prev_request_type = request_type

        if request_type == DEPOSIT_REQUEST_TYPE:
            deposits = ssz_deserialize(DepositRequests, request_data)
        elif request_type == WITHDRAWAL_REQUEST_TYPE:
            withdrawals = ssz_deserialize(WithdrawalRequests, request_data)
        elif request_type == CONSOLIDATION_REQUEST_TYPE:
            consolidations = ssz_deserialize(ConsolidationRequests, request_data)
        elif request_type == BUILDER_DEPOSIT_REQUEST_TYPE:
            builder_deposits = ssz_deserialize(BuilderDepositRequests, request_data)
        elif request_type == BUILDER_EXIT_REQUEST_TYPE:
            builder_exits = ssz_deserialize(BuilderExitRequests, request_data)
        elif request_type == VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE:
            validator_pq_registrations = ssz_deserialize(
                ValidatorPQRegistrationRequests, request_data
            )
        elif request_type == BUILDER_PQ_REGISTRATION_REQUEST_TYPE:
            builder_pq_registrations = ssz_deserialize(BuilderPQRegistrationRequests, request_data)
        # [New in PQ:EIP8205]
        elif request_type == VALIDATOR_PREREGISTRATION_REQUEST_TYPE:
            validator_preregistrations = ssz_deserialize(
                ValidatorPreregistrationRequests, request_data
            )
        # [New in PQ:EIP8205]
        elif request_type == BUILDER_PREREGISTRATION_REQUEST_TYPE:
            builder_preregistrations = ssz_deserialize(BuilderPreregistrationRequests, request_data)
        # [New in PQ:EIPXXXX]
        elif request_type == VOLUNTARY_EXIT_REQUEST_TYPE:
            voluntary_exits = ssz_deserialize(VoluntaryExitRequests, request_data)

    return ExecutionRequests(
        deposits=deposits,
        withdrawals=withdrawals,
        consolidations=consolidations,
        builder_deposits=builder_deposits,
        builder_exits=builder_exits,
        validator_pq_registrations=validator_pq_registrations,
        builder_pq_registrations=builder_pq_registrations,
        # [New in PQ:EIP8205]
        validator_preregistrations=validator_preregistrations,
        # [New in PQ:EIP8205]
        builder_preregistrations=builder_preregistrations,
        # [New in PQ:EIPXXXX]
        voluntary_exits=voluntary_exits,
    )
```

#### Packaging into a `SignedBeaconBlock`

##### State root

*[Modified in PQ:EIP8530]*

```python
def compute_new_state_root(state: BeaconState, block: BeaconBlock) -> Root:
    temp_state: BeaconState = state.copy()
    # [Modified in PQ:EIP8530]
    signed_block = SignedBeaconBlock(message=block, signature=XMSSSignature())
    state_transition(temp_state, signed_block, validate_result=False)
    return hash_tree_root(temp_state)
```

##### Signature

*[Modified in PQ:EIP8530]*

`signed_block = SignedBeaconBlock(message=block, signature=block_signature)`,
where `block_signature` is obtained from:

```python
def get_block_signature(
    state: BeaconState,
    block: BeaconBlock,
    # [Modified in PQ:EIP8530]
    privkey: Bytes32,
) -> XMSSSignature:
    domain = get_domain(state, DOMAIN_BEACON_PROPOSER, compute_epoch_at_slot(block.slot))
    signing_root = compute_signing_root(block, domain)
    # [New in PQ:EIP8530]
    leaf_index = compute_xmss_leaf_index(block.slot, LEAF_OFFSET_BEACON_PROPOSER)
    # [Modified in PQ:EIP8530]
    return xmss_sign(privkey, leaf_index, signing_root)
```

### Attesting

#### Construct attestation

##### Signature

*[Modified in PQ:EIP8530]*

An attestation carries no signature. The validator broadcasts it as a
`SingleAttestation`, whose `signature` is obtained from:

```python
def get_attestation_signature(
    state: BeaconState,
    attestation_data: AttestationData,
    # [Modified in PQ:EIP8530]
    privkey: Bytes32,
) -> XMSSSignature:
    domain = get_domain(state, DOMAIN_BEACON_ATTESTER, attestation_data.target.epoch)
    signing_root = compute_signing_root(attestation_data, domain)
    # [New in PQ:EIP8530]
    leaf_index = compute_xmss_attestation_leaf_index(attestation_data.target.epoch)
    # [Modified in PQ:EIP8530]
    return xmss_sign(privkey, leaf_index, signing_root)
```

#### Attestation subnet

##### Modified `compute_subnet_for_attestation`

*[Modified in PQ:EIP8530]*

```python
def compute_subnet_for_attestation(
    committees_per_slot: Uint64,
    slot: Slot,
    committee_index: CommitteeIndex,
) -> SubnetID:
    """
    Compute the correct subnet for an attestation.
    """
    slots_since_epoch_start = Uint64(slot % SLOTS_PER_EPOCH)
    committees_since_epoch_start = committees_per_slot * slots_since_epoch_start

    # [Modified in PQ:EIP8530]
    return SubnetID((committees_since_epoch_start + committee_index) % ATTESTATION_SUBNET_COUNT_PQ)
```

#### Attestation subnet subscription

*[New in PQ:RawSignatures]*

No topic carries aggregates, so a node sees each slot's votes on the attestation
subnets it subscribes to, and the rest only when the next block includes them.

- A validator that proposes in an epoch MUST subscribe to every attestation
  subnet from the start of the previous epoch until its slot, so that it
  receives the votes it includes. `state.proposer_lookahead` gives the proposers
  in time.
- A node with attached validators SHOULD subscribe to every attestation subnet.
  Without it, proposer boost lets a proposer reorg timely blocks, see
  [fork choice](./fork-choice.md#introduction). A node that receives `N`
  attestations per slot on all subnets takes in about
  `N * (144 + XMSS_SIGNATURE_SIZE)` unique bytes per slot, times the copy factor
  of its gossip mesh.

Proposers are drawn from all active validators, so a proposer subscribes whether
or not it holds a seat. With `SEAT_COUNT` of 10,000, a slot has about 255 to 313
attesters in one or two committees, so its votes travel on one or two subnets,
and a node on two of them sees none of most slots' votes. A node on every subnet
takes in about 0.65 to 0.80 MB of unique bytes per slot with 2,404-byte
signatures, less than the block of a 64k validator set without seats.

### Attestation aggregation

*[Modified in PQ:RawSignatures]*

Attestations are not aggregated, so validators have no aggregation duties.

### Sync committees

*[Modified in PQ:EIP8530]*

Sync committees are removed in PQ, so validators have no sync committee duties.

### Payload timeliness attestation

*Note*: A validator looks up its PTC assignments in `PQ_FORK_EPOCH` with
`get_ptc_assignment` on the upgraded PQ state. On a state from before the fork
it would find positions up to `PTC_SIZE`, while only the first `PTC_SIZE_PQ`
members of each committee stay in it.

#### Constructing the `PayloadAttestationMessage`

*[Modified in PQ:EIP8530]*

```python
def get_payload_attestation_message_signature(
    state: BeaconState,
    attestation: PayloadAttestationMessage,
    # [Modified in PQ:EIP8530]
    privkey: Bytes32,
) -> XMSSSignature:
    domain = get_domain(state, DOMAIN_PTC_ATTESTER, compute_epoch_at_slot(attestation.data.slot))
    signing_root = compute_signing_root(attestation.data, domain)
    # [New in PQ:EIP8530]
    leaf_index = compute_xmss_leaf_index(attestation.data.slot, LEAF_OFFSET_PTC_ATTESTER)
    # [Modified in PQ:EIP8530]
    return xmss_sign(privkey, leaf_index, signing_root)
```

## Protection best practices

*[Modified in PQ:EIP8530]*

An XMSS key MUST NOT sign two different messages at the same leaf, because that
exposes the leaf and lets others forge signatures at it. A validator client
SHOULD therefore extend its slashing protection to every message it signs. It
keeps a local record of the signing root signed at each leaf, refuses to sign a
different signing root at a recorded leaf, and records each new signing root
before signing it. Like the slashing protection database, this record must
survive restarts and move with the key.

A message without a leaf of its own, such as a voluntary exit, is signed at a
reserved leaf, one of the first `XMSS_RESERVED_LEAVES` leaves. The signer MUST
use each reserved leaf at most once, for example by allocating them in
increasing order. The record must include the leaf of the key's preregistration,
which is signed before the validator exists.
