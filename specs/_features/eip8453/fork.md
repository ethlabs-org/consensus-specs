# EIP8453 -- Fork Logic

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Configs](#configs)
- [Fork to EIP8453](#fork-to-eip8453)
  - [Fork trigger](#fork-trigger)
  - [Upgrading the state](#upgrading-the-state)

<!-- mdformat-toc end -->

## Introduction

EIP8453 activates decoupled consensus on a PQ chain. Validators and builders
retain their PQ registrations, keys, balances and pending execution requests.

## Configs

Warning: this configuration is not definitive.

| Name                   | Value                                 |
| ---------------------- | ------------------------------------- |
| `EIP8453_FORK_VERSION` | `Version("0xe1000000")`               |
| `EIP8453_FORK_EPOCH`   | `Epoch(18446744073709551615)` **TBD** |

## Fork to EIP8453

### Fork trigger

The fork is triggered at epoch `EIP8453_FORK_EPOCH`.

### Upgrading the state

If `state.slot % SLOTS_PER_EPOCH == 0` and
`compute_epoch_at_slot(state.slot) == EIP8453_FORK_EPOCH`, an irregular state
change is made to upgrade to EIP8453.

*Note*: The finality gadget starts at height 0 from the last finalized Casper
FFG checkpoint, and the target of height 1 is the latest block before the
upgrade. Participation in the last epoch before the upgrade is not rewarded. The
first FG reward duties are assigned in the slot following the upgrade. That is
the first slot whose confirmation update can use EIP-8453 head votes.

AC starts at dynasty zero with snapshot boundary index zero. Snapshots zero and
one use the eligible weights at the fork and the completed pre-fork RANDAO mix
(the genesis mix at a genesis fork), with `seed_epoch` recording the epoch of
that mix. Their snapshot numbers distinguish their draws. The third entry
captures its first snapshot on entry to the last dynasty of the first cycle.

The upgrade keeps the proposer lookahead, so the proposers of the upgrade epoch
and the next are the ones that the chain announced before the upgrade. Later
proposers of the first cycle are drawn from the bootstrap snapshot, of which
both active snapshots are copies, so no slot of the first cycle is disputed
between chains that share the last block before the upgrade. Chains that split
earlier each capture their own bootstrap snapshot and so name their own
proposers. Once the last block before the upgrade is finalized, which is the
target of height 1, one of these chains remains.

*Note*: A node keeps the post-state of each block from before the upgrade, and
applies a block from before the upgrade with `pq.state_transition`. `on_block`
applies a block at or after the first slot of `EIP8453_FORK_EPOCH` whose parent
is from before the upgrade to the parent's kept post-state advanced with
`pq.process_slots` to that slot and upgraded with `upgrade_to_eip8453`, then
advanced with `process_slots` only if `block.slot` is later, followed by the
signature, `process_block` and state-root checks of `state_transition`. For a
block from before the upgrade, `on_execution_payload_envelope` verifies its
envelope with `pq.verify_execution_payload_envelope` on its kept post-state, and
the `execution_payload` gossip validation reads the kept post-state, so the
envelope signature is checked under the PQ fork version, and every other read of
`store.block_states[root]`, in fork choice, `update_finality`, gossip validation
and the validator guide, reads that state upgraded as above. See also the
modified
[`compute_new_state_root`](./validator.md#modified-compute_new_state_root).
*TODO*: Specify how the PQ store becomes the EIP-8453 store.

*Note*: Until the target of height 1 is finalized, the store's finalized block
is the last Casper checkpoint before the upgrade. Branches that split after it
and before the upgrade capture their own bootstrap snapshots, so they can name
different proposers in every slot, and a node that elects the proposer of one
branch does not count the other branch's blocks as proposals: view merge can
fail between such branches until height 1 is finalized. In that time
[`get_ac_dynasty_state`](./fork-choice/available-chain.md#new-get_ac_dynasty_state)
returns the upgraded state of the Casper checkpoint while no held state has
entered a later dynasty, so fork choice counts head vote and PTC seats under its
snapshots, which differ from those of every branch with a block after the
checkpoint, since its seed has no later RANDAO reveal. Blocks can then include
almost none of the head votes cast in that time, so builder payments miss their
quorum and head vote rewards are lost. This happens at every upgrade, also
without a fork, and lasts until height 1 is finalized, which takes longer if
finality is slow. Once it is finalized, the finalized state is the last block
before the upgrade, whose upgraded snapshots are those of the chain, and the
loss ends. This window is accepted.

The weights of the previous, current and next dynasty all start as the weights
captured at the fork, which count as captured on entry to dynasty zero. The
bootstrap snapshots copy them. They hold the active, unslashed validators that
have not initiated an exit, less their pending partial withdrawals. A validator
that initiated an exit or a consolidation before the fork keeps the exit epoch
it was given and has no weight. No validator is eligible for activation at the
fork, since the last epoch before it activated every eligible validator. A
validator whose activation epoch is still ahead at the fork has duties once
active, but weight only from the first capture after that.

Proposer and payload timeliness committee lookahead retain their own
requirements during epoch processing.

```python
def upgrade_to_eip8453(pre: pq.BeaconState) -> BeaconState:
    epoch = pq.get_current_epoch(pre)

    post = BeaconState(
        genesis_time=pre.genesis_time,
        genesis_validators_root=pre.genesis_validators_root,
        slot=pre.slot,
        fork=Fork(
            previous_version=pre.fork.current_version,
            current_version=EIP8453_FORK_VERSION,
            epoch=epoch,
        ),
        latest_block_header=pre.latest_block_header,
        block_roots=pre.block_roots,
        state_roots=pre.state_roots,
        historical_roots=pre.historical_roots,
        eth1_data=pre.eth1_data,
        eth1_data_votes=pre.eth1_data_votes,
        eth1_deposit_index=pre.eth1_deposit_index,
        validators=pre.validators,
        balances=pre.balances,
        randao_mixes=pre.randao_mixes,
        slashings=pre.slashings,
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
        inactivity_scores=pre.inactivity_scores,
        latest_block_hash=pre.latest_block_hash,
        next_withdrawal_index=pre.next_withdrawal_index,
        next_withdrawal_validator_index=pre.next_withdrawal_validator_index,
        historical_summaries=pre.historical_summaries,
        deposit_requests_start_index=pre.deposit_requests_start_index,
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
        ptc_window=pre.ptc_window,
        validator_preregistrations=pre.validator_preregistrations,
        builder_preregistrations=pre.builder_preregistrations,
        aggregation_committee_window=AggregationCommitteeWindow(),
        # [New in EIP8453]
        previous_target_checkpoint=HeightCheckpoint.empty(),
        # [New in EIP8453]
        target_checkpoint=HeightCheckpoint(
            height=Height(1),
            root=hash_tree_root(pre.latest_block_header),
        ),
        # [New in EIP8453]
        justified_checkpoint=HeightCheckpoint(
            height=Height(0),
            root=pre.finalized_checkpoint.root,
        ),
        # [New in EIP8453]
        finalized_checkpoint=HeightCheckpoint(
            height=Height(0),
            root=pre.finalized_checkpoint.root,
        ),
        # [New in EIP8453]
        previous_target_slot=Slot(0),
        # [New in EIP8453]
        target_slot=pre.latest_block_header.slot,
        # [New in EIP8453]
        finalized_slot=compute_start_slot_at_epoch(pre.finalized_checkpoint.epoch),
        # [New in EIP8453]
        target_participation=HeightParticipation(data=[Boolean(False)] * len(pre.validators)),
        # [New in EIP8453]
        progress_participation=HeightParticipation(data=[Boolean(False)] * len(pre.validators)),
        # [New in EIP8453]
        pending_finality=PendingFinality.empty(),
        # [New in EIP8453]
        head_vote_participation=HeadVoteParticipation(),
        # [New in EIP8453]
        dynasty=Dynasty(0),
        dynasty_start_slot=pre.slot,
        previous_dynasty_start_slot=pre.slot,
        ac_snapshots=ACSnapshots(),
        # [New in EIP8453]
        reward_history=FinalityRewardHistory(),
        # [New in EIP8453]
        rewarded_flags=RoundParticipation(data=[ParticipationFlags(0)] * len(pre.validators)),
        # [New in EIP8453]
        previous_dynasty_weights=DynastyWeights(),
        dynasty_weights=DynastyWeights(),
        next_dynasty_weights=DynastyWeights(),
        # [New in EIP8453]
        pending_departures=PendingDepartures(),
        popped_departures=PoppedDepartures(),
    )

    # [New in EIP8453]
    weights = get_dynasty_weights(post)
    post.previous_dynasty_weights = weights
    post.dynasty_weights = weights
    post.next_dynasty_weights = weights
    seed_epoch = epoch - 1 if epoch > GENESIS_EPOCH else GENESIS_EPOCH
    snapshot = ACSnapshot(
        weights=ACWeights(data=weights),
        seed=get_randao_mix(post, seed_epoch),
        seed_epoch=seed_epoch,
        capture_dynasty=Dynasty(0),
    )
    post.ac_snapshots[0] = snapshot
    post.ac_snapshots[1] = snapshot
    post.aggregation_committee_window = initialize_aggregation_committee_window(post)

    return post
```
