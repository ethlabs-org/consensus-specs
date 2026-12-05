# EIP8453 -- The Beacon Chain

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Types](#types)
  - [New `AttestationCommittee`](#new-attestationcommittee)
  - [New `AttestationCommitteeBits`](#new-attestationcommitteebits)
  - [New `EffectiveBalanceIncrements`](#new-effectivebalanceincrements)
  - [New `FinalityRewardHistory`](#new-finalityrewardhistory)
  - [New `Dynasty`](#new-dynasty)
  - [New `ACWeights`](#new-acweights)
  - [New `DynastyWeights`](#new-dynastyweights)
  - [New `PendingDepartures`](#new-pendingdepartures)
  - [New `PoppedDepartures`](#new-poppeddepartures)
  - [New `ACSnapshots`](#new-acsnapshots)
  - [New `HeadVoteCredentials`](#new-headvotecredentials)
  - [New `HeadVotePaymentVoters`](#new-headvotepaymentvoters)
  - [New `HeadVoteParticipation`](#new-headvoteparticipation)
  - [New `HeadVoteDeclarations`](#new-headvotedeclarations)
  - [New `HeadVoteSupportBits`](#new-headvotesupportbits)
  - [New `HeadVotes`](#new-headvotes)
  - [New `Height`](#new-height)
  - [New `HeightParticipation`](#new-heightparticipation)
  - [New `Round`](#new-round)
  - [New `RoundParticipation`](#new-roundparticipation)
- [Constants](#constants)
  - [Participation flag indices](#participation-flag-indices)
  - [Incentivization weights](#incentivization-weights)
  - [Domains](#domains)
  - [Misc](#misc)
  - [Departure kinds](#departure-kinds)
  - [XMSS leaf offsets](#xmss-leaf-offsets)
  - [XMSS attestation leaves](#xmss-attestation-leaves)
- [Presets](#presets)
  - [Finality gadget](#finality-gadget)
  - [Rounds](#rounds)
  - [Head votes](#head-votes)
  - [Rewards](#rewards)
  - [Inactivity leak](#inactivity-leak)
  - [Max operations per block](#max-operations-per-block)
- [Containers](#containers)
  - [New `HeadVoteDeclaration`](#new-headvotedeclaration)
  - [Modified containers](#modified-containers)
    - [`Attestation`](#attestation)
    - [`AttestationData`](#attestationdata)
    - [`BeaconBlockBody`](#beaconblockbody)
    - [`BeaconState`](#beaconstate)
    - [`IndexedAttestation`](#indexedattestation)
    - [`PayloadAttestationMessage`](#payloadattestationmessage)
    - [`SingleAttestation`](#singleattestation)
  - [New containers](#new-containers)
    - [`HeightCheckpoint`](#heightcheckpoint)
    - [`FinalityRewardSlot`](#finalityrewardslot)
    - [`PendingFinality`](#pendingfinality)
    - [`ACSnapshot`](#acsnapshot)
    - [`PendingDeparture`](#pendingdeparture)
    - [`PoppedDeparture`](#poppeddeparture)
    - [`HeadVoteCredential`](#headvotecredential)
    - [`HeadVoteData`](#headvotedata)
    - [`HeadVote`](#headvote)
    - [`HeadVoteMessage`](#headvotemessage)
- [Helpers](#helpers)
  - [Misc](#misc-1)
    - [Modified `is_valid_vrf_proof`](#modified-is_valid_vrf_proof)
    - [New `is_valid_vrf_leaf_proof`](#new-is_valid_vrf_leaf_proof)
    - [New `compute_ptc_vrf_leaf_index`](#new-compute_ptc_vrf_leaf_index)
    - [New `is_valid_ptc_vrf_proof`](#new-is_valid_ptc_vrf_proof)
    - [Modified `compute_xmss_attestation_leaf_index`](#modified-compute_xmss_attestation_leaf_index)
    - [New `compute_round_at_slot`](#new-compute_round_at_slot)
    - [New `compute_start_slot_at_round`](#new-compute_start_slot_at_round)
    - [New `compute_attestation_committee_slot`](#new-compute_attestation_committee_slot)
    - [Modified `compute_aggregation_committee`](#modified-compute_aggregation_committee)
    - [Modified `compute_aggregation_committees`](#modified-compute_aggregation_committees)
    - [Modified `compute_ptc`](#modified-compute_ptc)
    - [New `compute_ac_snapshot_seat_indices`](#new-compute_ac_snapshot_seat_indices)
  - [Predicates](#predicates)
    - [Modified `is_valid_indexed_attestation`](#modified-is_valid_indexed_attestation)
    - [New `is_valid_attestation_leaf`](#new-is_valid_attestation_leaf)
    - [New `is_well_formed_attestation_data`](#new-is_well_formed_attestation_data)
    - [New `has_pending_finality`](#new-has_pending_finality)
    - [New `is_valid_attestation_data`](#new-is_valid_attestation_data)
    - [New `is_previous_target_attestation_data`](#new-is_previous_target_attestation_data)
    - [New `is_double_target_vote`](#new-is_double_target_vote)
    - [New `is_conflicting_with_finality_pair`](#new-is_conflicting_with_finality_pair)
    - [Modified `is_slashable_attestation_data`](#modified-is_slashable_attestation_data)
    - [Modified `is_eligible_for_activation`](#modified-is_eligible_for_activation)
    - [Modified `is_active_builder`](#modified-is_active_builder)
    - [New `is_valid_head_vote_declarations`](#new-is_valid_head_vote_declarations)
    - [New `is_head_vote_same_slot`](#new-is_head_vote_same_slot)
    - [New `is_head_vote_payload_status_valid`](#new-is_head_vote_payload_status_valid)
    - [New `has_builder_payment_quorum`](#new-has_builder_payment_quorum)
    - [New `has_dynasty_quorum`](#new-has_dynasty_quorum)
    - [New `has_quorum`](#new-has_quorum)
    - [New `is_selectable_validator`](#new-is_selectable_validator)
    - [Modified `is_fully_withdrawable_validator`](#modified-is_fully_withdrawable_validator)
    - [Modified `is_in_inactivity_leak`](#modified-is_in_inactivity_leak)
    - [New `is_valid_aggregation_bits`](#new-is_valid_aggregation_bits)
  - [Beacon state accessors](#beacon-state-accessors)
    - [Modified `get_aggregation_committee`](#modified-get_aggregation_committee)
    - [Modified `get_attesting_indices`](#modified-get_attesting_indices)
    - [Modified `get_indexed_attestation`](#modified-get_indexed_attestation)
    - [Modified `get_attestation_statements`](#modified-get_attestation_statements)
    - [New `get_head_vote_statement`](#new-get_head_vote_statement)
    - [New `get_current_round`](#new-get_current_round)
    - [New `get_previous_round`](#new-get_previous_round)
    - [New `get_attestation_committee`](#new-get_attestation_committee)
    - [New `get_attestation_epoch`](#new-get_attestation_epoch)
    - [New `get_fg_duty_positions`](#new-get_fg_duty_positions)
    - [New `get_aggregate_participants`](#new-get_aggregate_participants)
    - [New `is_last_ac_snapshot_dynasty`](#new-is_last_ac_snapshot_dynasty)
    - [New `get_proposer_snapshot_number`](#new-get_proposer_snapshot_number)
    - [New `get_selecting_ac_snapshot_numbers`](#new-get_selecting_ac_snapshot_numbers)
    - [New `compute_snapshot_proposer_index`](#new-compute_snapshot_proposer_index)
    - [New `get_snapshot_proposer_index`](#new-get_snapshot_proposer_index)
    - [New `is_valid_proposer_index`](#new-is_valid_proposer_index)
    - [Modified `get_beacon_proposer_indices`](#modified-get_beacon_proposer_indices)
    - [Modified `get_beacon_proposer_index`](#modified-get_beacon_proposer_index)
    - [New `compute_snapshot_seat_count`](#new-compute_snapshot_seat_count)
    - [New `compute_ac_seat_count`](#new-compute_ac_seat_count)
    - [New `compute_ptc_seat_count`](#new-compute_ptc_seat_count)
    - [New `get_dynasty_at_slot`](#new-get_dynasty_at_slot)
    - [New `get_head_vote_seat_count`](#new-get_head_vote_seat_count)
    - [New `get_dynasty_validator_weight`](#new-get_dynasty_validator_weight)
    - [New `get_departing_balance`](#new-get_departing_balance)
    - [New `get_dynasty_weights`](#new-get_dynasty_weights)
    - [New `get_oldest_selecting_capture_dynasty`](#new-get_oldest_selecting_capture_dynasty)
    - [Modified `get_pending_balance_to_withdraw`](#modified-get_pending_balance_to_withdraw)
    - [New `get_departure_count`](#new-get_departure_count)
    - [Modified `get_finality_delay`](#modified-get_finality_delay)
    - [New `get_round_base_reward_per_increment`](#new-get_round_base_reward_per_increment)
    - [New `get_fg_rewards`](#new-get_fg_rewards)
  - [Beacon state mutators](#beacon-state-mutators)
    - [New `process_fg_rewards`](#new-process_fg_rewards)
    - [Modified `initiate_validator_exit`](#modified-initiate_validator_exit)
    - [Modified `initiate_validator_consolidation`](#modified-initiate_validator_consolidation)
    - [Modified `slash_validator`](#modified-slash_validator)
- [Beacon chain state transition function](#beacon-chain-state-transition-function)
  - [Modified `process_slots`](#modified-process_slots)
  - [Modified `process_slot`](#modified-process_slot)
  - [Slot incentive processing](#slot-incentive-processing)
    - [New `settle_fg_slot`](#new-settle_fg_slot)
    - [New `open_fg_duties`](#new-open_fg_duties)
    - [Modified `process_inactivity_updates`](#modified-process_inactivity_updates)
  - [Epoch processing](#epoch-processing)
    - [Modified `process_epoch`](#modified-process_epoch)
    - [Modified `process_builder_pending_payments`](#modified-process_builder_pending_payments)
    - [Modified `process_registry_updates`](#modified-process_registry_updates)
    - [New `process_ac_snapshot_seed_update`](#new-process_ac_snapshot_seed_update)
    - [Modified `process_pending_deposits`](#modified-process_pending_deposits)
  - [Block processing](#block-processing)
    - [Modified `process_block`](#modified-process_block)
    - [Modified `process_block_header`](#modified-process_block_header)
    - [Operations](#operations)
      - [Modified `process_operations`](#modified-process_operations)
      - [Modified `process_stark`](#modified-process_stark)
      - [Attestations](#attestations)
        - [Modified `process_attestation`](#modified-process_attestation)
      - [Head votes](#head-votes-1)
        - [New `process_head_vote`](#new-process_head_vote)
        - [New `process_head_vote_rewards`](#new-process_head_vote_rewards)
      - [Deposit requests](#deposit-requests)
        - [Modified `add_validator_to_registry`](#modified-add_validator_to_registry)
      - [Withdrawal requests](#withdrawal-requests)
        - [Modified `process_withdrawal_request`](#modified-process_withdrawal_request)
      - [Consolidation requests](#consolidation-requests)
        - [Modified `process_consolidation_request`](#modified-process_consolidation_request)
    - [Height events](#height-events)
      - [New `is_previous_height_justified`](#new-is_previous_height_justified)
      - [New `process_height_events`](#new-process_height_events)
      - [New `advance_dynasty`](#new-advance_dynasty)
      - [New `update_dynasty_weights`](#new-update_dynasty_weights)
      - [New `process_pending_departures`](#new-process_pending_departures)
      - [New `activate_dynasty_validators`](#new-activate_dynasty_validators)
      - [New `process_departure_releases`](#new-process_departure_releases)
      - [New `compute_next_ac_snapshot_index`](#new-compute_next_ac_snapshot_index)
      - [New `update_ac_snapshots`](#new-update_ac_snapshots)
      - [New `is_dynasty_ready_to_advance`](#new-is_dynasty_ready_to_advance)
      - [New `advance_height`](#new-advance_height)

<!-- mdformat-toc end -->

## Introduction

EIP-8453 introduces decoupled consensus on top of [PQ](../pq/beacon-chain.md).

Decoupled consensus has two parts. The finality gadget (FG) replaces Casper FFG
and finalizes blocks. The available chain (AC) follows the head with head votes.

The FG advances through heights, and the block that opens a height is its
target. An attestation is a target vote or a timeout for a height, with an
optional finality pair naming a justification below that height. A quorum of
target votes justifies the target and opens the next height. A quorum of target
votes and timeouts also opens the next height, but only `TIMEOUT_DELAY_SLOTS`
slots after the target. A target quorum justifies only if the previous height is
not justified or is already finalized. Validators take the finality pair from
the state in which the chain entered the height: the justified predecessor, or a
pending justification of that state. A finality pair counts only while the
justification it names is still pending on the chain that includes it. A quorum
of finality pairs finalizes a pending justification, before the same block
checks the target quorum.

AC draws fresh balance-proportional seats every slot from two frozen balance
snapshots. Each new dynasty switches `HEAD_VOTE_SEATS_PER_DYNASTY` seat indices
to the newer snapshot. Its committees start `DYNASTY_START_DELAY` slots after
the block that enters it, so every slot has one dynasty and nodes hold that
block before the slot. A block declares the previous slot's votes that its
proposer holds, with one support bit per declaration. Fork choice merges those
declarations with signed votes. For epoch settlement of pending builder
payments, blocks also carry head vote aggregates with a credential for each
distinct voter.

Validators cast FG attestations in rounds of `SLOTS_PER_ROUND` slots. Each
validator sits on the attestation committee given by its index modulo
`ATTESTATION_COMMITTEES_PER_ROUND`, and committees are spread evenly over the
slots of a round, moving by at most one slot from round to round. In every
round, an active validator casts its FG attestation in its committee's slot. A
block includes attestations for the chain's current target, and for its previous
target whose finality pair names a pending justification, which count only
toward that justification. Their bits are laid out in the committees of the
target's epoch, so an aggregate keeps one encoding for as long as it can be
included.

For head votes from the previous slot, an unslashed attester earns a reward for
the correct head and payload status unless the block includes conflicting votes
from that attester. The proposer earns one inclusion reward per committee seat
represented by a valid vote, including when the votes conflict.

An attester can earn up to `FG_ATTESTER_WEIGHT / WEIGHT_DENOMINATOR` of its base
reward per duty when its attestation is included promptly, in the slot after its
voting slot. That slot's proposer can earn
`FG_PROPOSER_WEIGHT / WEIGHT_DENOMINATOR` of the same base reward. A target vote
earns these net rewards before rounding. If the same attestation also carries a
finality pair for the latest justification pending at the start of the voting
slot, the same reward weights apply separately to that pair.

The payments to the attester and the including proposer decay with each slot of
delay and reach zero after `FG_REWARD_WINDOW` slots. At the end of the first
inclusion slot, the attester and the proposer assigned to that slot each pay a
fixed penalty per duty. A prompt target vote or finality pair pays each party
twice its penalty, so a missed duty costs as much as a prompt one earns. Before
deductions, a timeout pays each party half as much as a target vote included at
the same delay. A prompt timeout therefore covers each party's height vote
penalty. A later proposer can still include the vote for payment even if the
height advances or the checkpoint finalizes.

The chain updates the validator's inactivity score once per assigned height
vote, when its 16-slot window ends. A target vote or timeout for the assigned
target reduces the score. Missing the vote increases it. Voting weight in FG
quorums falls with the square of the score. A short absence costs almost no
voting weight, a long one costs a lot, and a validator whose weight reaches zero
is exited and keeps its remaining stake. When finality is delayed, this lets the
participating validators regain a quorum. Attesters continue earning progress
and finality rewards throughout the delay.

*Note*: A quorum is two thirds of the total weight in the frozen weights of the
previous dynasty and two thirds of the total weight in those of the current
dynasty. Slashed validators count toward the totals but not toward a quorum.

The validator set changes only when a dynasty advances. On entry to a dynasty,
the chain captures the weights of the next one. Exits, partial withdrawals,
consolidation sources and ejections wait in one departure queue, paced by the
exit and consolidation churn. A departure leaves the queue at a dynasty switch,
and is released once no dynasty weights or AC snapshot that can still count
include it. Its stake then stays slashable for
`MIN_VALIDATOR_WITHDRAWABILITY_DELAY` epochs. Entrants are activated, from the
next epoch, when the weights that include them start to count. So every
validator with weight that counts is active or about to be, and is slashable or
already slashed. In a finality stall nothing departs.

*Note*: The churn epoch only paces departures. Bounding what can depart after a
long stall, and which rule starts a dynasty, are open.

An FG attestation uses an XMSS leaf of its target height: a target vote the
target leaf of that height, and a validator's first timeout at a height the
first timeout leaf of that height. Any later timeout uses the overflow leaf of
the round in which it is signed. Votes for the same data in different rounds
therefore share a leaf. The round of a vote at a height leaf is not signed, so
blocks bind the committee slot of a vote only at the overflow leaf, and gossip
checks it against the clock. A head vote uses the leaf for its slot with offset
`LEAF_OFFSET_HEAD_VOTE`. The block's `proof` covers attestation statements
followed by head vote statements. Head vote declarations and their support bits
add no statements to the proof. Fork choice accepts a declaration only if it
holds the signed vote.

*TODO*: Specify how the signatures of head votes are proven. For now, the
block's `proof` covers them together with the attestations.

*TODO*: Specify how `AttestationProof` fits attestations aggregated over
multiple slots. For now, an aggregate covers one XMSS leaf, which its signers
must share, and its statements are per attestation committee.

*TODO*: Specify aggregator selection for head votes.

## Types

### New `AttestationCommittee`

```python
class AttestationCommittee(ProgressiveList[ValidatorIndex]):
    """
    An attestation committee of an epoch.
    """
```

### New `AttestationCommitteeBits`

```python
class AttestationCommitteeBits(BitVector):
    """
    Bits marking which attestation committees of an epoch participate in an
    attestation.
    """

    LENGTH = ATTESTATION_COMMITTEES_PER_ROUND
```

### New `EffectiveBalanceIncrements`

```python
class EffectiveBalanceIncrements(ProgressiveList[Uint16]):
    """Effective balances in increments, in committee order."""
```

### New `FinalityRewardHistory`

```python
class FinalityRewardHistory(Vector[FinalityRewardSlot]):
    """The current voting slot and the preceding 16 voting slots."""

    LENGTH = FG_REWARD_WINDOW + 1
```

### New `Dynasty`

```python
class Dynasty(Uint64):
    """
    A chain counter that advances when a block of the current dynasty is finalized.
    The committees of a dynasty start ``DYNASTY_START_DELAY`` slots later.
    """
```

### New `ACWeights`

Each entry counts effective-balance increments. The maximum effective balance is
2048 increments, which fits in `Uint16`.

```python
class ACWeights(List[Uint16]):
    LIMIT = VALIDATOR_REGISTRY_LIMIT
```

### New `DynastyWeights`

The frozen weights of the validators that count in the finality gadget quorums
of one dynasty, in effective-balance increments, indexed by validator.

```python
class DynastyWeights(List[Uint16]):
    LIMIT = VALIDATOR_REGISTRY_LIMIT
```

### New `PendingDepartures`

```python
class PendingDepartures(ProgressiveList[PendingDeparture]):
    pass
```

### New `PoppedDepartures`

```python
class PoppedDepartures(ProgressiveList[PoppedDeparture]):
    pass
```

### New `ACSnapshots`

```python
class ACSnapshots(Vector[ACSnapshot]):
    LENGTH = 3
```

### New `HeadVoteCredentials`

```python
class HeadVoteCredentials(List[HeadVoteCredential]):
    LIMIT = 2 * HEAD_VOTE_COMMITTEE_SIZE
```

### New `HeadVotePaymentVoters`

```python
class HeadVotePaymentVoters(List[ValidatorIndex]):
    LIMIT = HEAD_VOTE_PAYMENT_TARGET
```

### New `HeadVoteParticipation`

```python
class HeadVoteParticipation(Vector[HeadVotePaymentVoters]):
    """
    Distinct voters credited per slot, for the previous and current epochs.
    """

    LENGTH = 2 * SLOTS_PER_EPOCH
```

### New `HeadVoteDeclarations`

```python
class HeadVoteDeclarations(ProgressiveList[HeadVoteDeclaration]):
    """
    The proposer's declarations for the previous slot.
    """
```

### New `HeadVoteSupportBits`

```python
class HeadVoteSupportBits(ProgressiveBitList):
    """
    One support bit per declaration, in declaration order.
    """
```

### New `HeadVotes`

```python
class HeadVotes(ProgressiveList[HeadVote]):
    """
    The head votes included in a beacon block.
    """
```

### New `Height`

```python
class Height(Uint64):
    """
    A height of the finality gadget. The chain moves to the next height when it
    justifies the target of the current height, or after a delay when target
    votes and timeouts together reach a quorum.
    """
```

### New `HeightParticipation`

```python
class HeightParticipation(ProgressiveList[Boolean]):
    """
    Whether each validator in the registry voted at a height, in validator index
    order.
    """
```

### New `Round`

```python
class Round(Uint64):
    """
    A round number. A round spans ``SLOTS_PER_ROUND`` slots, in which each
    active validator has one assigned FG voting slot.
    """
```

### New `RoundParticipation`

```python
class RoundParticipation(ProgressiveList[ParticipationFlags]):
    """
    Participation flags in registry order, or in committee order for one voting slot.
    """
```

## Constants

### Participation flag indices

| Name                        | Value       |
| --------------------------- | ----------- |
| `PROGRESS_FLAG_INDEX`       | `Uint64(0)` |
| `FINALITY_FLAG_INDEX`       | `Uint64(1)` |
| `TIMEOUT_REWARD_FLAG_INDEX` | `Uint64(2)` |
| `ACTIVITY_FLAG_INDEX`       | `Uint64(3)` |

In the reward records, a progress flag accompanied by the timeout reward flag
means the attester earned the progress reward for a timeout. The activity flag
records a target vote or timeout for the assigned target, including when its
reward rounds to zero.

### Incentivization weights

| Name                 | Value        |
| -------------------- | ------------ |
| `HEAD_VOTE_WEIGHT`   | `Uint64(4)`  |
| `FG_ATTESTER_WEIGHT` | `Uint64(24)` |
| `FG_PROPOSER_WEIGHT` | `Uint64(3)`  |

For each head vote, the attester and proposer have equal reward weights. For the
finality gadget, the table gives the net reward for a target vote or finality
pair included at the first opportunity and the penalty for a missed duty, before
rounding. A timeout included at the first opportunity earns zero net. With
target votes and both duties filled, the head, progress and finality weights sum
to `4 + 4 + 2 * (24 + 3) = 62`. PQ has no sync committee duties.

### Domains

| Name                         | Value                      |
| ---------------------------- | -------------------------- |
| `DOMAIN_HEAD_VOTE`           | `DomainType("0x12000000")` |
| `DOMAIN_HEAD_VOTE_COMMITTEE` | `DomainType("0x13000000")` |
| `DOMAIN_FINALITY_ATTESTER`   | `DomainType("0x14000000")` |
| `DOMAIN_PTC_COMMITTEE`       | `DomainType("0x15000000")` |

### Misc

| Name                      | Value               |
| ------------------------- | ------------------- |
| `GENESIS_ROUND`           | `Round(0)`          |
| `TIMEOUT_DELAY_SLOTS`     | `SLOTS_PER_ROUND`   |
| `FG_REWARD_WINDOW`        | `Slot(16)`          |
| `PROPOSER_SNAPSHOT_DELAY` | `Epoch(2**3)` (= 8) |
| `DYNASTY_START_DELAY`     | `SLOTS_PER_ROUND`   |
| `EXIT_QUEUED_EPOCH`       | `Epoch(2**64 - 2)`  |

`EXIT_QUEUED_EPOCH` is the exit epoch of a validator whose full departure is
queued and not yet released. It is below `FAR_FUTURE_EPOCH`, so every check that
an exit was already initiated still holds, and the validator stays active until
its release sets the real exit epoch.

### Departure kinds

| Name                                | Value      |
| ----------------------------------- | ---------- |
| `DEPARTURE_KIND_EXIT`               | `Uint8(0)` |
| `DEPARTURE_KIND_PARTIAL_WITHDRAWAL` | `Uint8(1)` |
| `DEPARTURE_KIND_CONSOLIDATION`      | `Uint8(2)` |

A full exit is a voluntary or execution-layer exit, or the ejection of an
unslashed validator. A consolidation departure is the source of a consolidation.

### XMSS leaf offsets

| Name                    | Value       |
| ----------------------- | ----------- |
| `LEAF_OFFSET_HEAD_VOTE` | `Uint64(5)` |

### XMSS attestation leaves

| Name                        | Value                           |
| --------------------------- | ------------------------------- |
| `XMSS_TARGET_LEAVES`        | `Uint64(2**27)` (= 134,217,728) |
| `XMSS_FIRST_TIMEOUT_LEAVES` | `Uint64(2**27)` (= 134,217,728) |
| `XMSS_OVERFLOW_LEAVES`      | `Uint64(2**28)` (= 268,435,456) |

The three ranges split the `XMSS_ATTESTATION_LEAVES` of PQ in this order, so
every other leaf keeps its index. The target and first timeout ranges hold one
leaf per height, and the overflow range one leaf per round. The height advances
at most once per slot, so with 12-second slots the height ranges last at least
51 years and the overflow range about 816 years. Leaf indices are absolute, so a
new key does not extend them: before the height reaches `XMSS_TARGET_LEAVES`, a
fork must move the attestation leaves, for example by counting heights from a
new base height, together with a key rotation.

## Presets

### Finality gadget

| Name                   | Value                   |
| ---------------------- | ----------------------- |
| `DEEP_FG_SOURCE_SLOTS` | `Slot(2**10)` (= 1,024) |

*Note*: The mainnet value of `DEEP_FG_SOURCE_SLOTS` is experimental. It is not a
certified production healing bound for PQ.

### Rounds

| Name                               | Value                       |
| ---------------------------------- | --------------------------- |
| `SLOTS_PER_ROUND`                  | `Slot(2**3)` (= 8)          |
| `ATTESTATION_COMMITTEES_PER_ROUND` | `Uint64(2**11)` (= 2,048)   |
| `MAX_VALIDATORS_PER_AGGREGATE`     | `Uint64(2**17)` (= 131,072) |

*Note*: `SLOTS_PER_EPOCH` must be a multiple of `SLOTS_PER_ROUND`, and
`ATTESTATION_COMMITTEES_PER_ROUND` must be a multiple of `SLOTS_PER_ROUND`.

### Head votes

| Name                            | Value                                                     |
| ------------------------------- | --------------------------------------------------------- |
| `HEAD_VOTE_COMMITTEE_SIZE`      | `Uint64(2**9)` (= 512)                                    |
| `HEAD_VOTE_SEATS_PER_DYNASTY`   | `Uint64(2**3)` (= 8)                                      |
| `AC_SNAPSHOT_CYCLE_LENGTH`      | `HEAD_VOTE_COMMITTEE_SIZE // HEAD_VOTE_SEATS_PER_DYNASTY` |
| `HEAD_VOTE_FAST_LOCK_THRESHOLD` | `Uint64(327)`                                             |
| `HEAD_VOTE_UNLOCK_THRESHOLD`    | `Uint64(277)`                                             |
| `HEAD_VOTE_PAYMENT_TARGET`      | `Uint64(2**8)` (= 256)                                    |

The committee size is an expectation, not a bound. The fast-lock threshold is
sized against the upper tail of the total seat count to make disjoint fast
quorums unlikely. The lower unlock threshold is sized against adversarial seat
counts while allowing honest voters to move older locks with less support. The
mainnet lock thresholds use a 10× seed-grinding buffer in their per-slot risk
budget; they do not imply deterministic quorum intersection. Under a Poisson
model, two thirds of stake voting reaches the mainnet fast-lock threshold in
about 79% of slots; recent fast locks provide sources for finality-gadget
duties.

The builder payment target is half the expected committee size, sized to limit
payments backed by adversarial voters alone while remaining reachable by honest
voters. Settlement counts distinct voters, not seats. Minimal scales each
threshold by its committee size relative to mainnet and rounds up to a whole
number; it does not target the same tail probabilities.

The block credential limit is twice the expected committee size so a block can
carry a slot's full set of votes, with slack for variation in the number of
distinct voters. The builder payment target only limits payment accounting.

Presets must set `HEAD_VOTE_COMMITTEE_SIZE` to a power of two so seat assignment
by reduction modulo the committee size is uniform. `HEAD_VOTE_SEATS_PER_DYNASTY`
must be a positive divisor of `HEAD_VOTE_COMMITTEE_SIZE` and must not exceed
`HEAD_VOTE_COMMITTEE_SIZE // 2`. Each snapshot cycle therefore has at least two
dynasties. Presets must set `PTC_SIZE` to a power of two and a multiple of
`AC_SNAPSHOT_CYCLE_LENGTH`, so each dynasty replaces the same positive number of
PTC seat indices.

Two nodes that weigh a slot under adjacent dynasties draw the seat indices that
the later dynasty switched from different snapshots, and so count two lotteries
for them. With 8 of them, this raises the chance of conflicting fast locks about
ninefold in such a slot. Such slots need the block that enters the dynasty to
reach some nodes after the dynasty has started.

The active snapshots retain their frozen stake as the committee interpolates
between them. Through a finality stall, the seat draws remain fresh each slot
but their weights remain fixed. A validator exits only once no snapshot that can
still select includes it. Validators slashed after capture keep the seats their
frozen weights earn. New validators become eligible when a later snapshot copies
the dynasty weights that include them.

Eligibility uses the frozen weights, so nodes do not change a vote's seat count
based on locally seen slashing evidence or another branch's exit state. Budget
the frozen weight of exited or slashed validators as potentially adversarial.
Honest exits that stop voting make the absolute fast-lock and unlock seat
thresholds harder to reach, but their absent votes do not enter the relative
quorum. In particular, honest votes still need to outweigh participating
adversarial votes.

### Rewards

| Name                  | Value                 |
| --------------------- | --------------------- |
| `ROUND_REWARD_FACTOR` | `Uint64(2**4)` (= 16) |

### Inactivity leak

| Name                            | Value                      |
| ------------------------------- | -------------------------- |
| `MIN_ROUNDS_TO_INACTIVITY_LEAK` | `Round(2**4)` (= 16)       |
| `EJECTION_INACTIVITY_SCORE`     | `Uint64(2**16)` (= 65,536) |

### Max operations per block

| Name             | Value                |
| ---------------- | -------------------- |
| `MAX_HEAD_VOTES` | `Uint64(2**3)` (= 8) |

## Containers

### New `HeadVoteDeclaration`

*Note*: Each declaration occupies 41 SSZ bytes. At one declaration per seat for
1,024 distinct mainnet participants, the declarations occupy 41,984 bytes (about
42 kB before Snappy), excluding the support bits. Two declarations per
participant double that budget.

```python
class HeadVoteDeclaration(Container):
    validator_index: ValidatorIndex
    beacon_block_root: Root
    payload_status: PayloadStatus
```

### Modified containers

#### `Attestation`

*Note*: The committees and signature domain of an attestation are those of the
epoch of the target slot. The aggregate carries this epoch so its proof can be
checked after the height advances. `round` and `overflow` are not signed.
`overflow` is set if the attesters signed at the overflow leaf of `round`.
Otherwise they signed at the target or first timeout leaf of the target height,
and `round` is the latest round in which one of them signed. See
`compute_xmss_attestation_leaf_index`.

```python
class Attestation(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=7, gaps=(2,))

    aggregation_bits: AggregationBits
    data: AttestationData
    # [Modified in EIP8453]
    committee_bits: AttestationCommitteeBits
    # [New in EIP8453]
    round: Round
    # [New in EIP8453]
    epoch: Epoch
    # [New in EIP8453]
    overflow: Boolean
```

#### `AttestationData`

*Note*: The height pair is (`target`, `timeout`): a target vote when `timeout`
is false, and a timeout when it is true. The finality pair is `finality`.

```python
class AttestationData(Container):
    # [Modified in EIP8453]
    # Removed `slot`
    # [Modified in EIP8453]
    # Removed `index`
    # [Modified in EIP8453]
    # Removed `beacon_block_root`
    # [Modified in EIP8453]
    # Removed `source`
    # [Modified in EIP8453]
    target: HeightCheckpoint
    # [New in EIP8453]
    timeout: Boolean
    # [New in EIP8453]
    finality: HeightCheckpoint
```

#### `BeaconBlockBody`

```python
class BeaconBlockBody(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=17, gaps=(7, 8, 9, 11))

    randao_reveal: VRFProof
    eth1_data: Eth1Data
    graffiti: Bytes32
    proposer_slashings: ProposerSlashings
    attester_slashings: AttesterSlashings
    attestations: Attestations
    deposits: Deposits
    signed_execution_payload_bid: SignedExecutionPayloadBid
    parent_execution_requests: ExecutionRequests
    proof: AttestationProof
    # [New in EIP8453]
    head_votes: HeadVotes
    # [New in EIP8453]
    head_vote_support_bits: HeadVoteSupportBits
    # [New in EIP8453]
    head_vote_declarations: HeadVoteDeclarations
```

#### `BeaconState`

*Note*: The positions of the epoch participation and Casper FFG fields are left
as gaps, so their generalized indices are never reused. `finalized_checkpoint`
keeps its name but moves to a new position.

```python
class BeaconState(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=74, gaps=(15, 16, 17, 18, 19, 20, 22, 23, 46, 47, 60))

    genesis_time: Uint64
    genesis_validators_root: Root
    slot: Slot
    fork: Fork
    latest_block_header: BeaconBlockHeader
    block_roots: BlockRoots
    state_roots: StateRoots
    historical_roots: HistoricalRoots
    eth1_data: Eth1Data
    eth1_data_votes: Eth1DataVotes
    eth1_deposit_index: Uint64
    validators: Validators
    balances: Balances
    randao_mixes: RandaoMixes
    slashings: Slashings
    # [Modified in EIP8453]
    # Removed `previous_epoch_participation`
    # [Modified in EIP8453]
    # Removed `current_epoch_participation`
    # [Modified in EIP8453]
    # Removed `justification_bits`
    # [Modified in EIP8453]
    # Removed `previous_justified_checkpoint`
    # [Modified in EIP8453]
    # Removed `current_justified_checkpoint`
    # [Modified in EIP8453]
    # Removed `finalized_checkpoint`
    inactivity_scores: InactivityScores
    latest_block_hash: Hash32
    next_withdrawal_index: WithdrawalIndex
    next_withdrawal_validator_index: ValidatorIndex
    historical_summaries: HistoricalSummaries
    deposit_requests_start_index: Uint64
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
    validator_preregistrations: ValidatorPreregistrations
    builder_preregistrations: BuilderPreregistrations
    aggregation_committee_window: AggregationCommitteeWindow
    # [New in EIP8453]
    previous_target_checkpoint: HeightCheckpoint
    # [New in EIP8453]
    target_checkpoint: HeightCheckpoint
    # [New in EIP8453]
    justified_checkpoint: HeightCheckpoint
    # [New in EIP8453]
    finalized_checkpoint: HeightCheckpoint
    # [New in EIP8453]
    previous_target_slot: Slot
    # [New in EIP8453]
    target_slot: Slot
    # [New in EIP8453]
    finalized_slot: Slot
    # [New in EIP8453]
    target_participation: HeightParticipation
    # [New in EIP8453]
    progress_participation: HeightParticipation
    # [New in EIP8453]
    pending_finality: PendingFinality
    # [New in EIP8453]
    head_vote_participation: HeadVoteParticipation
    # [New in EIP8453]
    dynasty: Dynasty
    dynasty_start_slot: Slot
    previous_dynasty_start_slot: Slot
    ac_snapshots: ACSnapshots
    # [New in EIP8453]
    reward_history: FinalityRewardHistory
    # [New in EIP8453]
    rewarded_flags: RoundParticipation
    # [New in EIP8453]
    previous_dynasty_weights: DynastyWeights
    dynasty_weights: DynastyWeights
    next_dynasty_weights: DynastyWeights
    # [New in EIP8453]
    pending_departures: PendingDepartures
    popped_departures: PoppedDepartures
```

#### `IndexedAttestation`

*Note*: `epoch` selects the signature domain, and the data, `round` and
`overflow` select the XMSS leaf, as in `Attestation`, so that slashing evidence
can be verified in any later state. `epoch`, `round` and `overflow` are outside
the signed data, and a wrong value makes the proof invalid.

```python
class IndexedAttestation(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=6)

    attesting_indices: AttestingIndices
    data: AttestationData
    proof: AttestationProof
    # [New in EIP8453]
    epoch: Epoch
    # [New in EIP8453]
    round: Round
    # [New in EIP8453]
    overflow: Boolean
```

#### `PayloadAttestationMessage`

*Note*: The `proof` opens the validator's PTC secret for the slot, at the leaf
[`compute_ptc_vrf_leaf_index`](#new-compute_ptc_vrf_leaf_index) of its VRF tree.

```python
class PayloadAttestationMessage(Container):
    validator_index: ValidatorIndex
    data: PayloadAttestationData
    signature: XMSSSignature
    # [New in EIP8453]
    proof: VRFProof
```

#### `SingleAttestation`

*Note*: `round` is the round of the attester's committee slot, and `overflow`
selects the leaf as in `Attestation`.

```python
class SingleAttestation(Container):
    committee_index: CommitteeIndex
    attester_index: ValidatorIndex
    data: AttestationData
    signature: XMSSSignature
    # [New in EIP8453]
    round: Round
    # [New in EIP8453]
    overflow: Boolean
```

### New containers

#### `HeightCheckpoint`

*Note*: The empty checkpoint, `HeightCheckpoint.empty()`, stands for an absent
finality pair.

```python
class HeightCheckpoint(Container):
    height: Height
    root: Root
```

#### `FinalityRewardSlot`

```python
class FinalityRewardSlot(Container):
    target: HeightCheckpoint
    finality: HeightCheckpoint
    finalized_epoch: Epoch
    reward_per_increment: Gwei
    increments: EffectiveBalanceIncrements
    flags: RoundParticipation
```

#### `PendingFinality`

The state keeps only the newest justification that is not yet finalized. A
justification replaces a pending one only after a timeout height, and finalizing
it also finalizes the one it replaced. No safety or liveness argument reads an
older pending justification, matching the Lean model's window `K_W = 1`
([`FG/State.lean`](https://github.com/ethlabs-org/verified-consensus/blob/d6f8439f494d69d6d52c36c2a91ecd5004e54fe4/ConsensusLean/Instances/Goldilocks/Spec/FG/State.lean#L44-L45)).
`PendingFinality.empty()`, with height 0, stands for no pending justification.

```python
class PendingFinality(Container):
    checkpoint: HeightCheckpoint
    slot: Slot
    participation: HeightParticipation
```

#### `ACSnapshot`

`capture_dynasty` is the dynasty on whose entry the copied dynasty weights were
captured.

```python
class ACSnapshot(Container):
    weights: ACWeights
    seed: Bytes32
    seed_epoch: Epoch
    capture_dynasty: Dynasty
```

#### `PendingDeparture`

A departure waits in `pending_departures` until `churn_epoch`, the epoch that
the exit or consolidation churn assigned when it was requested.

```python
class PendingDeparture(Container):
    validator_index: ValidatorIndex
    kind: Uint8
    # The consolidation target; ``validator_index`` for other kinds
    target_index: ValidatorIndex
    # The requested amount of a partial withdrawal, zero for other kinds
    amount: Gwei
    churn_epoch: Epoch
```

#### `PoppedDeparture`

A departure leaves `pending_departures` at a dynasty switch and waits in
`popped_departures` until no weights that can still count include it.
`capture_dynasty` is the dynasty whose capture is the first to leave it out.

```python
class PoppedDeparture(Container):
    validator_index: ValidatorIndex
    kind: Uint8
    target_index: ValidatorIndex
    # The amount of a partial withdrawal, the effective balance for other kinds
    amount: Gwei
    capture_dynasty: Dynasty
```

#### `HeadVoteCredential`

```python
class HeadVoteCredential(Container):
    validator_index: ValidatorIndex
    proof: VRFProof
```

#### `HeadVoteData`

```python
class HeadVoteData(Container):
    slot: Slot
    beacon_block_root: Root
    payload_status: PayloadStatus
```

#### `HeadVote`

*Note*: A head vote in a block carries no signature. The block's `proof` proves
the signatures of its voters.

```python
class HeadVote(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=2)

    credentials: HeadVoteCredentials
    data: HeadVoteData
```

#### `HeadVoteMessage`

```python
class HeadVoteMessage(Container):
    validator_index: ValidatorIndex
    data: HeadVoteData
    signature: XMSSSignature
    proof: VRFProof
```

## Helpers

### Misc

#### Modified `is_valid_vrf_proof`

*Note*: The RANDAO reveal and the head vote open the leaf at index `slot`, in
the lower half of the VRF tree. The upper half holds the PTC secrets, so these
openings reveal nothing about PTC seats.

```python
def is_valid_vrf_proof(
    state: BeaconState,
    validator_index: ValidatorIndex,
    slot: Slot,
    proof: VRFProof,
) -> bool:
    # [Modified in EIP8453]
    if slot >= 2 ** (VRF_TREE_DEPTH - 1):
        return False
    return is_valid_vrf_leaf_proof(state, validator_index, Uint64(slot), proof)
```

#### New `is_valid_vrf_leaf_proof`

```python
def is_valid_vrf_leaf_proof(
    state: BeaconState,
    validator_index: ValidatorIndex,
    leaf_index: Uint64,
    proof: VRFProof,
) -> bool:
    """
    Check that ``proof`` reveals the secret that the leaf at ``leaf_index`` of
    the tree under the VRF root of the validator at ``validator_index`` commits
    to.
    """
    value = compute_vrf_leaf(proof[0], leaf_index)
    for height in range(VRF_TREE_DEPTH):
        if leaf_index // (2**height) % 2:
            value = keccak256(proof[height + 1] + value)
        else:
            value = keccak256(value + proof[height + 1])
    return value == state.validators[validator_index].vrf_root
```

#### New `compute_ptc_vrf_leaf_index`

*Note*: Each slot has its own PTC secret in the upper half of the VRF tree,
separate from the slot's secret in the lower half that the RANDAO reveal and the
head vote open. A head vote therefore reveals nothing about PTC seats.

```python
def compute_ptc_vrf_leaf_index(slot: Slot) -> Uint64:
    return Uint64(2 ** (VRF_TREE_DEPTH - 1) + slot)
```

#### New `is_valid_ptc_vrf_proof`

```python
def is_valid_ptc_vrf_proof(
    state: BeaconState,
    validator_index: ValidatorIndex,
    slot: Slot,
    proof: VRFProof,
) -> bool:
    if slot >= 2 ** (VRF_TREE_DEPTH - 1):
        return False
    return is_valid_vrf_leaf_proof(state, validator_index, compute_ptc_vrf_leaf_index(slot), proof)
```

#### Modified `compute_xmss_attestation_leaf_index`

A validator signs its target vote at a height at the target leaf of that height,
and its first timeout at a height at the first timeout leaf of that height. It
signs any later timeout at the overflow leaf of the round in which it signs it,
and it signs at most one attestation per round, so it uses each leaf at most
once.

```python
def compute_xmss_attestation_leaf_index(
    data: AttestationData, round: Round, overflow: Boolean
) -> Uint64:
    """
    Return the XMSS leaf at which an attestation with ``data`` is signed: the
    overflow leaf of ``round`` if ``overflow`` is set, and otherwise the target
    or first timeout leaf of the target height.
    """
    if overflow:
        start = XMSS_RESERVED_LEAVES + XMSS_TARGET_LEAVES + XMSS_FIRST_TIMEOUT_LEAVES
        return Uint64(start + round)
    if data.timeout:
        start = XMSS_RESERVED_LEAVES + XMSS_TARGET_LEAVES
        return Uint64(start + data.target.height)
    return Uint64(XMSS_RESERVED_LEAVES + data.target.height)
```

#### New `compute_round_at_slot`

```python
def compute_round_at_slot(slot: Slot) -> Round:
    """
    Return the round number at ``slot``.
    """
    return Round(slot // SLOTS_PER_ROUND)
```

#### New `compute_start_slot_at_round`

```python
def compute_start_slot_at_round(round: Round) -> Slot:
    """
    Return the start slot of ``round``.
    """
    return Slot(round) * SLOTS_PER_ROUND
```

#### New `compute_attestation_committee_slot`

*Note*: The committees are split in index order into blocks of
`ATTESTATION_COMMITTEES_PER_ROUND // SLOTS_PER_ROUND` committees, one block per
slot of a round. From one round to the next, neighbouring blocks swap slots: the
blocks in slots `(0, 1), (2, 3), ...` after an even round and in slots
`(1, 2), (3, 4), ...` after an odd round. Each block moves towards one end of
the round, stays there for one round and moves back, so it votes in every slot
twice every `2 * SLOTS_PER_ROUND` rounds. Consecutive votes of a committee are
`SLOTS_PER_ROUND - 1`, `SLOTS_PER_ROUND` or `SLOTS_PER_ROUND + 1` slots apart.

```python
def compute_attestation_committee_slot(round: Round, index: CommitteeIndex) -> Slot:
    """
    Return the slot of ``round`` assigned to the committee at ``index``.
    """
    committees_per_slot = ATTESTATION_COMMITTEES_PER_ROUND // Uint64(SLOTS_PER_ROUND)
    block = Uint64(index) // committees_per_slot
    period = 2 * Uint64(SLOTS_PER_ROUND)
    # Even blocks move towards the last slot first, odd blocks towards the first
    if block % 2 == 0:
        position = (block + Uint64(round)) % period
    else:
        position = (block + period - Uint64(round) % period) % period
    # Positions past the last slot walk back from it
    if position >= SLOTS_PER_ROUND:
        position = period - 1 - position
    return compute_start_slot_at_round(round) + Slot(position)
```

#### Modified `compute_aggregation_committee`

```python
def compute_aggregation_committee(
    state: BeaconState,
    slot: Slot,
    index: CommitteeIndex,
) -> AggregationCommittee:
    """
    Return the aggregation committee of the attestation committee at ``slot`` for
    ``index``, sampled by effective balance without duplicates.
    """
    epoch = compute_epoch_at_slot(slot)
    seed = sha256(
        get_seed(state, epoch, DOMAIN_SELECTION_PROOF) + uint_to_bytes(slot) + uint_to_bytes(index)
    )
    candidates = list(get_attestation_committee(state, epoch, index))
    aggregators: list[ValidatorIndex] = []
    while len(aggregators) < AGGREGATORS_PER_COMMITTEE and len(candidates) > 0:
        aggregator = compute_balance_weighted_selection(
            state,
            candidates,
            sha256(seed + uint_to_bytes(Uint64(len(aggregators)))),
            size=Uint64(1),
            shuffle_indices=False,
        )[0]
        aggregators.append(aggregator)
        candidates = [candidate for candidate in candidates if candidate != aggregator]
    return AggregationCommittee(data=aggregators)
```

#### Modified `compute_aggregation_committees`

The window stores one entry per attestation committee scheduled for the slot, in
committee index order. Each slot is assigned one contiguous block of indices.

```python
def compute_aggregation_committees(state: BeaconState, slot: Slot) -> AggregationCommittees:
    round = compute_round_at_slot(slot)
    committees_per_slot = ATTESTATION_COMMITTEES_PER_ROUND // Uint64(SLOTS_PER_ROUND)
    for start in range(0, ATTESTATION_COMMITTEES_PER_ROUND, committees_per_slot):
        if compute_attestation_committee_slot(round, CommitteeIndex(start)) == slot:
            return AggregationCommittees(
                data=[
                    compute_aggregation_committee(state, slot, CommitteeIndex(index))
                    for index in range(start, start + committees_per_slot)
                ]
            )
    raise AssertionError("No attestation committees assigned to slot")
```

#### Modified `compute_ptc`

```python
def compute_ptc(state: BeaconState, slot: Slot) -> PayloadTimelinessCommittee:
    """
    Get the payload timeliness committee for ``slot``, with possible duplicates.
    """
    epoch = compute_epoch_at_slot(slot)
    seed = sha256(get_seed(state, epoch, DOMAIN_PTC_ATTESTER) + uint_to_bytes(slot))
    # [Modified in EIP8453]
    indices = get_active_validator_indices(state, epoch)
    # [Modified in EIP8453]
    return PayloadTimelinessCommittee(
        data=compute_balance_weighted_selection(
            state,
            indices,
            seed,
            size=PTC_SIZE,
            shuffle_indices=True,
        )
    )
```

#### New `compute_ac_snapshot_seat_indices`

For a validator of weight `w`, the target expected ticket count is `w * T / W`,
where `T` is the committee size and `W` is the frozen total weight. The
validator receives the integer part plus one ticket with probability equal to
the fractional part. Rejection sampling draws a uniform residue modulo `W`. Each
ticket independently chooses a seat index uniformly, with replacement. A
validator's seat count is its ticket count. Repeated seat indices count as
separate tickets. A validator with zero weight receives no seats, including when
the snapshot holds no eligible weight, as after an upgrade with no active
validators. Clients may cache the total weight for each snapshot.

```python
def compute_ac_snapshot_seat_indices(
    snapshot: ACSnapshot,
    snapshot_number: Uint64,
    slot: Slot,
    validator_index: ValidatorIndex,
    secret: Bytes32,
    domain: DomainType,
    committee_size: Uint64,
) -> Sequence[Uint64]:
    if validator_index >= len(snapshot.weights):
        return []
    weight = snapshot.weights[validator_index]
    if weight == 0:
        return []
    total = sum(Uint64(weight) for weight in snapshot.weights)
    numerator = Uint64(weight) * committee_size
    count = numerator // total
    remainder = numerator % total
    seed = sha256(
        domain
        + snapshot.seed
        + uint_to_bytes(snapshot_number)
        + uint_to_bytes(slot)
        + uint_to_bytes(validator_index)
        + secret
    )
    if remainder > 0:
        # Accept a multiple of total draws. At most total < 2**56 draws are
        # rejected, so the rejection probability is below 1/256.
        limit = UINT64_MAX // total * total
        attempt = Uint64(0)
        while True:
            draw = bytes_to_uint64(sha256(seed + b"\x00" + uint_to_bytes(attempt))[:8])
            if draw < limit:
                if draw % total < remainder:
                    count += 1
                break
            attempt = Uint64(0) if attempt == UINT64_MAX else attempt + 1
    return [
        Uint64(
            bytes_to_uint64(sha256(seed + b"\x01" + uint_to_bytes(Uint64(ticket)))[:8])
            % committee_size
        )
        for ticket in range(count)
    ]
```

### Predicates

#### Modified `is_valid_indexed_attestation`

```python
def is_valid_indexed_attestation(
    state: BeaconState,
    indexed_attestation: IndexedAttestation,
) -> bool:
    """
    Check if ``indexed_attestation`` is not empty, has sorted and unique
    indices, selects a leaf its data may use and has a valid stark proof.
    """
    # Verify indices are sorted and unique
    indices = indexed_attestation.attesting_indices
    if (
        len(indices) == 0
        # [Modified in EIP8453]
        or len(indices) > MAX_VALIDATORS_PER_AGGREGATE
        or list(indices) != sorted(set(indices))
    ):
        return False
    # [New in EIP8453]
    data = indexed_attestation.data
    round = indexed_attestation.round
    overflow = indexed_attestation.overflow
    if not is_valid_attestation_leaf(data, round, overflow):
        return False
    pubkeys = [state.validators[index].pubkey for index in indices]
    # [Modified in EIP8453]
    domain = get_domain(state, DOMAIN_FINALITY_ATTESTER, indexed_attestation.epoch)
    signing_root = compute_signing_root(data, domain)
    # [Modified in EIP8453]
    leaf_index = compute_xmss_attestation_leaf_index(data, round, overflow)
    statement = XMSSAggregateStatement(pubkeys=pubkeys, leaf_index=leaf_index, message=signing_root)
    return stark_verify_aggregates([statement], indexed_attestation.proof)
```

#### New `is_valid_attestation_leaf`

*Note*: Only a timeout may use the overflow leaf. A verifier never asks whether
a timeout at a height leaf was the signer's first at that height, and a timeout
counts the same at either leaf.

```python
def is_valid_attestation_leaf(data: AttestationData, round: Round, overflow: Boolean) -> bool:
    """
    Check if an attestation with ``data`` may be signed at the leaf that
    ``round`` and ``overflow`` select, within its range.
    """
    if overflow:
        if not data.timeout:
            return False
        return round < XMSS_OVERFLOW_LEAVES
    if data.timeout:
        return data.target.height < XMSS_FIRST_TIMEOUT_LEAVES
    return data.target.height < XMSS_TARGET_LEAVES
```

#### New `is_well_formed_attestation_data`

```python
def is_well_formed_attestation_data(data: AttestationData) -> bool:
    """
    Check if the height pair and the finality pair of ``data`` have valid
    forms.
    """
    if data.target.height == 0 or data.target.root == Root():
        return False
    if data.finality == HeightCheckpoint.empty():
        return True
    return data.finality.root != Root() and data.finality.height < data.target.height
```

#### New `has_pending_finality`

```python
def has_pending_finality(state: BeaconState) -> bool:
    """
    Check if ``state`` holds a justification that is not yet finalized.
    """
    return state.pending_finality.checkpoint.height > 0
```

#### New `is_valid_attestation_data`

```python
def is_valid_attestation_data(state: BeaconState, data: AttestationData) -> bool:
    """
    Check if ``data`` names the current target checkpoint of ``state``, or
    names its previous target checkpoint with a pending finality pair.
    """
    if data.target == state.target_checkpoint:
        return True
    # A vote for the previous target counts only through a pending finality pair
    return (
        is_previous_target_attestation_data(state, data)
        and has_pending_finality(state)
        and state.pending_finality.checkpoint == data.finality
    )
```

#### New `is_previous_target_attestation_data`

```python
def is_previous_target_attestation_data(state: BeaconState, data: AttestationData) -> bool:
    """
    Check if ``data`` names the previous target checkpoint of ``state``.
    """
    previous_target = state.previous_target_checkpoint
    return previous_target.height > 0 and data.target == previous_target
```

#### New `is_double_target_vote`

```python
def is_double_target_vote(data_1: AttestationData, data_2: AttestationData) -> bool:
    """
    Check if ``data_1`` and ``data_2`` are target votes for different roots
    at the same height.
    """
    if data_1.timeout:
        return False
    if data_2.timeout:
        return False
    if data_1.target.height != data_2.target.height:
        return False
    if data_1.target.root == data_2.target.root:
        return False
    return True
```

#### New `is_conflicting_with_finality_pair`

*Note*: A timeout that names the root of the finality pair does not conflict
with it.

```python
def is_conflicting_with_finality_pair(data: AttestationData, finality: HeightCheckpoint) -> bool:
    """
    Check if ``data`` votes at the height of the non-empty ``finality`` pair
    for another root, as a target vote or a timeout.
    """
    if finality == HeightCheckpoint.empty():
        return False
    if data.target.height != finality.height:
        return False
    if data.target.root != finality.root:
        return True
    return False
```

#### Modified `is_slashable_attestation_data`

*Note*: The function `is_slashable_attestation_data` is rewritten for the
finality gadget.

```python
def is_slashable_attestation_data(data_1: AttestationData, data_2: AttestationData) -> bool:
    """
    Check if ``data_1`` and ``data_2`` are slashable according to the finality
    gadget rules.
    """
    if is_double_target_vote(data_1, data_2):
        return True
    if is_conflicting_with_finality_pair(data_1, data_2.finality):
        return True
    if is_conflicting_with_finality_pair(data_2, data_1.finality):
        return True
    return False
```

#### Modified `is_eligible_for_activation`

```python
def is_eligible_for_activation(state: BeaconState, validator: Validator) -> bool:
    """
    Check if ``validator`` is eligible for activation.
    """
    return (
        # [Modified in EIP8453]
        # Placement in queue is finalized
        validator.activation_eligibility_epoch <= compute_epoch_at_slot(state.finalized_slot)
        # Has not yet been activated
        and validator.activation_epoch == FAR_FUTURE_EPOCH
    )
```

#### Modified `is_active_builder`

```python
def is_active_builder(state: BeaconState, builder_index: BuilderIndex) -> bool:
    """
    Check if the builder at ``builder_index`` is active for the given ``state``.
    """
    builder = state.builders[builder_index]
    return (
        # [Modified in EIP8453]
        # Placement in builder list is finalized
        builder.deposit_epoch < compute_epoch_at_slot(state.finalized_slot)
        # Has not initiated exit
        and builder.withdrawable_epoch == FAR_FUTURE_EPOCH
    )
```

#### New `is_valid_head_vote_declarations`

```python
def is_valid_head_vote_declarations(body: BeaconBlockBody, slot: Slot) -> bool:
    declarations = body.head_vote_declarations
    if len(declarations) != len(body.head_vote_support_bits):
        return False
    if len(declarations) > 4 * HEAD_VOTE_COMMITTEE_SIZE:
        return False
    if declarations and (
        slot == GENESIS_SLOT or compute_epoch_at_slot(slot - 1) < EIP8453_FORK_EPOCH
    ):
        return False
    heads: dict[ValidatorIndex, set[tuple[Root, PayloadStatus]]] = {}
    for declaration in declarations:
        status = declaration.payload_status
        if status not in (PAYLOAD_STATUS_PENDING, PAYLOAD_STATUS_EMPTY, PAYLOAD_STATUS_FULL):
            return False
        if declaration.validator_index not in heads:
            heads[declaration.validator_index] = set()
        previous = heads[declaration.validator_index]
        head = (declaration.beacon_block_root, status)
        if head in previous:
            return False
        previous.add(head)
    return True
```

#### New `is_head_vote_same_slot`

```python
def is_head_vote_same_slot(state: BeaconState, data: HeadVoteData) -> bool:
    """
    Check if ``data`` votes for the block proposed at its slot.
    """
    if data.beacon_block_root != get_block_root_at_slot(state, data.slot):
        return False
    if data.slot == GENESIS_SLOT:
        return True
    if data.beacon_block_root == get_block_root_at_slot(state, data.slot - 1):
        return False
    return True
```

#### New `is_head_vote_payload_status_valid`

*Note*: The beacon state checks payload status against its retained canonical
block roots. A canonical block from the vote's own slot requires PENDING; a root
recorded at an earlier slot requires EMPTY or FULL. Non-canonical roots may name
same-slot siblings, so their slot is checked by store-aware paths when the block
is available. Clients should index retained roots by root, recording the
earliest retained slot for each root, to avoid scanning the history for each
vote.

```python
def is_head_vote_payload_status_valid(state: BeaconState, data: HeadVoteData) -> bool:
    if data.payload_status not in (
        PAYLOAD_STATUS_EMPTY,
        PAYLOAD_STATUS_FULL,
        PAYLOAD_STATUS_PENDING,
    ):
        return False

    oldest_slot = Slot(max(state.slot, SLOTS_PER_HISTORICAL_ROOT) - SLOTS_PER_HISTORICAL_ROOT)
    if (
        data.slot < state.slot
        and (data.slot > oldest_slot or (data.slot == GENESIS_SLOT and oldest_slot == GENESIS_SLOT))
        and is_head_vote_same_slot(state, data)
    ):
        return data.payload_status == PAYLOAD_STATUS_PENDING
    if data.payload_status == PAYLOAD_STATUS_PENDING:
        for slot in range(oldest_slot, min(data.slot, state.slot)):
            if get_block_root_at_slot(state, Slot(slot)) == data.beacon_block_root:
                return False
    return True
```

#### New `has_builder_payment_quorum`

```python
def has_builder_payment_quorum(participation: HeadVotePaymentVoters) -> bool:
    """
    Check whether the distinct voters reach the payment target.
    """
    return len(participation) == HEAD_VOTE_PAYMENT_TARGET
```

#### New `has_dynasty_quorum`

*Note*: `participation` has one entry per registered validator. The registry
only grows, so it is at least as long as `weights`.

```python
def has_dynasty_quorum(
    state: BeaconState, weights: DynastyWeights, participation: HeightParticipation
) -> bool:
    """
    Check if the unslashed validators whose ``participation`` entry is set hold
    at least two thirds of the total weight in ``weights``.
    Math safe up to ~1.4B ETH of total weight (1,431,655,765 increments),
    bounded by three times the maximum participating weight.
    """
    total_weight = Uint64(0)
    participating_weight = Uint64(0)
    for index in range(len(weights)):
        weight = get_dynasty_validator_weight(state, weights, ValidatorIndex(index))
        total_weight += weight
        if participation[index] and not state.validators[index].slashed:
            participating_weight += weight
    return participating_weight > 0 and participating_weight * 3 >= total_weight * 2
```

#### New `has_quorum`

A quorum needs two thirds of the weights of the previous dynasty and two thirds
of the weights of the current dynasty. A quorum in dynasty `d` and a quorum in
dynasty `d + 1` both hold two thirds of the weights of dynasty `d`, so they
share at least a third of those weights. A pending justification opened in
dynasty `d` cannot survive into dynasty `d + 2`, since entering it finalizes a
later block, so pending justifications need no removal at a dynasty switch.

```python
def has_quorum(state: BeaconState, participation: HeightParticipation) -> bool:
    """
    Check the quorum in the weights of both the previous and the current dynasty.
    """
    return has_dynasty_quorum(
        state, state.previous_dynasty_weights, participation
    ) and has_dynasty_quorum(state, state.dynasty_weights, participation)
```

#### New `is_selectable_validator`

```python
def is_selectable_validator(state: BeaconState, index: ValidatorIndex) -> bool:
    """
    Check if the validator at ``index`` has weight in an AC snapshot that can
    still select seats or proposers, or in the weights of the previous, current
    or next dynasty.
    """
    for snapshot_number in get_selecting_ac_snapshot_numbers(state):
        snapshot = state.ac_snapshots[snapshot_number % len(state.ac_snapshots)]
        if index < len(snapshot.weights) and snapshot.weights[index] > 0:
            return True
    for weights in (
        state.previous_dynasty_weights,
        state.dynasty_weights,
        state.next_dynasty_weights,
    ):
        if index < len(weights) and weights[index] > 0:
            return True
    return False
```

#### Modified `is_fully_withdrawable_validator`

*Note*: A slashed validator's withdrawable epoch is set when it is slashed, and
can come before its exit.

```python
def is_fully_withdrawable_validator(validator: Validator, balance: Gwei, epoch: Epoch) -> bool:
    """
    Check if ``validator`` is fully withdrawable.
    """
    return (
        has_execution_withdrawal_credential(validator)
        # [New in EIP8453]
        and validator.exit_epoch <= epoch
        and validator.withdrawable_epoch <= epoch
        and balance > 0
    )
```

#### Modified `is_in_inactivity_leak`

```python
def is_in_inactivity_leak(state: BeaconState) -> bool:
    # [Modified in EIP8453]
    return get_finality_delay(state) > MIN_ROUNDS_TO_INACTIVITY_LEAK
```

#### New `is_valid_aggregation_bits`

```python
def is_valid_aggregation_bits(state: BeaconState, epoch: Epoch, aggregate: Attestation) -> bool:
    """
    Check if the ``aggregation_bits`` of ``aggregate`` has one bit for each
    member of the attestation committees marked in its ``committee_bits``,
    within the aggregate limit.
    """
    committees_size = 0
    for committee_index in get_committee_indices(aggregate.committee_bits):
        committees_size += len(get_attestation_committee(state, epoch, committee_index))
    if committees_size > MAX_VALIDATORS_PER_AGGREGATE:
        return False
    return len(aggregate.aggregation_bits) == committees_size
```

### Beacon state accessors

#### Modified `get_aggregation_committee`

```python
def get_aggregation_committee(
    state: BeaconState,
    slot: Slot,
    index: CommitteeIndex,
) -> AggregationCommittee:
    """
    Return the aggregation committee of the attestation committee at ``slot`` for
    ``index``.
    """
    assert index < ATTESTATION_COMMITTEES_PER_ROUND
    assert compute_attestation_committee_slot(compute_round_at_slot(slot), index) == slot
    committees_per_slot = ATTESTATION_COMMITTEES_PER_ROUND // Uint64(SLOTS_PER_ROUND)
    position = index % committees_per_slot
    epoch = compute_epoch_at_slot(slot)
    state_epoch = get_current_epoch(state)
    if epoch < state_epoch:
        assert epoch + 1 == state_epoch
        return state.aggregation_committee_window[slot % SLOTS_PER_EPOCH][position]
    assert epoch <= state_epoch + MIN_SEED_LOOKAHEAD
    offset = Uint64(epoch - state_epoch + 1) * SLOTS_PER_EPOCH
    return state.aggregation_committee_window[offset + slot % SLOTS_PER_EPOCH][position]
```

#### Modified `get_attesting_indices`

```python
def get_attesting_indices(state: BeaconState, attestation: Attestation) -> set[ValidatorIndex]:
    """
    Return the set of attesting indices corresponding to ``aggregation_bits``
    and ``committee_bits``.
    """
    # [Modified in EIP8453]
    return get_aggregate_participants(state, attestation.epoch, attestation)
```

#### Modified `get_indexed_attestation`

```python
def get_indexed_attestation(
    state: BeaconState,
    attestation: Attestation,
    proof: AttestationProof,
) -> IndexedAttestation:
    """
    Return the indexed attestation corresponding to ``attestation`` and the
    ``proof`` of its attesters' signatures.
    """
    attesting_indices = get_attesting_indices(state, attestation)

    return IndexedAttestation(
        attesting_indices=AttestingIndices(data=sorted(attesting_indices)),
        data=attestation.data,
        proof=proof,
        # [New in EIP8453]
        epoch=attestation.epoch,
        # [New in EIP8453]
        round=attestation.round,
        # [New in EIP8453]
        overflow=attestation.overflow,
    )
```

#### Modified `get_attestation_statements`

Each attester signs at the XMSS leaf that the attestation's data, `round` and
`overflow` select.

*TODO*: Revisit the statements once the aggregation of attestations over
multiple slots is specified.

```python
def get_attestation_statements(
    state: BeaconState,
    attestation: Attestation,
) -> Sequence[XMSSAggregateStatement]:
    """
    Return, for each committee of ``attestation`` in order, the statement that the
    signatures of its attesters in that committee prove.
    """
    # [Modified in EIP8453]
    epoch = attestation.epoch
    domain = get_domain(state, DOMAIN_FINALITY_ATTESTER, epoch)
    message = compute_signing_root(attestation.data, domain)
    leaf_index = compute_xmss_attestation_leaf_index(
        attestation.data, attestation.round, attestation.overflow
    )
    statements = []
    committee_offset = 0
    for committee_index in get_committee_indices(attestation.committee_bits):
        committee = get_attestation_committee(state, epoch, committee_index)
        pubkeys = [
            state.validators[validator_index].pubkey
            for i, validator_index in enumerate(committee)
            if attestation.aggregation_bits[committee_offset + i]
        ]
        statements.append(
            XMSSAggregateStatement(pubkeys=pubkeys, leaf_index=leaf_index, message=message)
        )
        committee_offset += len(committee)
    return statements
```

#### New `get_head_vote_statement`

*TODO*: Revisit once the proof of head vote signatures is specified.

```python
def get_head_vote_statement(state: BeaconState, vote: HeadVote) -> XMSSAggregateStatement:
    """
    Return the statement that the signatures of the voters of ``vote`` prove.
    """
    data = vote.data
    domain = get_domain(state, DOMAIN_HEAD_VOTE, compute_epoch_at_slot(data.slot))
    message = compute_signing_root(data, domain)
    leaf_index = compute_xmss_leaf_index(data.slot, LEAF_OFFSET_HEAD_VOTE)
    pubkeys = [
        state.validators[credential.validator_index].pubkey for credential in vote.credentials
    ]
    return XMSSAggregateStatement(pubkeys=pubkeys, leaf_index=leaf_index, message=message)
```

#### New `get_current_round`

```python
def get_current_round(state: BeaconState) -> Round:
    """
    Return the current round.
    """
    return compute_round_at_slot(state.slot)
```

#### New `get_previous_round`

```python
def get_previous_round(state: BeaconState) -> Round:
    """
    Return the previous round, or ``GENESIS_ROUND`` if that is
    the current round.
    """
    current_round = get_current_round(state)
    if current_round == GENESIS_ROUND:
        return GENESIS_ROUND
    return current_round - 1
```

#### New `get_attestation_committee`

*Note*: The committee at `index` holds the validators whose index is `index`
modulo `ATTESTATION_COMMITTEES_PER_ROUND`, in index order, that are eligible for
activation by `epoch` and have not exited by `epoch`. A validator's committee
index is fixed by its validator index. The committees include validators that
are not yet active, and validators that exit later; their signatures verify but
do not count.

*Note*: `process_registry_updates` sets `activation_eligibility_epoch` once, to
the epoch after the one being processed, and an exit epoch is set at least
`1 + MAX_SEED_LOOKAHEAD` epochs ahead. The committees of `epoch` are therefore
fixed before the start of `epoch`: two chains that share a block of `epoch` or
of a later epoch have the same committees of `epoch`. Every validator that is
active in a state whose target is in `epoch` is eligible for activation by
`epoch`, since its activation required its eligibility to be finalized.

```python
def get_attestation_committee(
    state: BeaconState, epoch: Epoch, index: CommitteeIndex
) -> AttestationCommittee:
    """
    Return the attestation committee at ``index`` for ``epoch``.
    """
    return AttestationCommittee(
        data=[
            ValidatorIndex(validator_index)
            for validator_index in range(
                index, len(state.validators), ATTESTATION_COMMITTEES_PER_ROUND
            )
            if state.validators[validator_index].activation_eligibility_epoch
            <= epoch
            < state.validators[validator_index].exit_epoch
        ]
    )
```

#### New `get_attestation_epoch`

*Note*: For a live attestation, the chain contains the target block. So the
committees of the target's epoch, and the signature domain, are the same on
every chain that can include an attestation, and an aggregate has one encoding
on all of them. The committees of an earlier epoch read from a later state are
the same, since eligibility and exit epochs are only ever set to later epochs.

```python
def get_attestation_epoch(state: BeaconState, data: AttestationData) -> Epoch:
    """
    Return the epoch of the committees and the signature domain of an
    attestation with ``data`` included in ``state``, the epoch of its target.
    """
    if is_previous_target_attestation_data(state, data):
        return compute_epoch_at_slot(state.previous_target_slot)
    return compute_epoch_at_slot(state.target_slot)
```

#### New `get_fg_duty_positions`

Return the position of each validator assigned to vote in `slot`, as used in
that slot's reward record. Implementations can cache the positions within an
epoch.

```python
def get_fg_duty_positions(state: BeaconState, slot: Slot) -> dict[ValidatorIndex, int]:
    epoch = compute_epoch_at_slot(slot)
    round = compute_round_at_slot(slot)
    positions = {}
    for committee in range(ATTESTATION_COMMITTEES_PER_ROUND):
        if compute_attestation_committee_slot(round, CommitteeIndex(committee)) != slot:
            continue
        for index in get_attestation_committee(state, epoch, CommitteeIndex(committee)):
            if is_active_validator(state.validators[index], epoch):
                positions[index] = len(positions)
    return positions
```

#### New `get_aggregate_participants`

```python
def get_aggregate_participants(
    state: BeaconState, epoch: Epoch, aggregate: Attestation
) -> set[ValidatorIndex]:
    """
    Return the validators marked in the ``aggregation_bits`` of ``aggregate``,
    which concatenates the attestation committees marked in its
    ``committee_bits`` for ``epoch``.
    """
    participants: set[ValidatorIndex] = set()
    committee_offset = 0
    for committee_index in get_committee_indices(aggregate.committee_bits):
        committee = get_attestation_committee(state, epoch, committee_index)
        for i, validator_index in enumerate(committee):
            if aggregate.aggregation_bits[committee_offset + i]:
                participants.add(validator_index)
        committee_offset += len(committee)
    return participants
```

#### New `is_last_ac_snapshot_dynasty`

```python
def is_last_ac_snapshot_dynasty(dynasty: Dynasty) -> bool:
    return dynasty % AC_SNAPSHOT_CYCLE_LENGTH == AC_SNAPSHOT_CYCLE_LENGTH - 1
```

#### New `get_proposer_snapshot_number`

Proposers are drawn from one sealed AC snapshot at a time. A snapshot starts
selecting proposers `PROPOSER_SNAPSHOT_DELAY` epochs after its seed epoch, once
a finalized slot after its seed epoch is known, and selects them until the next
snapshot starts. A snapshot whose seal is final was captured by an ancestor of
the finalized block, so every branch that descends from that block holds the
same snapshot. Passing `FAR_FUTURE_EPOCH` as `finalized_epoch` gives the
snapshot that is due by the clock alone. Until the newer snapshot of the cycle
qualifies, the older one selects; after the upgrade, both are the bootstrap
snapshot.

```python
def get_proposer_snapshot_number(
    state: BeaconState, epoch: Epoch, finalized_epoch: Epoch
) -> Uint64:
    cycle = Uint64(state.dynasty // AC_SNAPSHOT_CYCLE_LENGTH)
    snapshot_numbers = [cycle + 1]
    if is_last_ac_snapshot_dynasty(state.dynasty):
        # Captured on entry to the last dynasty of the cycle
        snapshot_numbers = [cycle + 2, cycle + 1]
    for snapshot_number in snapshot_numbers:
        snapshot = state.ac_snapshots[snapshot_number % len(state.ac_snapshots)]
        if (
            finalized_epoch > snapshot.seed_epoch
            and epoch >= snapshot.seed_epoch + PROPOSER_SNAPSHOT_DELAY
        ):
            return snapshot_number
    return cycle
```

#### New `get_selecting_ac_snapshot_numbers`

The ring holds snapshot `n` at index `n % 3`. During cycle `c`, snapshots `c`
and `c + 1` select seats and proposers. In the first dynasty of a cycle, seats
of slots in the previous dynasty still come from snapshot `c - 1`. In the last
dynasty of a cycle, snapshot `c + 2`, captured on entry to it, can select
proposers. In the other dynasties the third entry selects nothing. Each cycle
has at least two dynasties, so the two cases never coincide.

```python
def get_selecting_ac_snapshot_numbers(state: BeaconState) -> Sequence[Uint64]:
    """
    Return the numbers of the AC snapshots that can still select seats or
    proposers on this chain.
    """
    cycle = Uint64(state.dynasty // AC_SNAPSHOT_CYCLE_LENGTH)
    snapshot_numbers = [cycle, cycle + 1]
    if state.dynasty % AC_SNAPSHOT_CYCLE_LENGTH == 0 and cycle > 0:
        snapshot_numbers.append(cycle - 1)
    if is_last_ac_snapshot_dynasty(state.dynasty):
        snapshot_numbers.append(cycle + 2)
    return snapshot_numbers
```

#### New `compute_snapshot_proposer_index`

The proposer of a slot is drawn in proportion to the snapshot's frozen weights,
with the snapshot's seed. The draw does not use the snapshot number, so the two
bootstrap copies draw the same proposer. Clients may cache the cumulative
weights of each snapshot and search them. A validator slashed after capture can
still be drawn, and its slot is then empty. A validator that exited after
capture can still be drawn and propose. A snapshot's whole schedule is public
from its seal, at least `PROPOSER_SNAPSHOT_DELAY` epochs before it is used.

```python
def compute_snapshot_proposer_index(snapshot: ACSnapshot, slot: Slot) -> ValidatorIndex:
    total = sum(Uint64(weight) for weight in snapshot.weights)
    assert total > 0
    seed = sha256(DOMAIN_BEACON_PROPOSER + snapshot.seed + uint_to_bytes(slot))
    # Accept a multiple of total draws, so the residue is uniform
    limit = UINT64_MAX // total * total
    attempt = Uint64(0)
    while True:
        draw = bytes_to_uint64(sha256(seed + uint_to_bytes(attempt))[:8])
        if draw < limit:
            break
        attempt += 1
    remaining = draw % total
    index = 0
    while remaining >= Uint64(snapshot.weights[index]):
        remaining -= Uint64(snapshot.weights[index])
        index += 1
    return ValidatorIndex(index)
```

#### New `get_snapshot_proposer_index`

```python
def get_snapshot_proposer_index(
    state: BeaconState, slot: Slot, finalized_epoch: Epoch
) -> ValidatorIndex:
    snapshot_number = get_proposer_snapshot_number(
        state, compute_epoch_at_slot(slot), finalized_epoch
    )
    snapshot = state.ac_snapshots[snapshot_number % len(state.ac_snapshots)]
    return compute_snapshot_proposer_index(snapshot, slot)
```

#### New `is_valid_proposer_index`

A block at `state.slot` may be signed by the proposer drawn from the snapshot
due by the clock, or by the proposer drawn from the snapshot this chain has
finalized. The two are the same except while a due snapshot's seal waits for
finality. Fork choice decides which of them the node accepts.

```python
def is_valid_proposer_index(state: BeaconState, proposer_index: ValidatorIndex) -> bool:
    clock_due_proposer_index = state.proposer_lookahead[state.slot % SLOTS_PER_EPOCH]
    finalized_epoch = compute_epoch_at_slot(state.finalized_slot)
    finalized_proposer_index = get_snapshot_proposer_index(state, state.slot, finalized_epoch)
    return proposer_index in (clock_due_proposer_index, finalized_proposer_index)
```

#### Modified `get_beacon_proposer_indices`

*Note*: The proposer lookahead holds the proposers drawn from the snapshot due
by the clock. It no longer reads the chain's RANDAO mix or live balances.

```python
def get_beacon_proposer_indices(state: BeaconState, epoch: Epoch) -> ProposerIndices:
    start_slot = compute_start_slot_at_epoch(epoch)
    return ProposerIndices(
        data=[
            get_snapshot_proposer_index(state, Slot(start_slot + offset), FAR_FUTURE_EPOCH)
            for offset in range(SLOTS_PER_EPOCH)
        ]
    )
```

#### Modified `get_beacon_proposer_index`

*Note*: Once the block of `state.slot` is processed, its proposer is the one in
the block header. For a missed slot, it is the proposer due by the clock.

```python
def get_beacon_proposer_index(state: BeaconState) -> ValidatorIndex:
    if state.latest_block_header.slot == state.slot:
        return state.latest_block_header.proposer_index
    return state.proposer_lookahead[state.slot % SLOTS_PER_EPOCH]
```

#### New `compute_snapshot_seat_count`

For dynasty `d` and cycle length `C`, use snapshots numbered `d // C` and
`d // C + 1`. The boundary index is `(d % C) * (committee_size // C)`. Seat
indices below it use the newer snapshot; seat indices at or above it use the
older snapshot. Storage uses the snapshot number modulo three. Draws use the
full number, so seats staying with a snapshot retain their draws for the same
slot across a rollover. The count includes one seat per winning ticket,
including repeated seat indices.

```python
def compute_snapshot_seat_count(
    snapshots: ACSnapshots,
    dynasty: Dynasty,
    slot: Slot,
    validator_index: ValidatorIndex,
    secret: Bytes32,
    domain: DomainType,
    committee_size: Uint64,
) -> Uint64:
    snapshot_number = Uint64(dynasty // AC_SNAPSHOT_CYCLE_LENGTH)
    seats_per_dynasty = committee_size // AC_SNAPSHOT_CYCLE_LENGTH
    snapshot_boundary_index = (dynasty % AC_SNAPSHOT_CYCLE_LENGTH) * seats_per_dynasty
    old_indices = compute_ac_snapshot_seat_indices(
        snapshots[snapshot_number % len(snapshots)],
        snapshot_number,
        slot,
        validator_index,
        secret,
        domain,
        committee_size,
    )
    new_indices = compute_ac_snapshot_seat_indices(
        snapshots[(snapshot_number + 1) % len(snapshots)],
        snapshot_number + 1,
        slot,
        validator_index,
        secret,
        domain,
        committee_size,
    )
    indices = [index for index in old_indices if index >= snapshot_boundary_index] + [
        index for index in new_indices if index < snapshot_boundary_index
    ]
    return Uint64(len(indices))
```

#### New `compute_ac_seat_count`

```python
def compute_ac_seat_count(
    snapshots: ACSnapshots,
    dynasty: Dynasty,
    slot: Slot,
    validator_index: ValidatorIndex,
    secret: Bytes32,
) -> Uint64:
    return compute_snapshot_seat_count(
        snapshots,
        dynasty,
        slot,
        validator_index,
        secret,
        DOMAIN_HEAD_VOTE_COMMITTEE,
        HEAD_VOTE_COMMITTEE_SIZE,
    )
```

#### New `compute_ptc_seat_count`

PTC seats are drawn from the same snapshots and dynasty as head vote seats, with
their own domain and the PTC secret for the slot.

```python
def compute_ptc_seat_count(
    snapshots: ACSnapshots,
    dynasty: Dynasty,
    slot: Slot,
    validator_index: ValidatorIndex,
    secret: Bytes32,
) -> Uint64:
    return compute_snapshot_seat_count(
        snapshots, dynasty, slot, validator_index, secret, DOMAIN_PTC_COMMITTEE, PTC_SIZE
    )
```

#### New `get_dynasty_at_slot`

`dynasty_start_slot` is the first slot whose committees use the state's dynasty,
`DYNASTY_START_DELAY` slots after the block that entered it. Each slot has one
dynasty: the state's own from `dynasty_start_slot` on, and the one before it for
earlier slots. The first dynasty starts at the fork. Only AC committees wait for
the start slot: the FG weights rotate at the block that enters the dynasty. The
result is meaningful only from `previous_dynasty_start_slot` on, since the state
does not record when older dynasties started.

```python
def get_dynasty_at_slot(state: BeaconState, slot: Slot) -> Dynasty:
    if state.dynasty == 0 or slot >= state.dynasty_start_slot:
        return state.dynasty
    return Dynasty(state.dynasty - 1)
```

#### New `get_head_vote_seat_count`

Seats count under the dynasty of the duty slot on the chain of `state`, see
`get_dynasty_at_slot`. Block inclusion uses the including block's entering
state. A duty before the start of the state's previous dynasty contributes no
seats. Fork choice and the validator duty use the dynasty that the node's store
gives the slot instead, which is the same one unless chains entered the dynasty
in different slots.

The draft uses the registered RANDAO tree. A proposer reveal also reveals the
proposer's AC opening for that slot, and an AC vote reveals the voter's RANDAO
secret for that slot. The sampler uses the authenticated secret, whose leaf
commitment is checked by `is_valid_vrf_proof`. The commitment itself can appear
in another slot's proof and is not the lottery input.

```python
def get_head_vote_seat_count(
    state: BeaconState, slot: Slot, validator_index: ValidatorIndex, proof: VRFProof
) -> Uint64:
    if compute_epoch_at_slot(slot) < EIP8453_FORK_EPOCH:
        return Uint64(0)
    if validator_index >= len(state.validators):
        return Uint64(0)
    if slot < state.previous_dynasty_start_slot:
        return Uint64(0)
    if not is_valid_vrf_proof(state, validator_index, slot, proof):
        return Uint64(0)

    dynasty = get_dynasty_at_slot(state, slot)
    return compute_ac_seat_count(state.ac_snapshots, dynasty, slot, validator_index, proof[0])
```

#### New `get_dynasty_validator_weight`

*Note*: A validator's weight is its frozen weight in `weights`, multiplied by
`EJECTION_INACTIVITY_SCORE**2 - inactivity_score**2`. The weight reaches zero at
`EJECTION_INACTIVITY_SCORE` and is at most `2**43`.

*Note*: The inactivity scores are live while the weights are frozen, and scores
can differ between branches. Two quorums on different branches can then be
measured with different discounts, so the one-third intersection of `has_quorum`
is exact only for undiscounted weights. Whether to count undiscounted weights or
scores frozen at capture is open, and is decided with the inactivity leak.

```python
def get_dynasty_validator_weight(
    state: BeaconState, weights: DynastyWeights, index: ValidatorIndex
) -> Uint64:
    """
    Return the weight of the validator at ``index`` in ``weights``, discounted by
    its inactivity score.
    """
    if index >= len(weights):
        return Uint64(0)
    inactivity_score = min(state.inactivity_scores[index], EJECTION_INACTIVITY_SCORE)
    inactivity_weight = (
        EJECTION_INACTIVITY_SCORE * EJECTION_INACTIVITY_SCORE - inactivity_score * inactivity_score
    )
    return Uint64(weights[index]) * inactivity_weight
```

#### New `get_departing_balance`

```python
def get_departing_balance(state: BeaconState, index: ValidatorIndex) -> Gwei:
    """
    Return the stake of the validator at ``index`` that has left the departure
    queue and is not yet paid out: popped and released partial withdrawals, and
    the whole effective balance after a popped exit or consolidation.
    """
    balance = Gwei(0)
    for withdrawal in state.pending_partial_withdrawals:
        if withdrawal.validator_index == index:
            balance += withdrawal.amount
    for departure in state.popped_departures:
        if departure.validator_index != index:
            continue
        if departure.kind == DEPARTURE_KIND_PARTIAL_WITHDRAWAL:
            balance += departure.amount
        else:
            balance += state.validators[index].effective_balance
    return balance
```

#### New `get_dynasty_weights`

A validator that is active, unslashed and not released counts with its stake
less what has left the departure queue. A partial withdrawal paid in this epoch
has left the balance before the effective balance follows, hence the smaller of
the two. A validator whose place in the activation queue is finalized counts
with its effective balance, and is activated when these weights are used.

```python
def get_dynasty_weights(state: BeaconState) -> DynastyWeights:
    """
    Return the weights of the validators that count in the quorums of the next
    dynasty.
    """
    epoch = get_current_epoch(state)
    weights = []
    for index, validator in enumerate(state.validators):
        if (
            is_active_validator(validator, epoch)
            # Released validators have a real exit epoch
            and validator.exit_epoch >= EXIT_QUEUED_EPOCH
            and not validator.slashed
        ):
            stake = min(validator.effective_balance, state.balances[index])
            stake = saturating_sub(stake, get_departing_balance(state, ValidatorIndex(index)))
            weights.append(Uint16(stake // EFFECTIVE_BALANCE_INCREMENT))
        elif (
            is_eligible_for_activation(state, validator)
            # A deposit with a legacy public key exits on creation
            and validator.exit_epoch == FAR_FUTURE_EPOCH
        ):
            weights.append(Uint16(validator.effective_balance // EFFECTIVE_BALANCE_INCREMENT))
        else:
            weights.append(Uint16(0))
    return DynastyWeights(data=weights)
```

#### New `get_oldest_selecting_capture_dynasty`

The weights of the previous dynasty were captured on entry to the dynasty two
before the current one; those of the current and next dynasty later. The first
dynasties use the weights captured at the upgrade, which count as dynasty zero.
With the current capture schedule, snapshot `c` of cycle `c` always selects and
was captured no later, so it sets the minimum; the term for the previous
dynasty's weights keeps the rule correct if the schedule changes.

```python
def get_oldest_selecting_capture_dynasty(state: BeaconState) -> Dynasty:
    """
    Return the oldest capture dynasty among the weights that can still count:
    the weights of the previous dynasty and every AC snapshot that can still
    select.
    """
    capture_dynasties = [Dynasty(saturating_sub(state.dynasty, 2))]
    for snapshot_number in get_selecting_ac_snapshot_numbers(state):
        snapshot = state.ac_snapshots[snapshot_number % len(state.ac_snapshots)]
        capture_dynasties.append(snapshot.capture_dynasty)
    return min(capture_dynasties)
```

#### Modified `get_pending_balance_to_withdraw`

*Note*: Queued and popped partial withdrawals count, so a full exit or a
consolidation still waits for them, and a second partial withdrawal cannot
overdraw.

```python
def get_pending_balance_to_withdraw(state: BeaconState, validator_index: ValidatorIndex) -> Gwei:
    balance = Gwei(0)
    for withdrawal in state.pending_partial_withdrawals:
        if withdrawal.validator_index == validator_index:
            balance += withdrawal.amount
    # [New in EIP8453]
    for departure in state.pending_departures:
        if (
            departure.validator_index == validator_index
            and departure.kind == DEPARTURE_KIND_PARTIAL_WITHDRAWAL
        ):
            balance += departure.amount
    # [New in EIP8453]
    for departure in state.popped_departures:
        if (
            departure.validator_index == validator_index
            and departure.kind == DEPARTURE_KIND_PARTIAL_WITHDRAWAL
        ):
            balance += departure.amount
    return balance
```

#### New `get_departure_count`

```python
def get_departure_count(state: BeaconState, kind: Uint8) -> Uint64:
    """
    Return the number of queued and popped departures of ``kind``.
    """
    count = Uint64(0)
    for departure in state.pending_departures:
        if departure.kind == kind:
            count += 1
    for departure in state.popped_departures:
        if departure.kind == kind:
            count += 1
    return count
```

#### Modified `get_finality_delay`

*Note*: The function `get_finality_delay` is rewritten to measure the delay in
rounds. The finality gadget can finalize a block of the current round, so the
delay stops at zero rather than going negative.

```python
def get_finality_delay(state: BeaconState) -> Round:
    previous_round = get_previous_round(state)
    finalized_round = compute_round_at_slot(state.finalized_slot)
    if finalized_round > previous_round:
        return Round(0)
    return previous_round - finalized_round
```

#### New `get_round_base_reward_per_increment`

```python
def get_round_base_reward_per_increment(state: BeaconState) -> Gwei:
    total_balance_root = integer_squareroot(get_total_active_balance(state))
    return EFFECTIVE_BALANCE_INCREMENT * ROUND_REWARD_FACTOR // total_balance_root
```

#### New `get_fg_rewards`

Return the attester's and the including proposer's rewards before the fixed
penalty. For a vote included `d >= 1` slots after its first inclusion slot, let
`r = (7/8) * (23/24)**(d - 1)` and `x = (d - 1) / (FG_REWARD_WINDOW - 1)`. The
attester retains `r` of its reward and the proposer `2**(-d) + x * r / 4`, both
multiplied by the taper `(1 - x**3)**3`. A vote whose attester reward rounds to
zero earns neither payment.

```python
def get_fg_rewards(base_reward: Gwei, delay: Slot, timeout: bool = False) -> tuple[Gwei, Gwei]:
    if delay >= FG_REWARD_WINDOW:
        return Gwei(0), Gwei(0)
    gross = Uint256(base_reward) * (1 if timeout else 2)
    attester = gross * Uint256(FG_ATTESTER_WEIGHT)
    proposer = gross * Uint256(FG_PROPOSER_WEIGHT)
    denominator = Uint256(WEIGHT_DENOMINATOR)
    if delay > 0:
        elapsed = Uint256(delay - 1)
        span = Uint256(FG_REWARD_WINDOW - 1)
        taper = (span**3 - elapsed**3) ** 3
        retention_num = 7 * 23**elapsed
        retention_den = 8 * 24**elapsed
        halvings = 2 ** Uint256(delay)
        scale = 4 * span * halvings
        attester *= taper * retention_num * scale
        proposer *= taper * (4 * span * retention_den + elapsed * retention_num * halvings)
        denominator *= span**9 * retention_den * scale
    attester_reward = Gwei(attester // denominator)
    if attester_reward == 0:
        return Gwei(0), Gwei(0)
    return attester_reward, Gwei((proposer + denominator - 1) // denominator)
```

### Beacon state mutators

#### New `process_fg_rewards`

Return whether `data` earned a reward or recorded activity for an earlier voting
slot. A vote included in its own voting slot only records activity for that
slot. A reward first earned during the validator's next voting slot also carries
into that slot's duties: the progress reward if the target is the same, and the
finality reward if the same pair is still pending.

```python
def process_fg_rewards(
    state: BeaconState, data: AttestationData, indices: Sequence[ValidatorIndex], epoch: Epoch
) -> bool:
    current = state.reward_history[state.slot % len(state.reward_history)]
    current_positions = get_fg_duty_positions(state, state.slot)
    recorded = False
    proposer_reward = Gwei(0)
    for age in range(min(FG_REWARD_WINDOW, state.slot) + 1):
        voting_slot = state.slot - age
        row = state.reward_history[voting_slot % len(state.reward_history)]
        if len(row.flags) == 0 or epoch < row.finalized_epoch:
            continue
        components = []
        if data.target == row.target:
            components.append(PROGRESS_FLAG_INDEX)
        if row.finality != HeightCheckpoint.empty() and data.finality == row.finality:
            components.append(FINALITY_FLAG_INDEX)
        if not components:
            continue
        positions = current_positions if age == 0 else get_fg_duty_positions(state, voting_slot)
        for index in indices:
            if index not in positions or state.validators[index].slashed:
                continue
            pos = positions[index]
            flags = row.flags[pos]
            if data.target == row.target and not (
                has_flag(flags, ACTIVITY_FLAG_INDEX) or has_flag(flags, PROGRESS_FLAG_INDEX)
            ):
                row.flags[pos] = add_flag(row.flags[pos], ACTIVITY_FLAG_INDEX)
                recorded |= age > 0
            if age == 0:
                continue
            delay = Slot(age - 1)
            base = Gwei(row.increments[pos]) * row.reward_per_increment
            for component in components:
                if has_flag(row.flags[pos], component):
                    continue
                timeout = component == PROGRESS_FLAG_INDEX and bool(data.timeout)
                attester, proposer = get_fg_rewards(base, delay, timeout)
                if attester == 0:
                    continue
                flags = add_flag(ParticipationFlags(0), component)
                if timeout:
                    flags = add_flag(flags, TIMEOUT_REWARD_FLAG_INDEX)
                row.flags[pos] |= flags
                recorded = True
                if delay > 0:
                    increase_balance(state, index, attester)
                    proposer_reward += proposer
                if not has_flag(state.rewarded_flags[index], component) and (
                    (component == PROGRESS_FLAG_INDEX and data.target == current.target)
                    or (component == FINALITY_FLAG_INDEX and data.finality == current.finality)
                ):
                    state.rewarded_flags[index] |= flags
                    if index in current_positions:
                        current_pos = current_positions[index]
                        current.flags[current_pos] |= flags
    if proposer_reward > 0:
        increase_balance(state, get_beacon_proposer_index(state), proposer_reward)
    return recorded
```

#### Modified `initiate_validator_exit`

*Note*: The exit churn still runs when the exit is requested, but its epoch only
paces the departure. The validator stays active, with its duties and weight,
until `process_departure_releases` sets its exit and withdrawable epochs.

```python
def initiate_validator_exit(state: BeaconState, index: ValidatorIndex) -> None:
    """
    Initiate the exit of the validator with index ``index``.
    """
    # Return if validator already initiated exit
    validator = state.validators[index]
    if validator.exit_epoch != FAR_FUTURE_EPOCH:
        return

    # [Modified in EIP8453]
    # Queue the departure at the epoch the exit churn assigns
    churn_epoch = compute_exit_epoch_and_update_churn(state, validator.effective_balance)
    validator.exit_epoch = EXIT_QUEUED_EPOCH
    state.pending_departures.append(
        PendingDeparture(
            validator_index=index,
            kind=DEPARTURE_KIND_EXIT,
            target_index=index,
            amount=Gwei(0),
            churn_epoch=churn_epoch,
        )
    )
```

#### Modified `initiate_validator_consolidation`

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
    # [Modified in EIP8453]
    # Queue the departure at the epoch the consolidation churn assigns
    churn_epoch = compute_consolidation_epoch_and_update_churn(
        state, source_validator.effective_balance
    )
    source_validator.exit_epoch = EXIT_QUEUED_EPOCH
    state.pending_departures.append(
        PendingDeparture(
            validator_index=source_index,
            kind=DEPARTURE_KIND_CONSOLIDATION,
            target_index=target_index,
            amount=Gwei(0),
            churn_epoch=churn_epoch,
        )
    )
```

#### Modified `slash_validator`

*Note*: A slashed validator does not go through the departure queue or the exit
churn. It is left out of the next capture of dynasty weights and exits in
`process_registry_updates` once no weights that can still count include it. Its
withdrawable epoch is set once, here, so `process_slashings` applies its
correlated penalty once. It is withdrawable at the later of its exit and
`EPOCHS_PER_SLASHINGS_VECTOR` epochs after the slashing.

```python
def slash_validator(
    state: BeaconState,
    slashed_index: ValidatorIndex,
    whistleblower_index: ValidatorIndex | None = None,
) -> None:
    """
    Slash the validator with index ``slashed_index``.
    """
    epoch = get_current_epoch(state)
    validator = state.validators[slashed_index]
    # [Modified in EIP8453]
    if validator.exit_epoch >= EXIT_QUEUED_EPOCH:
        # Not yet released
        validator.exit_epoch = EXIT_QUEUED_EPOCH
        validator.withdrawable_epoch = Epoch(epoch + EPOCHS_PER_SLASHINGS_VECTOR)
    else:
        validator.withdrawable_epoch = max(
            validator.withdrawable_epoch, epoch + EPOCHS_PER_SLASHINGS_VECTOR
        )
    validator.slashed = Boolean(True)
    state.slashings[epoch % EPOCHS_PER_SLASHINGS_VECTOR] += validator.effective_balance
    slashing_penalty = validator.effective_balance // MIN_SLASHING_PENALTY_QUOTIENT_ELECTRA
    decrease_balance(state, slashed_index, slashing_penalty)

    # Apply proposer and whistleblower rewards
    proposer_index = get_beacon_proposer_index(state)
    if whistleblower_index is None:
        whistleblower_index = proposer_index
    whistleblower_reward = validator.effective_balance // WHISTLEBLOWER_REWARD_QUOTIENT_ELECTRA
    proposer_reward = whistleblower_reward * PROPOSER_WEIGHT // WEIGHT_DENOMINATOR
    increase_balance(state, proposer_index, proposer_reward)
    increase_balance(state, whistleblower_index, whistleblower_reward - proposer_reward)

    # Remove pending builder payments for blocks proposed by the slashed validator
    for payment_index, payment in enumerate(state.builder_pending_payments):
        if payment.proposer_index == slashed_index:
            state.builder_pending_payments[payment_index] = BuilderPendingPayment.empty()
```

## Beacon chain state transition function

### Modified `process_slots`

```python
def process_slots(state: BeaconState, slot: Slot) -> None:
    assert state.slot < slot
    while state.slot < slot:
        process_slot(state)
        # Process epoch on the start slot of the next epoch
        if (state.slot + 1) % SLOTS_PER_EPOCH == 0:
            process_epoch(state)
        state.slot = state.slot + 1
        # [New in EIP8453]
        open_fg_duties(state)
```

### Modified `process_slot`

*Note*: The block that moves the chain to a new height is the target of that
height, and a post-state cannot contain the root of its own block. So
`advance_height` leaves the root of `target_checkpoint` empty, and the next
`process_slot` fills it in, as it does for the state root of
`latest_block_header`.

```python
def process_slot(state: BeaconState) -> None:
    slot_index = state.slot % SLOTS_PER_HISTORICAL_ROOT
    # Cache state root
    previous_state_root = hash_tree_root(state)
    state.state_roots[slot_index] = previous_state_root
    # Cache latest block header state root
    if state.latest_block_header.state_root == Bytes32():
        state.latest_block_header.state_root = previous_state_root
    # Cache block root
    previous_block_root = hash_tree_root(state.latest_block_header)
    state.block_roots[slot_index] = previous_block_root
    # [New in EIP8453]
    # Cache target checkpoint root
    if state.target_checkpoint.root == Root():
        state.target_checkpoint.root = previous_block_root
    # [New in EIP8453]
    settle_fg_slot(state)
    # [New in EIP8453]
    process_inactivity_updates(state)
    # Unset the next payload availability
    next_slot_index = (state.slot + 1) % SLOTS_PER_HISTORICAL_ROOT
    state.execution_payload_availability[next_slot_index] = Boolean(False)
```

### Slot incentive processing

#### New `settle_fg_slot`

A missed block still charges the slot's proposer and pays the attesters whose
votes carried forward.

```python
def settle_fg_slot(state: BeaconState) -> None:
    if state.slot == 0:
        return
    voting_slot = state.slot - 1
    slot_index = voting_slot % len(state.reward_history)
    row = state.reward_history[slot_index]
    if len(row.flags) == 0:
        return
    component_count = 1 + int(row.finality != HeightCheckpoint.empty())
    produced = state.latest_block_header.slot == state.slot
    proposer = get_beacon_proposer_index(state)
    proposer_earned, proposer_penalty = Gwei(0), Gwei(0)
    for index, pos in get_fg_duty_positions(state, voting_slot).items():
        if state.validators[index].slashed:
            continue
        base = Gwei(row.increments[pos]) * row.reward_per_increment
        attester_gross, proposer_gross = get_fg_rewards(base, Slot(0))
        if attester_gross == 0:
            continue
        # A prompt timeout covers each party's penalty.
        attester_half, proposer_half = get_fg_rewards(base, Slot(0), timeout=True)
        flags = row.flags[pos]
        paid = int(has_flag(flags, PROGRESS_FLAG_INDEX)) + int(has_flag(flags, FINALITY_FLAG_INDEX))
        timeouts = int(has_flag(flags, TIMEOUT_REWARD_FLAG_INDEX))
        full = paid - timeouts
        earned = attester_gross * full + attester_half * timeouts
        penalty = attester_half * component_count
        if index == proposer:
            proposer_earned += earned
            proposer_penalty += penalty
        else:
            increase_balance(state, index, earned)
            decrease_balance(state, index, penalty)
        if produced:
            proposer_earned += proposer_gross * full + proposer_half * timeouts
        proposer_penalty += proposer_half * component_count
    increase_balance(state, proposer, proposer_earned)
    decrease_balance(state, proposer, proposer_penalty)
```

#### New `open_fg_duties`

A vote already rewarded for the same target or finality pair carries forward and
earns the first-slot reward again each round. A timeout carries forward at the
timeout rate.

```python
def open_fg_duties(state: BeaconState) -> None:
    finality = state.justified_checkpoint
    if finality.height <= state.finalized_checkpoint.height:
        finality = HeightCheckpoint.empty()
    row = FinalityRewardSlot(
        target=state.target_checkpoint.copy(),
        finality=finality.copy(),
        finalized_epoch=compute_epoch_at_slot(state.finalized_slot),
        reward_per_increment=get_round_base_reward_per_increment(state),
        increments=EffectiveBalanceIncrements(),
        flags=RoundParticipation(),
    )
    for index in get_fg_duty_positions(state, state.slot):
        validator = state.validators[index]
        increments = validator.effective_balance // EFFECTIVE_BALANCE_INCREMENT
        row.increments.append(Uint16(increments))
        flags = state.rewarded_flags[index]
        if state.progress_participation[index]:
            flags = add_flag(flags, ACTIVITY_FLAG_INDEX)
        if finality == HeightCheckpoint.empty():
            flags &= ~add_flag(ParticipationFlags(0), FINALITY_FLAG_INDEX)
        row.flags.append(flags)
    state.reward_history[state.slot % len(state.reward_history)] = row
```

#### Modified `process_inactivity_updates`

Update each assigned validator once its inclusion window has closed. This keeps
score changes in assignment order when several rounds have outstanding duties.

```python
def process_inactivity_updates(state: BeaconState) -> None:
    if state.slot < FG_REWARD_WINDOW:
        return
    voting_slot = state.slot - FG_REWARD_WINDOW
    row = state.reward_history[voting_slot % len(state.reward_history)]
    if len(row.flags) == 0:
        return
    for index, pos in get_fg_duty_positions(state, voting_slot).items():
        flags = row.flags[pos]
        participated = has_flag(flags, PROGRESS_FLAG_INDEX) or has_flag(flags, ACTIVITY_FLAG_INDEX)
        if participated and not state.validators[index].slashed:
            state.inactivity_scores[index] = saturating_sub(
                state.inactivity_scores[index], INACTIVITY_SCORE_RECOVERY_RATE
            )
        else:
            state.inactivity_scores[index] += INACTIVITY_SCORE_BIAS
            if state.inactivity_scores[index] >= EJECTION_INACTIVITY_SCORE:
                initiate_validator_exit(state, index)
```

*Note*: A validator gains `INACTIVITY_SCORE_BIAS` points for each missed height
vote once its inclusion window closes. Its weight falls with the square of its
score. The table below shows the weight of a validator that was fully active and
then stays offline. Weights are shown as a percentage of full weight. The
inactivity score itself affects voting weight. Ordinary missed-duty deductions
also apply. When the weight reaches zero, the validator is force-exited and
keeps its stake.

| Rounds offline | Inactivity score | Voting weight |
| -------------: | ---------------: | ------------: |
|              0 |                0 |       100.00% |
|          1,024 |            4,096 |        99.61% |
|          2,048 |            8,192 |        98.44% |
|          3,072 |           12,288 |        96.48% |
|          4,096 |           16,384 |        93.75% |
|          5,120 |           20,480 |        90.23% |
|          6,144 |           24,576 |        85.94% |
|          7,168 |           28,672 |        80.86% |
|          8,192 |           32,768 |        75.00% |
|          9,216 |           36,864 |        68.36% |
|         10,240 |           40,960 |        60.94% |
|         11,264 |           45,056 |        52.73% |
|         12,288 |           49,152 |        43.75% |
|         13,312 |           53,248 |        33.98% |
|         14,336 |           57,344 |        23.44% |
|         15,360 |           61,440 |        12.11% |
|         16,384 |           65,536 |         0.00% |

### Epoch processing

#### Modified `process_epoch`

```python
def process_epoch(state: BeaconState) -> None:
    # [Modified in EIP8453]
    # Removed `process_justification_and_finalization`
    # [Modified in EIP8453]
    # Removed `process_inactivity_updates`
    # [Modified in EIP8453]
    # Removed `process_rewards_and_penalties`
    process_registry_updates(state)
    process_slashings(state)
    process_eth1_data_reset(state)
    process_pending_deposits(state)
    process_pending_consolidations(state)
    process_builder_pending_payments(state)
    process_effective_balance_updates(state)
    process_slashings_reset(state)
    process_randao_mixes_reset(state)
    process_historical_summaries_update(state)
    # [Modified in EIP8453]
    # Removed `process_participation_flag_updates`
    process_proposer_lookahead(state)
    process_ptc_window(state)
    process_aggregation_committee_window(state)
    # [New in EIP8453]
    process_ac_snapshot_seed_update(state)
    process_preregistration_expiry(state)
```

#### Modified `process_builder_pending_payments`

*Note*: The function `process_builder_pending_payments` is rewritten to weigh
payments by the head votes recorded in `head_vote_participation`.

```python
def process_builder_pending_payments(state: BeaconState) -> None:
    """
    Processes the builder pending payments from the previous epoch.
    """
    for index in range(SLOTS_PER_EPOCH):
        payment = state.builder_pending_payments[index]
        if payment.withdrawal.amount == 0:
            continue
        if has_builder_payment_quorum(state.head_vote_participation[index]):
            state.builder_pending_withdrawals.append(payment.withdrawal)

    old_payments = state.builder_pending_payments[SLOTS_PER_EPOCH:]
    state.builder_pending_payments[:SLOTS_PER_EPOCH] = old_payments
    new_payments = [BuilderPendingPayment.empty() for _ in range(SLOTS_PER_EPOCH)]
    state.builder_pending_payments[SLOTS_PER_EPOCH:] = new_payments

    old_participation = state.head_vote_participation[SLOTS_PER_EPOCH:]
    state.head_vote_participation[:SLOTS_PER_EPOCH] = old_participation
    new_participation = [HeadVotePaymentVoters() for _ in range(SLOTS_PER_EPOCH)]
    state.head_vote_participation[SLOTS_PER_EPOCH:] = new_participation
```

#### Modified `process_registry_updates`

*Note*: Validators are activated at the dynasty switch instead, see
`activate_dynasty_validators`. An unslashed validator exits through the
departure queue, see `process_departure_releases`.

```python
def process_registry_updates(state: BeaconState) -> None:
    current_epoch = get_current_epoch(state)
    exit_epoch = compute_activation_exit_epoch(current_epoch)

    # [Modified in EIP8453]
    # Process activation eligibility, ejections and slashed exits
    for index, validator in enumerate(state.validators):
        if is_eligible_for_activation_queue(validator):
            validator.activation_eligibility_epoch = current_epoch + 1
        elif (
            is_active_validator(validator, current_epoch)
            and validator.effective_balance <= EJECTION_BALANCE
        ):
            initiate_validator_exit(state, ValidatorIndex(index))
        # [New in EIP8453]
        # A slashed validator exits once no weights that can still count include it
        if (
            validator.slashed
            and validator.exit_epoch == EXIT_QUEUED_EPOCH
            and not is_selectable_validator(state, ValidatorIndex(index))
        ):
            validator.exit_epoch = exit_epoch
```

#### New `process_ac_snapshot_seed_update`

Seal at the end of `snapshot.seed_epoch`, the first full epoch after capture,
using that epoch's completed RANDAO mix. A slashing before capture can change
which weights are recorded. In the last slot of the capture epoch, the block's
RANDAO reveal runs before capture, so that epoch's completed mix may already be
known when the weights are fixed.

```python
def process_ac_snapshot_seed_update(state: BeaconState) -> None:
    if not is_last_ac_snapshot_dynasty(state.dynasty):
        return
    epoch = get_current_epoch(state)
    snapshot = state.ac_snapshots[compute_next_ac_snapshot_index(state.dynasty)]
    if epoch == snapshot.seed_epoch:
        snapshot.seed = get_randao_mix(state, snapshot.seed_epoch)
```

#### Modified `process_pending_deposits`

```python
def process_pending_deposits(state: BeaconState) -> None:
    next_epoch = get_current_epoch(state) + 1
    # Deposits still consume the activation-only churn budget in Gloas.
    available_for_processing = state.deposit_balance_to_consume + get_activation_churn_limit(state)
    processed_amount = 0
    next_deposit_index = 0
    deposits_to_postpone = []
    is_churn_limit_reached = False

    for deposit in state.pending_deposits:
        # [Modified in EIP8453]
        # Check if deposit has been finalized, otherwise, stop processing.
        if deposit.slot > state.finalized_slot:
            break

        # Check if number of processed deposits has not reached the limit, otherwise, stop processing.
        if next_deposit_index >= MAX_PENDING_DEPOSITS_PER_EPOCH:
            break

        # Read validator state
        is_validator_exited = False
        is_validator_withdrawn = False
        # [Modified in PQ]
        pubkey = compute_deposit_pubkey(deposit.pubkey)
        validator_pubkeys = [validator.pubkey for validator in state.validators]
        if pubkey in validator_pubkeys:
            validator = state.validators[ValidatorIndex(validator_pubkeys.index(pubkey))]
            is_validator_exited = validator.exit_epoch < FAR_FUTURE_EPOCH
            is_validator_withdrawn = validator.withdrawable_epoch < next_epoch

        # [Modified in PQ]
        if is_validator_withdrawn or is_legacy_pubkey(deposit.pubkey):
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

*Note*: The height events of a block are processed once, after all of its
attestations.

```python
def process_block(state: BeaconState, block: BeaconBlock) -> None:
    parent_slot = state.latest_block_header.slot
    process_parent_execution_payload(state, block)
    process_block_header(state, block)
    process_withdrawals(state)
    process_execution_payload_bid(state, block.body.signed_execution_payload_bid)
    process_randao(state, block.body)
    process_eth1_data(state, block.body)
    # [Modified in EIP8453]
    process_operations(state, block.body, parent_slot)
    # [New in EIP8453]
    process_height_events(state)
```

#### Modified `process_block_header`

```python
def process_block_header(state: BeaconState, block: BeaconBlock) -> None:
    # Verify that the slots match
    assert block.slot == state.slot
    # Verify that the block is newer than latest block header
    assert block.slot > state.latest_block_header.slot
    # [Modified in EIP8453]
    # Verify that the proposer is drawn from the clock-due or the finalized snapshot
    assert is_valid_proposer_index(state, block.proposer_index)
    # Verify that the parent matches
    assert block.parent_root == hash_tree_root(state.latest_block_header)
    # Cache current block as the new latest block
    state.latest_block_header = BeaconBlockHeader(
        slot=block.slot,
        proposer_index=block.proposer_index,
        parent_root=block.parent_root,
        state_root=Root(),  # Overwritten in the next process_slot call
        body_root=hash_tree_root(block.body),
    )

    # Verify proposer is not slashed
    proposer = state.validators[block.proposer_index]
    assert not proposer.slashed
```

#### Operations

##### Modified `process_operations`

```python
def process_operations(
    state: BeaconState,
    body: BeaconBlockBody,
    parent_slot: Slot,
) -> None:
    assert len(body.deposits) == 0

    def for_ops(operations: Sequence[Any], fn: Callable[..., None], *args: Any) -> None:
        for operation in operations:
            fn(state, operation, *args)

    assert len(body.proposer_slashings) <= MAX_PROPOSER_SLASHINGS
    assert len(body.attester_slashings) <= MAX_ATTESTER_SLASHINGS_ELECTRA
    assert len(body.attestations) <= MAX_ATTESTATIONS_PQ
    # [New in EIP8453]
    assert len(body.head_votes) <= MAX_HEAD_VOTES
    assert sum(len(vote.credentials) for vote in body.head_votes) <= 2 * HEAD_VOTE_COMMITTEE_SIZE
    # [New in EIP8453]
    assert is_valid_head_vote_declarations(body, state.slot)

    for_ops(body.proposer_slashings, process_proposer_slashing)
    for_ops(body.attester_slashings, process_attester_slashing)
    # [Modified in EIP8453]
    for_ops(body.attestations, process_attestation)
    # [New in EIP8453]
    for_ops(body.head_votes, process_head_vote)
    process_stark(state, body)
    process_head_vote_rewards(state, body.head_votes, parent_slot)
```

##### Modified `process_stark`

*Note*: The block's `proof` proves the XMSS statements of its attestations,
followed by those of its head votes. Head vote VRF openings are verified in
`process_head_vote`; aggregating them requires LeanVM support for the Keccak-256
opening statement.

```python
def process_stark(state: BeaconState, body: BeaconBlockBody) -> None:
    statements = []
    for attestation in body.attestations:
        statements.extend(get_attestation_statements(state, attestation))
    for vote in body.head_votes:
        statements.append(get_head_vote_statement(state, vote))
    assert stark_verify_aggregates(statements, body.proof)
```

##### Attestations

###### Modified `process_attestation`

Each committee of an attestation must have reached its slot in the attestation's
round, as gossip requires, so no vote counts before its committee's slot. The
attestation must select a leaf that its data may use. A live attestation names
the current target, or the previous target with a pending finality pair. Its
committee epoch must match the epoch of that target. Any other attestation is
valid only if it earns a reward or records activity for a duty in the reward
window. A duty accepts committee epochs from the finalized epoch recorded at its
assignment. Clients can check for a matching duty before looking up the
committees.

A timeout earns the lower progress reward. A finality pair in the same
attestation still earns its full reward at that delay.

*Note*: At the target and first timeout leaves, `round` is not bound to the
signatures, so an aggregate of such votes can name a round before the one in
which they were signed. In blocks, the committee slot check therefore binds the
signing time only of timeouts at the overflow leaf. Gossip still checks the
`round` of each single attestation against the clock.

```python
def process_attestation(state: BeaconState, attestation: Attestation) -> None:
    data = attestation.data
    epoch = attestation.epoch
    assert is_well_formed_attestation_data(data)
    assert attestation.round <= get_current_round(state)
    # [New in EIP8453]
    assert is_valid_attestation_leaf(data, attestation.round, attestation.overflow)
    # [New in EIP8453]
    # Each committee has reached its slot in the attestation's round
    for committee_index in get_committee_indices(attestation.committee_bits):
        assert compute_attestation_committee_slot(attestation.round, committee_index) <= state.slot
    assert epoch <= get_current_epoch(state)
    live = is_valid_attestation_data(state, data)
    if live:
        assert epoch == get_attestation_epoch(state, data)
    if not live:
        assert (
            data.target == state.target_checkpoint
            or data.target.height < state.target_checkpoint.height
        )
    assert is_valid_aggregation_bits(state, epoch, attestation)
    indices = sorted(get_attesting_indices(state, attestation))
    recorded = process_fg_rewards(state, data, indices, epoch)
    assert live or recorded
    if not live:
        return
    pending = state.pending_finality
    credits_finality = has_pending_finality(state) and pending.checkpoint == data.finality
    for index in indices:
        if not is_active_validator(state.validators[index], get_current_epoch(state)):
            continue
        if credits_finality:
            pending.participation[index] = Boolean(True)
        if data.target == state.target_checkpoint:
            state.progress_participation[index] = Boolean(True)
            if not data.timeout:
                state.target_participation[index] = Boolean(True)
```

##### Head votes

###### New `process_head_vote`

*Note*: The beacon state credits a distinct voter for the canonical block of the
duty slot until the payment reaches its target. The epoch window matches the two
epochs of payment participation kept in state. A vote's slot must also be at or
after the start of the entering state's previous dynasty. Operations run before
dynasty advancement, so the block that enters a dynasty may include a duty that
subsequent blocks cannot. Each voter must win seats under the dynasty of the
vote's slot, see `get_head_vote_seat_count`. `process_stark` verifies the XMSS
signatures; this operation checks the raw VRF Merkle openings. Every eligible
voter can count once toward payment regardless of which seat indices they hold.

```python
def process_head_vote(state: BeaconState, vote: HeadVote) -> None:
    data = vote.data
    assert data.slot < state.slot
    assert data.slot >= state.previous_dynasty_start_slot
    assert compute_epoch_at_slot(data.slot) in (get_previous_epoch(state), get_current_epoch(state))
    assert is_head_vote_payload_status_valid(state, data)

    indices = [credential.validator_index for credential in vote.credentials]
    assert len(indices) > 0
    assert indices == sorted(set(indices))
    for credential in vote.credentials:
        assert (
            get_head_vote_seat_count(state, data.slot, credential.validator_index, credential.proof)
            > 0
        )

    if is_head_vote_same_slot(state, data):
        if compute_epoch_at_slot(data.slot) == get_current_epoch(state):
            participation_index = SLOTS_PER_EPOCH + data.slot % SLOTS_PER_EPOCH
        else:
            participation_index = data.slot % SLOTS_PER_EPOCH
        participation = state.head_vote_participation[participation_index]
        for index in indices:
            if has_builder_payment_quorum(participation):
                break
            if index not in participation:
                participation.append(index)
```

###### New `process_head_vote_rewards`

Only head votes from the previous slot earn rewards. An attester whose votes in
the block disagree on the head or payload status earns nothing, while the
proposer still earns one inclusion reward for each seat that attester holds. A
validator with several committee seats earns once per seat.

```python
def process_head_vote_rewards(state: BeaconState, head_votes: HeadVotes, parent_slot: Slot) -> None:
    timely_votes = [vote for vote in head_votes if vote.data.slot + 1 == state.slot]
    if len(timely_votes) == 0:
        return

    vote_slot = state.slot - 1
    correct_root = get_block_root_at_slot(state, vote_slot)
    if parent_slot == vote_slot:
        correct_status = PAYLOAD_STATUS_PENDING
    elif state.execution_payload_availability[parent_slot % SLOTS_PER_HISTORICAL_ROOT]:
        correct_status = PAYLOAD_STATUS_FULL
    else:
        correct_status = PAYLOAD_STATUS_EMPTY
    correct_indices: set[ValidatorIndex] = set()
    other_indices: set[ValidatorIndex] = set()
    seat_counts = {}
    for vote in timely_votes:
        indices = []
        for credential in vote.credentials:
            index = credential.validator_index
            indices.append(index)
            if index not in seat_counts:
                seat_counts[index] = get_head_vote_seat_count(
                    state, vote_slot, index, credential.proof
                )
        if (
            vote.data.beacon_block_root == correct_root
            and vote.data.payload_status == correct_status
        ):
            correct_indices.update(indices)
        else:
            other_indices.update(indices)
    included_indices = correct_indices | other_indices
    rewarded_indices = correct_indices - other_indices

    active_increments = get_total_active_balance(state) // EFFECTIVE_BALANCE_INCREMENT
    total_base_rewards = get_round_base_reward_per_increment(state) * active_increments
    divisor = WEIGHT_DENOMINATOR * Uint64(SLOTS_PER_ROUND) * HEAD_VOTE_COMMITTEE_SIZE
    reward = total_base_rewards * HEAD_VOTE_WEIGHT // divisor

    for index in rewarded_indices:
        if not state.validators[index].slashed:
            increase_balance(state, index, reward * seat_counts[index])
    included_seats = sum(seat_counts[index] for index in included_indices)
    increase_balance(state, get_beacon_proposer_index(state), reward * included_seats)
```

##### Deposit requests

###### Modified `add_validator_to_registry`

```python
def add_validator_to_registry(
    state: BeaconState,
    pubkey: XMSSPubkey,
    vrf_root: Root,
    withdrawal_credentials: Bytes32,
    amount: Gwei,
) -> None:
    index = get_index_for_new_validator(state)
    validator = get_validator_from_deposit(pubkey, vrf_root, withdrawal_credentials, amount)
    set_or_append_list(state.validators, index, validator)
    set_or_append_list(state.balances, index, amount)
    set_or_append_list(state.inactivity_scores, index, Uint64(0))
    # [New in EIP8453]
    set_or_append_list(state.rewarded_flags, index, ParticipationFlags(0b0000_0000))
    # [New in EIP8453]
    set_or_append_list(state.target_participation, index, Boolean(False))
    # [New in EIP8453]
    set_or_append_list(state.progress_participation, index, Boolean(False))
    # [New in EIP8453]
    if has_pending_finality(state):
        set_or_append_list(state.pending_finality.participation, index, Boolean(False))
```

##### Withdrawal requests

###### Modified `process_withdrawal_request`

*Note*: A partial withdrawal is queued like an exit and paid only after its
release, so a validator cannot withdraw stake that still has weight. The queue
limit counts the partial withdrawals not yet released, so releases never
overflow `pending_partial_withdrawals`.

```python
def process_withdrawal_request(state: BeaconState, withdrawal_request: WithdrawalRequest) -> None:
    # Ignore requests that name a BLS public key
    if is_legacy_pubkey(withdrawal_request.validator_pubkey):
        return

    amount = withdrawal_request.amount
    is_full_exit_request = amount == FULL_EXIT_REQUEST_AMOUNT

    # [Modified in EIP8453]
    # If partial withdrawal queue is full, only full exits are processed
    partial_withdrawal_count = len(state.pending_partial_withdrawals) + get_departure_count(
        state, DEPARTURE_KIND_PARTIAL_WITHDRAWAL
    )
    if partial_withdrawal_count >= PENDING_PARTIAL_WITHDRAWALS_LIMIT and not is_full_exit_request:
        return

    validator_pubkeys = [validator.pubkey for validator in state.validators]
    # Verify pubkey exists
    request_pubkey = XMSSPubkey(withdrawal_request.validator_pubkey[16:])
    if request_pubkey not in validator_pubkeys:
        return
    index = ValidatorIndex(validator_pubkeys.index(request_pubkey))
    validator = state.validators[index]

    # Verify withdrawal credentials
    has_correct_credential = has_execution_withdrawal_credential(validator)
    is_correct_source_address = (
        validator.withdrawal_credentials[12:] == withdrawal_request.source_address
    )
    if not (has_correct_credential and is_correct_source_address):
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

    # Only allow partial withdrawals with compounding withdrawal credentials
    if (
        has_compounding_withdrawal_credential(validator)
        and has_sufficient_effective_balance
        and has_excess_balance
    ):
        to_withdraw = min(
            state.balances[index] - MIN_ACTIVATION_BALANCE - pending_balance_to_withdraw, amount
        )
        # [Modified in EIP8453]
        # Queue the departure at the epoch the exit churn assigns
        churn_epoch = compute_exit_epoch_and_update_churn(state, to_withdraw)
        state.pending_departures.append(
            PendingDeparture(
                validator_index=index,
                kind=DEPARTURE_KIND_PARTIAL_WITHDRAWAL,
                target_index=index,
                amount=to_withdraw,
                churn_epoch=churn_epoch,
            )
        )
```

##### Consolidation requests

###### Modified `process_consolidation_request`

*Note*: The queue limit counts the consolidations not yet released, so releases
never overflow `pending_consolidations`.

```python
def process_consolidation_request(
    state: BeaconState,
    consolidation_request: ConsolidationRequest,
) -> None:
    # Ignore requests that name a BLS public key
    if is_legacy_pubkey(consolidation_request.source_pubkey):
        return
    if is_legacy_pubkey(consolidation_request.target_pubkey):
        return

    if is_valid_switch_to_compounding_request(state, consolidation_request):
        validator_pubkeys = [validator.pubkey for validator in state.validators]
        request_source_pubkey = XMSSPubkey(consolidation_request.source_pubkey[16:])
        source_index = ValidatorIndex(validator_pubkeys.index(request_source_pubkey))
        switch_to_compounding_validator(state, source_index)
        return

    # Verify that source != target, so a consolidation cannot be used as an exit
    if consolidation_request.source_pubkey == consolidation_request.target_pubkey:
        return
    # [Modified in EIP8453]
    # If the pending consolidations queue is full, consolidation requests are ignored
    consolidation_count = len(state.pending_consolidations) + get_departure_count(
        state, DEPARTURE_KIND_CONSOLIDATION
    )
    if consolidation_count >= PENDING_CONSOLIDATIONS_LIMIT:
        return
    # If there is too little available consolidation churn limit, consolidation requests are ignored
    if get_consolidation_churn_limit(state) <= MIN_ACTIVATION_BALANCE:
        return

    validator_pubkeys = [validator.pubkey for validator in state.validators]
    # Verify pubkeys exists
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

    # Verify source withdrawal credentials
    has_correct_credential = has_execution_withdrawal_credential(source_validator)
    is_correct_source_address = (
        source_validator.withdrawal_credentials[12:] == consolidation_request.source_address
    )
    if not (has_correct_credential and is_correct_source_address):
        return

    # Verify that target has compounding withdrawal credentials
    if not has_compounding_withdrawal_credential(target_validator):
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

#### Height events

##### New `is_previous_height_justified`

```python
def is_previous_height_justified(state: BeaconState) -> bool:
    """
    Check if the chain entered the current height by justifying the previous one.
    """
    justified_height = state.justified_checkpoint.height
    return justified_height > 0 and justified_height + 1 == state.target_checkpoint.height
```

##### New `process_height_events`

*Note*: A target quorum justifies the current height only if the previous height
is not justified or is already finalized. Otherwise the height waits for its
predecessor, and a quorum of progress flags can still advance it after the
timeout delay.

Late finality pairs can finalize a checkpoint without opening a height; the
dynasty check runs only when a height opens.

```python
def process_height_events(state: BeaconState) -> None:
    # Finalize the pending justification with a quorum
    pending = state.pending_finality
    if has_pending_finality(state) and has_quorum(state, pending.participation):
        state.finalized_checkpoint = pending.checkpoint
        state.finalized_slot = pending.slot
        state.pending_finality = PendingFinality.empty()

    if has_quorum(state, state.target_participation) and (
        not is_previous_height_justified(state)
        or state.finalized_checkpoint.height == state.justified_checkpoint.height
    ):
        state.justified_checkpoint = state.target_checkpoint
        # The new justification replaces any pending one
        state.pending_finality = PendingFinality(
            checkpoint=state.target_checkpoint,
            slot=state.target_slot,
            participation=HeightParticipation(data=[Boolean(False)] * len(state.validators)),
        )
    elif not (
        has_quorum(state, state.progress_participation)
        # Timeouts count only after the delay
        and state.slot >= state.target_slot + TIMEOUT_DELAY_SLOTS
    ):
        return

    advance_height(state)
```

##### New `advance_dynasty`

The validator set changes only at a dynasty switch: the weights of the dynasty
rotate, the next AC snapshot is captured on entry to the last dynasty of a
cycle, and departures that no weights still able to count include are released.

The block that enters a dynasty records the slot from which the dynasty's
committees are used, `DYNASTY_START_DELAY` slots after its own.

```python
def advance_dynasty(state: BeaconState) -> None:
    state.dynasty += 1
    state.previous_dynasty_start_slot = state.dynasty_start_slot
    state.dynasty_start_slot = state.slot + DYNASTY_START_DELAY
    update_dynasty_weights(state)
    if is_last_ac_snapshot_dynasty(state.dynasty):
        update_ac_snapshots(state)
    process_departure_releases(state)
```

##### New `update_dynasty_weights`

The new dynasty uses the weights captured on entry to the previous one. Popping
departures before the capture makes this capture the first to leave them out.
The capture also runs before activation, while this dynasty's entrants are still
eligible for activation rather than active, so they keep their weight in the
next dynasty.

```python
def update_dynasty_weights(state: BeaconState) -> None:
    """
    Use the weights captured on entry to the previous dynasty for this dynasty,
    and capture the weights of the next one.
    """
    state.previous_dynasty_weights = state.dynasty_weights
    state.dynasty_weights = state.next_dynasty_weights
    process_pending_departures(state)
    state.next_dynasty_weights = get_dynasty_weights(state)
    activate_dynasty_validators(state)
```

##### New `process_pending_departures`

*Note*: Exits and consolidations use separate churns, so churn epochs are not
ordered along `pending_departures`, and every departure whose churn epoch has
passed is popped. `popped_departures` stays in pop order.

```python
def process_pending_departures(state: BeaconState) -> None:
    """
    Pop every departure whose churn epoch has passed, tagged with this dynasty.
    """
    epoch = get_current_epoch(state)
    remaining_departures = []
    for departure in state.pending_departures:
        if departure.churn_epoch > epoch:
            remaining_departures.append(departure)
            continue
        validator = state.validators[departure.validator_index]
        if validator.slashed:
            # A slashed validator exits in ``process_registry_updates``
            continue
        if departure.kind == DEPARTURE_KIND_PARTIAL_WITHDRAWAL:
            amount = departure.amount
        else:
            amount = validator.effective_balance
        state.popped_departures.append(
            PoppedDeparture(
                validator_index=departure.validator_index,
                kind=departure.kind,
                target_index=departure.target_index,
                amount=amount,
                capture_dynasty=state.dynasty,
            )
        )
    state.pending_departures = PendingDepartures(data=remaining_departures)
```

##### New `activate_dynasty_validators`

Entrants are active from the next epoch, so the duties of the current epoch do
not change. Until then they count in the weights of this dynasty but cannot
vote.

```python
def activate_dynasty_validators(state: BeaconState) -> None:
    """
    Activate the validators that enter with the weights of this dynasty.
    """
    activation_epoch = get_current_epoch(state) + 1
    for index, weight in enumerate(state.dynasty_weights):
        validator = state.validators[index]
        if weight > 0 and validator.activation_epoch == FAR_FUTURE_EPOCH:
            validator.activation_epoch = activation_epoch
```

##### New `process_departure_releases`

A popped departure is released once every weight that can still count was
captured at or after its capture dynasty. It exits at the first epoch outside
the lookahead and stays slashable for `MIN_VALIDATOR_WITHDRAWABILITY_DELAY` more
epochs. Capture dynasties never decrease along `popped_departures`, so the
released withdrawable epochs never decrease either. `pending_consolidations` and
`pending_partial_withdrawals`, whose processing stops at the first entry that is
not yet withdrawable, therefore stay ordered. Entries inherited at the fork stay
ahead, since their churn epochs come before every later churn epoch, which the
upgrade carries over.

```python
def process_departure_releases(state: BeaconState) -> None:
    """
    Release, in pop order, the departures that no weights still able to count
    include.
    """
    oldest_capture_dynasty = get_oldest_selecting_capture_dynasty(state)
    exit_epoch = compute_activation_exit_epoch(get_current_epoch(state))
    withdrawable_epoch = Epoch(exit_epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY)
    released_count = 0
    for departure in state.popped_departures:
        if departure.capture_dynasty > oldest_capture_dynasty:
            break
        released_count += 1
        validator = state.validators[departure.validator_index]
        if validator.slashed:
            # A slashed validator exits in ``process_registry_updates``
            continue
        if departure.kind == DEPARTURE_KIND_PARTIAL_WITHDRAWAL:
            state.pending_partial_withdrawals.append(
                PendingPartialWithdrawal(
                    validator_index=departure.validator_index,
                    amount=departure.amount,
                    withdrawable_epoch=withdrawable_epoch,
                )
            )
        else:
            validator.exit_epoch = exit_epoch
            validator.withdrawable_epoch = withdrawable_epoch
        if departure.kind == DEPARTURE_KIND_CONSOLIDATION:
            state.pending_consolidations.append(
                PendingConsolidation(
                    source_index=departure.validator_index,
                    target_index=departure.target_index,
                )
            )
    state.popped_departures = state.popped_departures[released_count:]
```

##### New `compute_next_ac_snapshot_index`

The ring entry that will become active at the next rollover.

```python
def compute_next_ac_snapshot_index(dynasty: Dynasty) -> Uint64:
    return (Uint64(dynasty // AC_SNAPSHOT_CYCLE_LENGTH) + 2) % 3
```

##### New `update_ac_snapshots`

At rollover, the third ring entry becomes the newest descriptor and the old
entry is retained for votes from the previous dynasty. Capture into the retired
entry on entry to the last dynasty of the cycle. Registry indices are
append-only on descendants of the capture block. The snapshot copies the weights
of the dynasty just entered, which were captured on entry to the previous one,
less the validators slashed since.

```python
def update_ac_snapshots(state: BeaconState) -> None:
    epoch = get_current_epoch(state)
    snapshots = state.ac_snapshots
    snapshots[compute_next_ac_snapshot_index(state.dynasty)] = ACSnapshot(
        weights=ACWeights(
            data=[
                Uint16(0) if state.validators[index].slashed else weight
                for index, weight in enumerate(state.dynasty_weights)
            ]
        ),
        seed=Bytes32(),
        seed_epoch=epoch + 1,
        capture_dynasty=Dynasty(state.dynasty - 1),
    )
```

##### New `is_dynasty_ready_to_advance`

A dynasty is entered only after the current one has started, so at most one
dynasty waits to start and each slot has the state's dynasty or the one before.
Rollover requires a finalized block from after the next descriptor's seal. It
also waits until the newer snapshot of the cycle selects proposers, so after
rollover the cycle's own snapshot is never newer than the proposer snapshot of a
chain that has not rolled over. Heights can advance while a dynasty waits.

```python
def is_dynasty_ready_to_advance(state: BeaconState) -> bool:
    # The current dynasty started before this slot
    if state.slot <= state.dynasty_start_slot:
        return False

    # A finalized block at or after the entry slot belongs to this dynasty. The
    # first dynasty was entered at the fork, where it also started.
    start_delay = DYNASTY_START_DELAY if state.dynasty > 0 else Slot(0)
    if state.finalized_checkpoint.height == 0:
        return False
    if state.finalized_slot + start_delay < state.dynasty_start_slot:
        return False

    if is_last_ac_snapshot_dynasty(state.dynasty):
        newer_snapshot_number = Uint64(state.dynasty // AC_SNAPSHOT_CYCLE_LENGTH) + 1
        newer_snapshot = state.ac_snapshots[newer_snapshot_number % len(state.ac_snapshots)]
        if get_current_epoch(state) < newer_snapshot.seed_epoch + PROPOSER_SNAPSHOT_DELAY:
            return False
        snapshot = state.ac_snapshots[compute_next_ac_snapshot_index(state.dynasty)]
        return compute_epoch_at_slot(state.finalized_slot) > snapshot.seed_epoch
    return True
```

##### New `advance_height`

```python
def advance_height(state: BeaconState) -> None:
    state.previous_target_checkpoint = state.target_checkpoint
    state.previous_target_slot = state.target_slot
    if state.target_checkpoint == state.justified_checkpoint:
        state.rewarded_flags = RoundParticipation(
            data=[ParticipationFlags(0)] * len(state.validators)
        )
    else:
        finality_flag = add_flag(ParticipationFlags(0), FINALITY_FLAG_INDEX)
        state.rewarded_flags = RoundParticipation(
            data=[flags & finality_flag for flags in state.rewarded_flags]
        )
    state.target_checkpoint = HeightCheckpoint(
        height=state.target_checkpoint.height + 1,
        # Filled in by the next ``process_slot``
        root=Root(),
    )
    state.target_slot = state.latest_block_header.slot
    state.target_participation = HeightParticipation(data=[Boolean(False)] * len(state.validators))
    state.progress_participation = HeightParticipation(
        data=[Boolean(False)] * len(state.validators)
    )

    if is_dynasty_ready_to_advance(state):
        advance_dynasty(state)
```
