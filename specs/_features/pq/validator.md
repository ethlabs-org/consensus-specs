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
      - [Proof](#proof)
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
    - [Broadcast attestation](#broadcast-attestation)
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
| `LEAF_OFFSET_PTC_ATTESTER`               | `Uint64(2)` |
| `LEAF_OFFSET_PROPOSER_PREFERENCES`       | `Uint64(3)` |
| `LEAF_OFFSET_EXECUTION_PAYLOAD_ENVELOPE` | `Uint64(4)` |

*[Modified in PQ:NoAggregation]*

*Note*: Offset 1 held aggregates, which are removed. It stays unused, so that
the other offsets keep their leaves.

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

*[Modified in PQ:EIP8530:NoAggregation]*

Attestations are not aggregated on the network. The proposer builds the block's
attestations from the `SingleAttestation`s it received on the global
`beacon_attestation` topic, one `Attestation` for each `AttestationData`, with a
bit for each attester in the order of its committee, as an on chain aggregate
was built from network aggregates before. It passes the single attestations that
are valid for inclusion in the block, in order of priority, to
`compute_block_attestations`, which keeps the first single attestation of each
attester for each data, skips one whose attester is not in its committee in the
block's pre-state, and stops at the per-block limits.

```python
def compute_block_attestations(
    state: BeaconState,
    single_attestations: Sequence[SingleAttestation],
) -> tuple[Sequence[Attestation], AttestationProof]:
    """
    Return the attestations that ``single_attestations`` make up, in order of
    the first single attestation with each data, and the proof of their
    signatures for ``body.proof``.
    """
    max_signatures = MAX_STARK_PROOF_SIZE // XMSS_SIGNATURE_SIZE
    groups: dict[Root, dict[ValidatorIndex, SingleAttestation]] = {}
    signature_count = 0
    for single_attestation in single_attestations:
        if signature_count == max_signatures:
            break
        data = single_attestation.data
        committee_index = single_attestation.committee_index
        # Skip an attester that is not in its committee in ``state``, as when
        # its attestation was checked against another branch's shuffling
        if committee_index >= get_committee_count_per_slot(state, compute_epoch_at_slot(data.slot)):
            continue
        if single_attestation.attester_index not in get_beacon_committee(
            state, data.slot, committee_index
        ):
            continue
        data_root = hash_tree_root(data)
        if data_root not in groups:
            if len(groups) == MAX_ATTESTATIONS_PQ:
                continue
            groups[data_root] = {}
        group = groups[data_root]
        if single_attestation.attester_index not in group:
            group[single_attestation.attester_index] = single_attestation
            signature_count += 1

    attestations = []
    statements: list[XMSSAggregateStatement] = []
    signatures: list[list[XMSSSignature]] = []
    for group in groups.values():
        data = next(iter(group.values())).data
        committee_indices = sorted({single.committee_index for single in group.values()})
        aggregation_bits = []
        for committee_index in committee_indices:
            committee = get_beacon_committee(state, data.slot, committee_index)
            committee_signatures = []
            for validator_index in committee:
                single = group.get(validator_index)
                aggregation_bits.append(single is not None)
                if single is not None:
                    committee_signatures.append(single.signature)
            signatures.append(committee_signatures)
        attestation = Attestation(
            aggregation_bits=AggregationBits(data=aggregation_bits),
            data=data,
            committee_bits=CommitteeBits(
                data=[index in committee_indices for index in range(MAX_COMMITTEES_PER_SLOT_PQ)]
            ),
        )
        attestations.append(attestation)
        statements.extend(get_attestation_statements(state, attestation))
    return attestations, stark_prove_aggregates(statements, signatures)
```

The proposer sets `body.attestations` and `body.proof` to the attestations and
proof that `compute_block_attestations` returns. The proof holds the signatures
in the order of the statements that `process_stark` checks: attestations in
block order, committees in index order within each, and attesters in committee
order within each committee.

A block holds at most `MAX_ATTESTATIONS_PQ` attestations, one per data, and
`MAX_STARK_PROOF_SIZE // XMSS_SIGNATURE_SIZE` signatures. After missed slots,
the single attestations of several slots wait for one block and can exceed these
limits. A signature costs the same block space whatever it earns, so the
proposer orders the single attestations by the reward they bring:

1. Those of attesters that the chain does not yet credit for the data's target
   epoch with the flags the attestation would earn come first. Others earn
   nothing, and the proposer leaves them out.
2. Among those, the previous slot's come first, since only they earn the head
   flag, then those still timely for the source flag, then the rest, those with
   a target in the previous epoch first, since they all leave the includable
   range at the next epoch boundary.
3. Within a slot, data with more attesters comes first, so the attestation limit
   leaves out the fewest signatures.

##### Proof

*[Modified in PQ:NoAggregation]*

`compute_block_attestations` proves the signatures of `body.attestations` with
`stark_prove_aggregates`, so the proposer does not merge proofs.

##### Voluntary exits

*[Modified in PQ:EIPXXXX]*

The block body no longer has `voluntary_exits`. To exit, a validator signs its
exit at a reserved leaf and submits it with the signature to the system
contract, which verifies the signature and emits a `VoluntaryExitRequest`
without it. Anyone can submit a signed exit, not only the validator's withdrawal
address.

*Note*: While a validator holds a seat of the newest dynasty, its exit is
postponed each epoch, so its `exit_epoch` and `withdrawable_epoch` can move
later than first set, for up to a full turnover of the seats (at most
`SEAT_ROTATION_QUOTIENT + 1` dynasties) and for as long as finality stalls. The
validator keeps its duties until it reaches its current `exit_epoch`, and should
read it again from the state rather than stop at the first one. This applies to
an exit from an execution layer request and to an ejection too.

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

#### Broadcast attestation

*[Modified in PQ:NoAggregation]*

The validator publishes its `SingleAttestation` to the global
`beacon_attestation` topic `get_attestation_due_ms()` milliseconds into the
slot. There are no attestation subnets, so it subscribes to no subnets, and
`compute_subnet_for_attestation` is removed. Validators no longer aggregate
attestations.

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
