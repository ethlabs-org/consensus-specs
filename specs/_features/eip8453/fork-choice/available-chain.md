# EIP8453 -- Available Chain

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Constants](#constants)
  - [Time](#time)
- [Configs](#configs)
  - [Misc](#misc)
- [Head votes](#head-votes)
  - [New `ACVote`](#new-acvote)
  - [New `get_ac_vote_from_message`](#new-get_ac_vote_from_message)
  - [New `is_valid_head_vote_opening`](#new-is_valid_head_vote_opening)
  - [New `is_valid_head_vote_signature`](#new-is_valid_head_vote_signature)
  - [New `get_ac_dynasty_state`](#new-get_ac_dynasty_state)
  - [New `get_ac_snapshots_and_dynasty`](#new-get_ac_snapshots_and_dynasty)
  - [New `has_ac_seat`](#new-has_ac_seat)
  - [New `record_head_vote`](#new-record_head_vote)
  - [New `PTCVote`](#new-ptcvote)
  - [New `get_ptc_vote_from_message`](#new-get_ptc_vote_from_message)
  - [New `has_ptc_seat`](#new-has_ptc_seat)
- [Vote views at a cutoff](#vote-views-at-a-cutoff)
  - [New `get_node_receipt_time`](#new-get_node_receipt_time)
  - [New `get_vote_resolution_time`](#new-get_vote_resolution_time)
  - [New `get_head_votes_by_cutoff`](#new-get_head_votes_by_cutoff)
- [Seat tallies](#seat-tallies)
  - [New `count_head_vote_seats`](#new-count_head_vote_seats)
  - [New `count_ptc_seats`](#new-count_ptc_seats)
  - [New `get_equivocating_pubkeys`](#new-get_equivocating_pubkeys)
  - [New `count_non_equivocating_support_seats`](#new-count_non_equivocating_support_seats)
  - [New `compute_head_walk_score`](#new-compute_head_walk_score)
  - [New `count_opposing_seats`](#new-count_opposing_seats)
- [Lock state](#lock-state)
  - [New `ACLock`](#new-aclock)
  - [New `get_live_locks`](#new-get_live_locks)
  - [New `get_highest_live_lock_node`](#new-get_highest_live_lock_node)
  - [New `add_locks`](#new-add_locks)
  - [New `unlock`](#new-unlock)
- [Head walk](#head-walk)
  - [New `is_payload_ptc_vote`](#new-is_payload_ptc_vote)
  - [Modified `should_extend_payload`](#modified-should_extend_payload)
  - [Modified `get_payload_status_tiebreaker`](#modified-get_payload_status_tiebreaker)
  - [New `is_eligible_for_head_walk`](#new-is_eligible_for_head_walk)
  - [New `get_head_in_tree`](#new-get_head_in_tree)
- [Voter's merged view](#voters-merged-view)
  - [New `get_proposal_head`](#new-get_proposal_head)
  - [New `get_elected_proposer_index`](#new-get_elected_proposer_index)
  - [New `get_elected_tree`](#new-get_elected_tree)
  - [New `get_elected_frame`](#new-get_elected_frame)
  - [New `get_slot_proposals`](#new-get_slot_proposals)
  - [New `get_vote_for_declaration`](#new-get_vote_for_declaration)
  - [New `can_support_declared_head`](#new-can_support_declared_head)
  - [New `get_merged_head_votes`](#new-get_merged_head_votes)
  - [New `get_full_bound_root`](#new-get_full_bound_root)
  - [New `is_fresh_full_ready`](#new-is_fresh_full_ready)
  - [New `get_voter_subtree`](#new-get_voter_subtree)
- [Confirmation and new locks](#confirmation-and-new-locks)
  - [New `get_ac_confirmation_dynasties`](#new-get_ac_confirmation_dynasties)
  - [New `has_stable_dynasty`](#new-has_stable_dynasty)
  - [New `get_confirmed_head`](#new-get_confirmed_head)
  - [New `get_lock_path_candidates`](#new-get_lock_path_candidates)
  - [New `compute_fast_lock`](#new-compute_fast_lock)
  - [New `compute_slow_lock`](#new-compute_slow_lock)
  - [New `compute_fast_lock_expiry`](#new-compute_fast_lock_expiry)
  - [New `update_locks_and_confirmation`](#new-update_locks_and_confirmation)
  - [New `update_confirmation`](#new-update_confirmation)

<!-- mdformat-toc end -->

## Introduction

The available chain uses the shared
[fork-choice store](./local-store.md#modified-store) and the
[FG frame](./finality-gadget.md#new-get_fg_frame). Its live locks anchor the
[FG source](../fork-choice.md#new-get_ac_frame).

Each section uses only the sections before it:

- [Head votes](#head-votes): the vote, its admission checks and seats, and the
  vote pool.
- [Vote views at a cutoff](#vote-views-at-a-cutoff): the votes received, and
  those resolved as support, before given times.
- [Seat tallies](#seat-tallies): seat counts over a view: participation,
  support, head-walk score and opposition.
- [Lock state](#lock-state): live locks, their viable ancestors, adding locks
  and unlocking.
- [Head walk](#head-walk): the GHOST walk from the highest live lock, with the
  PTC payload tiebreak.
- [Voter's merged view](#voters-merged-view): what the head voter adds from
  current-slot proposals; `get_head` also uses its PTC merge.
- [Confirmation and new locks](#confirmation-and-new-locks): the node with a
  majority of support, and the fast and slow locks it creates.

The duties that use these sections:

| Duty                                                         | Runs                                         | Votes                                                                    | Locks                              |
| ------------------------------------------------------------ | -------------------------------------------- | ------------------------------------------------------------------------ | ---------------------------------- |
| [`get_head`](../fork-choice.md#modified-get_head)            | Any time                                     | Current slot from the support cutoff, else previous slot; all held votes | Reads; its election unlocks a copy |
| [`get_ac_proposal`](../fork-choice.md#new-get_ac_proposal)   | Slot start                                   | Previous slot; all held votes                                            | Unlocks a copy                     |
| [`get_ac_vote_head`](../fork-choice.md#new-get_ac_vote_head) | On reaching a proposal, by the head-vote due | Previous slot, frozen at its view freeze, plus proposal declarations     | Unlocks                            |
| [`update_confirmation`](#new-update_confirmation)            | Support cutoff, from `on_tick`               | Previous slot; support resolved before that slot's support cutoff        | Adds locks                         |
| [`get_ac_frame`](../fork-choice.md#new-get_ac_frame)         | From the support cutoff                      | None                                                                     | Reads                              |

## Constants

### Time

| Name               | Value        |
| ------------------ | ------------ |
| `INFINITE_TIME_MS` | `UINT64_MAX` |

## Configs

Slot timing uses the
[fork-choice time parameters](./local-store.md#time-parameters).

### Misc

| Name                  | Value        | Description                                              |
| --------------------- | ------------ | -------------------------------------------------------- |
| `SLOW_LOCK_WINDOW`    | `Slot(2**5)` | Slow-confirmation window and max lock duration, in slots |
| `FAST_LOCK_EXTENSION` | `Slot(2)`    | Slots added to the latest live fast expiry               |

Both `SLOW_LOCK_WINDOW` and `FAST_LOCK_EXTENSION` must be at least two, so that
a lock written for vote slot `slot` stays live through slot `slot + 2`.

## Head votes

### New `ACVote`

*Note*: The slot, signing key and head identify the vote. A validator's
registration is final before use: its index, signing key and registered VRF root
are fixed. All votes by one signing key in a slot have the same index and
secret.

```python
@dataclass(eq=True, frozen=True)
class ACVote:
    slot: Slot
    pubkey: XMSSPubkey
    supported_node: ForkChoiceNode
    validator_index: ValidatorIndex = field(compare=False)
    secret: Bytes32 = field(compare=False)
```

### New `get_ac_vote_from_message`

```python
def get_ac_vote_from_message(state: BeaconState, message: HeadVoteMessage) -> ACVote:
    data = message.data
    validator = state.validators[message.validator_index]
    supported_node = ForkChoiceNode(
        root=data.beacon_block_root,
        payload_status=data.payload_status,
    )
    return ACVote(
        slot=data.slot,
        pubkey=validator.pubkey,
        supported_node=supported_node,
        validator_index=message.validator_index,
        secret=message.proof[0],
    )
```

### New `is_valid_head_vote_opening`

```python
def is_valid_head_vote_opening(state: BeaconState, message: HeadVoteMessage) -> bool:
    # The head may be unknown, so only the payload status's range is checked
    # here. Resolution checks it against the head's slot.
    if message.data.payload_status not in (
        PAYLOAD_STATUS_EMPTY,
        PAYLOAD_STATUS_FULL,
        PAYLOAD_STATUS_PENDING,
    ):
        return False
    if compute_epoch_at_slot(message.data.slot) < EIP8453_FORK_EPOCH:
        return False
    if message.validator_index >= len(state.validators):
        return False
    return is_valid_vrf_proof(state, message.validator_index, message.data.slot, message.proof)
```

### New `is_valid_head_vote_signature`

```python
def is_valid_head_vote_signature(state: BeaconState, message: HeadVoteMessage) -> bool:
    domain = get_domain(state, DOMAIN_HEAD_VOTE, compute_epoch_at_slot(message.data.slot))
    signing_root = compute_signing_root(message.data, domain)
    leaf_index = compute_xmss_leaf_index(message.data.slot, LEAF_OFFSET_HEAD_VOTE)
    pubkey = state.validators[message.validator_index].pubkey
    return xmss_verify(pubkey, leaf_index, signing_root, message.signature)
```

### New `get_ac_dynasty_state`

The node's dynasty comes from the blocks it holds now: a post-state with the
highest dynasty, and among those one whose dynasty starts earliest. Blocks that
later fail the FG height filter count too; the filter still controls which heads
receive support. Chains can enter a dynasty in different slots, so its start
slot can differ between them, and the earliest one a node holds applies. A
dynasty activates a snapshot only after a finalized block follows its seal, so
states of one dynasty share their active snapshots, the only entries seats read,
and the start slot of the dynasty before.

The result is not pinned to a slot. Importing a block can change the next tally,
without revisiting locks or votes already prepared at their scheduled times. A
dynasty starts `DYNASTY_START_DELAY` slots after the block that enters it, so a
node normally holds that block well before the dynasty starts, and then every
node uses the same dynasty for a slot. Clients may cache the highest dynasty,
its earliest start slot and its snapshots, updated on block import.

A copy of the store with `dynasty_cutoff_ms` set reads only the blocks received
before that time, see
[`get_ac_vote_head`](../fork-choice.md#new-get_ac_vote_head).

```python
def get_ac_dynasty_state(store: Store) -> BeaconState:
    cutoff_ms = store.dynasty_cutoff_ms
    dynasty_state = store.block_states[store.finalized_checkpoint.root]
    for root, state in store.block_states.items():
        if cutoff_ms is not None and store.block_receipt_times[root] >= cutoff_ms:
            continue
        if state.dynasty > dynasty_state.dynasty or (
            state.dynasty == dynasty_state.dynasty
            and state.dynasty_start_slot < dynasty_state.dynasty_start_slot
        ):
            dynasty_state = state
    return dynasty_state
```

### New `get_ac_snapshots_and_dynasty`

AC seats depend only on the snapshots and the dynasty that indexes them, so this
returns both for the committees of `slot`: the node's highest dynasty once it
has started, and the dynasty before it until then.

```python
def get_ac_snapshots_and_dynasty(store: Store, slot: Slot) -> tuple[ACSnapshots, Dynasty]:
    state = get_ac_dynasty_state(store)
    return state.ac_snapshots, get_dynasty_at_slot(state, slot)
```

### New `has_ac_seat`

Check the lotteries of the node's highest dynasty, the two before and the one
after for a vote from a signed message, which has one opening. Tallies count a
vote only under the dynasty of its slot, so a vote admitted under another one
can propagate without contributing.

- The dynasty before is admitted for the voter's second walk, see
  [`get_ac_vote_head`](../fork-choice.md#new-get_ac_vote_head).
- The dynasty two before is admitted because a slot before the start of the
  highest dynasty is counted under the dynasty before it, and
  [`get_confirmed_head`](#new-get_confirmed_head) also counts it under that
  dynasty's neighbours.
- The dynasty after is admitted for a vote that arrives before the block that
  raises the node's dynasty. The node holds the vote when that block arrives,
  and counts it then. Such a vote exists only when the block reaches the node
  after the dynasty has started.

The snapshots of the highest dynasty also hold the draws of the dynasty after
it. Within a cycle, the next dynasty reads the same two snapshots. After the
last dynasty of a cycle, the next one draws every seat from the newer of the
two, which a node at the last dynasty already holds.

```python
def has_ac_seat(snapshots: ACSnapshots, dynasty: Dynasty, vote: ACVote) -> bool:
    # [Modified in EIP8453]
    admitted_dynasties = [
        Dynasty(admitted) for admitted in range(max(int(dynasty) - 2, 0), int(dynasty) + 2)
    ]
    for admitted_dynasty in admitted_dynasties:
        seat_count = compute_ac_seat_count(
            snapshots, admitted_dynasty, vote.slot, vote.validator_index, vote.secret
        )
        if seat_count > 0:
            return True
    return False
```

### New `record_head_vote`

```python
def record_head_vote(store: Store, vote: ACVote) -> None:
    """
    Store the vote with the time it was first received.
    """
    if vote.slot not in store.head_votes:
        store.head_votes[vote.slot] = []
    slot_pool = store.head_votes[vote.slot]
    if vote not in slot_pool:
        slot_pool.append(vote)
        store.head_vote_receipt_times[vote] = store.time_ms
```

### New `PTCVote`

*Note*: A held PTC vote with the PTC secret it opened, which its seats are drawn
with. All votes by one validator in a slot have the same secret.

```python
@dataclass(eq=True, frozen=True)
class PTCVote:
    slot: Slot
    validator_index: ValidatorIndex
    beacon_block_root: Root
    payload_present: Boolean
    blob_data_available: Boolean
    secret: Bytes32 = field(compare=False)
```

### New `get_ptc_vote_from_message`

```python
def get_ptc_vote_from_message(message: PayloadAttestationMessage) -> PTCVote:
    return PTCVote(
        slot=message.data.slot,
        validator_index=message.validator_index,
        beacon_block_root=message.data.beacon_block_root,
        payload_present=message.data.payload_present,
        blob_data_available=message.data.blob_data_available,
        secret=message.proof[0],
    )
```

### New `has_ptc_seat`

Check the PTC lotteries of the node's highest dynasty, the one before and the
one after. Unlike [`has_ac_seat`](#new-has_ac_seat), the dynasty two before is
not admitted, since PTC counts use only the dynasty that the store gives the
slot.

```python
def has_ptc_seat(snapshots: ACSnapshots, dynasty: Dynasty, vote: PTCVote) -> bool:
    admitted_dynasties = [dynasty, Dynasty(dynasty + 1)]
    if dynasty > 0:
        admitted_dynasties.append(Dynasty(dynasty - 1))
    for admitted_dynasty in admitted_dynasties:
        seat_count = compute_ptc_seat_count(
            snapshots, admitted_dynasty, vote.slot, vote.validator_index, vote.secret
        )
        if seat_count > 0:
            return True
    return False
```

## Vote views at a cutoff

### New `get_node_receipt_time`

*Note*: An *empty* or *pending* node uses the beacon block’s receipt time. A
*full* node uses the later of the beacon block and payload receipt times. A node
whose block, or payload for a *full* node, has not been received returns
`INFINITE_TIME_MS`.

```python
def get_node_receipt_time(store: Store, node: ForkChoiceNode) -> Uint64:
    """
    Return ``node`` receipt time.
    """
    if node.root not in store.block_receipt_times:
        return INFINITE_TIME_MS
    block_receipt_time = store.block_receipt_times[node.root]
    if node.payload_status != PAYLOAD_STATUS_FULL:
        return block_receipt_time
    if node.root not in store.payload_receipt_times:
        return INFINITE_TIME_MS
    return max(block_receipt_time, store.payload_receipt_times[node.root])
```

### New `get_vote_resolution_time`

*Note*: A vote resolves once its head is received, descends from the finalized
checkpoint, is no later than the vote, and has the payload status its slot
requires: *pending* for a block of the vote's slot, *empty* or *full* for an
earlier one. For unresolved votes `INFINITE_TIME_MS` is returned.

```python
def get_vote_resolution_time(store: Store, vote: ACVote) -> Uint64:
    """
    Return the resolution time of the vote.
    """
    supported_node = vote.supported_node
    block_root = supported_node.root
    vote_receipt_time = store.head_vote_receipt_times[vote]

    # Votes must support received blocks belonging to the FG frame
    if block_root not in store.blocks or not is_ancestor_root(
        store, block_root, store.finalized_checkpoint.root
    ):
        return INFINITE_TIME_MS

    # The head is no later than the vote, and the payload status fits its slot
    head_slot = store.blocks[block_root].slot
    if head_slot > vote.slot:
        return INFINITE_TIME_MS
    if (head_slot == vote.slot) != (supported_node.payload_status == PAYLOAD_STATUS_PENDING):
        return INFINITE_TIME_MS

    # A full vote without a received payload has no receipt time and stays unresolved
    return max(vote_receipt_time, get_node_receipt_time(store, supported_node))
```

### New `get_head_votes_by_cutoff`

*Note*: Builds an AC view from the slot's votes using locally observed receipt
and resolution times.

```python
def get_head_votes_by_cutoff(
    store: Store, slot: Slot, receipt_threshold_ms: Uint64, resolution_threshold_ms: Uint64
) -> tuple[set[ACVote], set[ACVote]]:
    """
    Return the votes for ``slot`` received before ``receipt_threshold_ms``, and
    the subset resolved before ``resolution_threshold_ms``.
    """
    if slot not in store.head_votes:
        return set(), set()
    votes = {
        vote
        for vote in store.head_votes[slot]
        if store.head_vote_receipt_times[vote] < receipt_threshold_ms
    }
    support_votes = {
        vote for vote in votes if get_vote_resolution_time(store, vote) < resolution_threshold_ms
    }
    return votes, support_votes
```

## Seat tallies

### New `count_head_vote_seats`

Each vote names one head. Count a validator's seats once per slot, even if it
voted for multiple heads. The count uses the dynasty that the store gives
`slot`, see [`get_ac_snapshots_and_dynasty`](#new-get_ac_snapshots_and_dynasty).
The highest dynasty's snapshots also hold the draws of the dynasty before it,
since `AC_SNAPSHOT_CYCLE_LENGTH` is at least two. With the same snapshot
history, adjacent dynasties replace the draws for `HEAD_VOTE_SEATS_PER_DYNASTY`
seat indices. Each seat index is drawn once in expectation in each snapshot. The
highest dynasty's snapshots also hold the draws of the dynasty two before it,
since `AC_SNAPSHOT_CYCLE_LENGTH` is at least three, which `SLOTS_PER_EPOCH`
ensures. Confirmation also counts under a given neighbouring `dynasty`, see
[`get_ac_confirmation_dynasties`](#new-get_ac_confirmation_dynasties).

```python
def count_head_vote_seats(
    store: Store,
    votes: Sequence[ACVote] | set[ACVote],
    slot: Slot,
    dynasty: Dynasty | None = None,
) -> Uint64:
    snapshots, slot_dynasty = get_ac_snapshots_and_dynasty(store, slot)
    if dynasty is None:
        dynasty = slot_dynasty
    # A validator's votes in one slot share its index and secret, so any one
    # of them gives its seat count.
    vote_by_pubkey = {vote.pubkey: vote for vote in votes if vote.slot == slot}
    seat_count = 0
    for vote in vote_by_pubkey.values():
        seat_count += compute_ac_seat_count(
            snapshots, dynasty, vote.slot, vote.validator_index, vote.secret
        )
    return Uint64(seat_count)
```

### New `count_ptc_seats`

Count a PTC member's seats once per slot, even if it voted twice. The votes are
for `slot`. Like [`count_head_vote_seats`](#new-count_head_vote_seats), use the
dynasty that the store gives `slot`.

```python
def count_ptc_seats(store: Store, votes: Sequence[PTCVote], slot: Slot) -> Uint64:
    snapshots, dynasty = get_ac_snapshots_and_dynasty(store, slot)
    # A validator's votes in one slot share its secret, so any one of them
    # gives its seat count.
    vote_by_validator = {vote.validator_index: vote for vote in votes}
    seat_count = 0
    for vote in vote_by_validator.values():
        seat_count += compute_ptc_seat_count(
            snapshots, dynasty, vote.slot, vote.validator_index, vote.secret
        )
    return Uint64(seat_count)
```

### New `get_equivocating_pubkeys`

```python
def get_equivocating_pubkeys(votes: set[ACVote]) -> set[XMSSPubkey]:
    """
    Return public keys of validators with multiple distinct votes.
    """
    seen: set[XMSSPubkey] = set()
    equivocating: set[XMSSPubkey] = set()
    for vote in votes:
        if vote.pubkey in seen:
            equivocating.add(vote.pubkey)
        seen.add(vote.pubkey)
    return equivocating
```

### New `count_non_equivocating_support_seats`

*Note*: Counts the seats of non-equivocating validators whose support votes name
the node or one of its descendants.

```python
def count_non_equivocating_support_seats(
    store: Store,
    votes: set[ACVote],
    support_votes: set[ACVote],
    slot: Slot,
    node: ForkChoiceNode,
    dynasty: Dynasty | None = None,
) -> Uint64:
    """
    Count non-equivocating seats supporting ``node``, under ``dynasty`` if given.
    """
    equivocating_pubkeys = get_equivocating_pubkeys(votes)
    return count_head_vote_seats(
        store,
        [
            vote
            for vote in support_votes
            if vote.pubkey not in equivocating_pubkeys
            and is_ancestor(store, vote.supported_node, node)
        ],
        slot,
        dynasty,
    )
```

### New `compute_head_walk_score`

*Note*: Equivocating validators contribute their support to every node. The
node’s supporting score counts the committee seats of non-equivocating
validators whose support vote is for the node or one of its descendants.

```python
def compute_head_walk_score(
    store: Store,
    votes: set[ACVote],
    support_votes: set[ACVote],
    slot: Slot,
    node: ForkChoiceNode,
) -> Uint64:
    """
    Count equivocating seats and non-equivocating seats supporting the node.
    """
    equivocating_pubkeys = get_equivocating_pubkeys(votes)
    equivocating_votes = {vote for vote in votes if vote.pubkey in equivocating_pubkeys}
    equivocating_seats = count_head_vote_seats(store, equivocating_votes, slot)
    support_seats = count_non_equivocating_support_seats(store, votes, support_votes, slot, node)
    return equivocating_seats + support_seats
```

### New `count_opposing_seats`

*Note*: Equivocators count as opposition to every node. Other validators count
when their resolved vote supports a conflicting node. Count each validator's
seats once.

```python
def count_opposing_seats(
    store: Store,
    tree: Sequence[ForkChoiceNode],
    slot: Slot,
    node: ForkChoiceNode,
    equivocating_votes: set[ACVote],
    support_votes: set[ACVote],
) -> Uint64:
    conflicting_votes = {
        vote
        for vote in support_votes
        if vote.slot == slot
        and vote.supported_node in tree
        and not is_compatible(store, vote.supported_node, node)
    }
    return count_head_vote_seats(store, equivocating_votes | conflicting_votes, slot)
```

## Lock state

### New `ACLock`

*Note*: A lock records its node, vote slot, whether it is fast, and its last
live slot. It expires at the start of `expiry_slot + 1`. Moving the lock to an
ancestor preserves its other fields. Fast and slow locks remain separate, even
when they lock the same node or have the same expiry.

```python
@dataclass(eq=True, frozen=True)
class ACLock:
    node: ForkChoiceNode
    vote_slot: Slot
    fast: bool
    expiry_slot: Slot
```

### New `get_live_locks`

*Note*: Every lock read uses its viable ancestor. Lock updates store this
ancestor so that a later change to the FG frame cannot restore the old node. A
live lock's node is in the finalized node's subtree, the store always holds a
viable head there, and `get_viable_subtree` keeps every ancestor of a viable
head, so the finalized node is always among `viable_ancestors`.

```python
def get_live_locks(store: Store, fg_frame: FGFrame) -> set[ACLock]:
    """
    Return unexpired locks in the frame, each moved to its viable ancestor.
    """
    viable_tree = get_viable_subtree(store, fg_frame, fg_frame.tree)
    live_locks: set[ACLock] = set()
    for lock in store.locks:
        expiry_ms = compute_time_at_slot_ms(store.genesis_time_ms, lock.expiry_slot + 1)
        if lock.node not in fg_frame.tree or store.time_ms >= expiry_ms:
            continue
        viable_ancestors = {
            ancestor for ancestor in viable_tree if is_ancestor(store, lock.node, ancestor)
        }
        live_locks.add(
            ACLock(
                node=get_highest_node(store, viable_ancestors),
                vote_slot=lock.vote_slot,
                fast=lock.fast,
                expiry_slot=lock.expiry_slot,
            )
        )
    return live_locks
```

### New `get_highest_live_lock_node`

*Note*: Live lock nodes form a chain. Compatibility with the highest node
therefore implies compatibility with every live lock. Without a live lock, the
finalized node stands in: every node in the FG frame descends from it, so it
conflicts with none.

```python
def get_highest_live_lock_node(store: Store, fg_frame: FGFrame) -> ForkChoiceNode:
    """
    Return the highest live lock node, or the finalized node if there is no live lock.
    """
    live_locks = get_live_locks(store, fg_frame)
    if len(live_locks) == 0:
        return fg_frame.finalized_node
    return get_highest_node(store, {lock.node for lock in live_locks})
```

### New `add_locks`

```python
def add_locks(store: Store, fg_frame: FGFrame, locks: set[ACLock]) -> None:
    """
    Add locks, remove expired or out-of-frame locks, and store their viable ancestors.
    """
    store.locks |= locks
    store.locks = get_live_locks(store, fg_frame)
```

### New `unlock`

*Note*: Only locks from before the vote slot can move. After the support cutoff,
the election in [`get_head`](../fork-choice.md#modified-get_head) unlocks with
the votes of the slot that confirmation has just written a lock from; that lock
stays, as in the walk of `get_head`, which starts from live locks.

```python
def unlock(
    store: Store,
    fg_frame: FGFrame,
    slot: Slot,
    votes: set[ACVote],
    support_votes: set[ACVote],
) -> None:
    """
    Move live locks from before ``slot`` using the supplied vote and support view.
    """
    equivocating_pubkeys = get_equivocating_pubkeys(votes)
    equivocating_votes = {vote for vote in votes if vote.pubkey in equivocating_pubkeys}

    locks = set()
    for lock in get_live_locks(store, fg_frame):
        # [Modified in EIP8453]
        # A lock written from the votes of ``slot`` or later stays
        if lock.vote_slot >= slot:
            locks.add(lock)
            continue
        fallback_path = {
            ancestor
            for ancestor in fg_frame.tree
            if is_ancestor(store, lock.node, ancestor)
            and count_opposing_seats(
                store, fg_frame.tree, slot, ancestor, equivocating_votes, support_votes
            )
            < HEAD_VOTE_UNLOCK_THRESHOLD
        }
        node = (
            get_highest_node(store, fallback_path)
            if len(fallback_path) > 0
            else fg_frame.finalized_node
        )
        locks.add(
            ACLock(
                node=node, vote_slot=lock.vote_slot, fast=lock.fast, expiry_slot=lock.expiry_slot
            )
        )
    store.locks = locks
```

## Head walk

### New `is_payload_ptc_vote`

```python
def is_payload_ptc_vote(vote: PTCVote, root: Root) -> bool:
    """
    Return ``True`` if ``vote`` saw the payload of ``root`` present and its blob
    data available.
    """
    return vote.beacon_block_root == root and bool(
        vote.payload_present and vote.blob_data_available
    )
```

### Modified `should_extend_payload`

*Note*: Each PTC member's held votes for the slot of `root` give its seats to at
most one side. The bound side is the payload's if a current-slot proposal binds
it, and against the payload otherwise. A member with two votes counts for the
bound side. A single vote counts for its own side, but against the bound side
only if received before `cutoff_ms`, so the voter is not swayed by votes
received after its view froze. The proposer passes no binding and an infinite
cutoff. Extend a verified payload only if its seats strictly outweigh the seats
against it, counted under the dynasty of the slot of `root` as in the head walk.
Ties and empty views choose *empty*. This matches
[the Lean `ptcSeat`](https://github.com/ethlabs-org/verified-consensus/blob/8ab93d3c7d4c492f2cf4c50e00cf6739df2cf1a5/ConsensusLean/Instances/EpbsGoldilocks/Spec/Ballots.lean#L76-L89).

```python
def should_extend_payload(
    store: Store,
    root: Root,
    # [New in EIP8453]
    is_full_bound: bool,
    cutoff_ms: Uint64,
) -> bool:
    assert store.blocks[root].slot + 1 == get_current_slot(store)
    if not is_payload_verified(store, root):
        return False
    # [Modified in EIP8453]
    vote_slot = store.blocks[root].slot
    if vote_slot not in store.ptc_votes:
        return False
    votes_by_validator: dict[ValidatorIndex, list[PTCVote]] = {}
    for vote in store.ptc_votes[vote_slot]:
        if vote.validator_index not in votes_by_validator:
            votes_by_validator[vote.validator_index] = []
        votes_by_validator[vote.validator_index].append(vote)

    payload_votes: list[PTCVote] = []
    other_votes: list[PTCVote] = []
    for validator_votes in votes_by_validator.values():
        vote = validator_votes[0]
        has_two_votes = len(validator_votes) == 2
        # A validator with two votes counts for the bound side, one with a
        # single vote for its own side
        if has_two_votes:
            is_for_payload = is_full_bound
        else:
            is_for_payload = is_payload_ptc_vote(vote, root)
            # A single vote against the bound side counts only if timely
            is_timely = store.ptc_vote_receipt_times[vote] < cutoff_ms
            if is_for_payload != is_full_bound and not is_timely:
                continue
        if is_for_payload:
            payload_votes.append(vote)
        else:
            other_votes.append(vote)
    payload_seats = count_ptc_seats(store, payload_votes, vote_slot)
    return payload_seats > count_ptc_seats(store, other_votes, vote_slot)
```

### Modified `get_payload_status_tiebreaker`

```python
def get_payload_status_tiebreaker(
    store: Store,
    node: ForkChoiceNode,
    # [New in EIP8453]
    full_bound_root: Root | None,
    ptc_cutoff_ms: Uint64,
) -> Uint8:
    if is_previous_slot_payload_decision(store, node):
        # To decide on a payload from the previous slot, choose
        # between FULL and EMPTY based on `should_extend_payload`
        if node.payload_status == PAYLOAD_STATUS_EMPTY:
            return Uint8(1)
        # [Modified in EIP8453]
        is_full_bound = full_bound_root is not None and node.root == full_bound_root
        if should_extend_payload(store, node.root, is_full_bound, ptc_cutoff_ms):
            return Uint8(2)
        return Uint8(0)
    else:
        return node.payload_status
```

### New `is_eligible_for_head_walk`

*Note*: A node is eligible for the head walk if it is a full or empty node from
the previous slot, an empty node, a node whose parent block is not yet a viable
head, a node whose block is from the current slot, or a node whose head-walk
score exceeds half the participating seats. So from two slots after its block
on, a full node with a viable parent block needs that majority, and the walk
otherwise takes the empty node. A proposal built on that empty node can then
receive votes in its own slot. This matches
[the Lean status split](https://github.com/ethlabs-org/verified-consensus/blob/e6338fd9a3071326378b9467932a37579537ceeb/ConsensusLean/Instances/EpbsGoldilocks/Spec/ForkChoice.lean#L49-L61).

```python
def is_eligible_for_head_walk(
    store: Store,
    fg_frame: FGFrame,
    votes: set[ACVote],
    support_votes: set[ACVote],
    slot: Slot,
    node: ForkChoiceNode,
) -> bool:
    """
    Return ``True`` if the head walk may advance into ``node``.
    """
    block = store.blocks[node.root]

    # Full or empty nodes from the previous slot are always eligible
    if is_previous_slot_payload_decision(store, node):
        return True

    # [New in EIP8453]
    # Empty is the fallback when full is not eligible
    if node.payload_status == PAYLOAD_STATUS_EMPTY:
        return True

    parent = ForkChoiceNode(root=block.parent_root, payload_status=PAYLOAD_STATUS_PENDING)
    # [Modified in EIP8453]
    # Any node whose parent block is not yet a viable head is eligible
    if parent not in fg_frame.viable_heads:
        return True

    if block.slot == get_current_slot(store):
        return True

    voting_seat_count = count_head_vote_seats(store, votes, slot)
    score = compute_head_walk_score(store, votes, support_votes, slot, node)

    # Require a strict majority of participating seats
    return 2 * score > voting_seat_count
```

### New `get_head_in_tree`

*Note*: The walk starts at the highest live lock of the full FG frame, even when
it is restricted to a smaller viable subtree.

```python
def get_head_in_tree(
    store: Store,
    fg_frame: FGFrame,
    viable_tree: Sequence[ForkChoiceNode],
    votes: set[ACVote],
    support_votes: set[ACVote],
    slot: Slot,
    full_bound_root: Root | None,
    ptc_cutoff_ms: Uint64,
) -> ForkChoiceNode:
    """
    Return the head reached by a GHOST walk in the supplied viable subtree. The
    previous slot's payload is decided by its PTC votes, given the root whose
    payload a current-slot proposal binds and the cutoff for single votes.
    """
    head = get_highest_live_lock_node(store, fg_frame)
    while True:
        eligible_children = [
            child
            for child in get_node_children(store, head)
            if child in viable_tree
            and is_eligible_for_head_walk(store, fg_frame, votes, support_votes, slot, child)
        ]
        if len(eligible_children) == 0:
            return head
        head = max(
            eligible_children,
            key=lambda child: (
                compute_head_walk_score(store, votes, support_votes, slot, child),
                child.root,
                get_payload_status_tiebreaker(store, child, full_bound_root, ptc_cutoff_ms),
            ),
        )
```

## Voter's merged view

### New `get_proposal_head`

*Note*: The head that a proposer of `slot` builds on. The walk uses the received
and resolved P2P votes of the previous slot and every PTC vote of that slot that
the node holds, with no binding and no cutoff, in a temporary unlocked view. It
leaves out the blocks of `slot` itself, which a proposer of `slot` cannot build
on. As in [`get_elected_frame`](#new-get_elected_frame), a block of `slot` that
is a viable head keeps its branch viable through the node it builds on, so
importing it does not move the election of `slot`. In the slot of the store's
anchor, whose parent the store does not hold, the head is the anchor itself, and
the node does not propose in that slot, see
[`get_ac_proposal`](../fork-choice.md#new-get_ac_proposal).

```python
def get_proposal_head(store: Store, slot: Slot) -> ForkChoiceNode:
    assert slot > GENESIS_SLOT

    fg_frame = get_fg_frame(store)
    earlier_tree = [node for node in fg_frame.tree if store.blocks[node.root].slot < slot]
    # [New in EIP8453]
    # A block of the slot that is a viable head keeps its branch viable. The
    # anchor has no parent in the store, and it roots every walk anyway.
    viable_heads = set()
    for node in fg_frame.viable_heads:
        block = store.blocks[node.root]
        if block.slot < slot:
            viable_heads.add(node)
        elif block.parent_root in store.blocks:
            viable_heads.add(
                ForkChoiceNode(
                    root=block.parent_root, payload_status=get_parent_payload_status(store, block)
                )
            )
    fg_frame = replace(fg_frame, tree=earlier_tree, viable_heads=viable_heads)
    votes, support_votes = get_head_votes_by_cutoff(
        store,
        slot - 1,
        receipt_threshold_ms=INFINITE_TIME_MS,
        resolution_threshold_ms=INFINITE_TIME_MS,
    )
    proposal_store = replace(store)
    unlock(proposal_store, fg_frame, slot - 1, votes, support_votes)
    return get_head_in_tree(
        store=proposal_store,
        fg_frame=fg_frame,
        viable_tree=get_viable_subtree(store, fg_frame, fg_frame.tree),
        votes=votes,
        support_votes=support_votes,
        slot=slot - 1,
        full_bound_root=None,
        ptc_cutoff_ms=INFINITE_TIME_MS,
    )
```

### New `get_elected_proposer_index`

*Note*: The node elects the proposer of `slot` that its own head chain names:
the proposer of `slot` on the block it would itself propose on. A validator that
its own store elects is therefore the valid proposer on the parent that
[`get_ac_proposal`](../fork-choice.md#new-get_ac_proposal) returns from the same
store.

A chain fixes the proposer of a slot when it fills its proposer lookahead, at
the end of the epoch two before the slot's. Nodes whose proposal heads share
that fill elect the same validator. If the chains of the FG frame share the last
block before the upgrade, and none of them has finalized a block past the node's
finalized block, every block in the frame is in the dynasty of that block or the
next one, and the chains of the frame hold the same snapshots for the draws.
Over the frame a slot then has at most two valid proposers, and one in all but
one slot of an epoch. Each further dynasty between two chains moves one more
slot, and a third proposer needs two chains more than `AC_SNAPSHOT_CYCLE_LENGTH`
dynasties apart. The store adopts the newest finalized block it imports unless
validators with a third of the weight have signed slashable attestations, see
[`update_finality`](./finality-gadget.md#new-update_finality).

A slot is disputed for a node when two chains of its frame name different
proposers for it. Honest proposers and voters whose proposal heads name the same
proposer are not affected. If votes that arrive after the proposer's view of the
slot move a voter's proposal head to the other chain, the voter elects the other
proposer and does not vote for the proposal: view merge does not cover a
disputed slot. The next slot that is not disputed has one proposer for all.

The election is a function of the store; fork choice keeps no elected proposer
per slot, and the PTC duty keeps the index it evaluated. A change to the store
moves it only by moving the proposal head to a chain that filled the entry of
`slot` under another dynasty: across a fork older than the proposer lookahead,
or onto a block that enters a dynasty before the fill. The election then follows
the head. It also depends on the held votes and PTC votes of the previous slot,
the blocks, payloads and locks, the time through lock expiry, and
`dynasty_cutoff_ms` for a copy of the store, so a client that caches it must
invalidate the cache on any of these.

```python
def get_elected_proposer_index(store: Store, slot: Slot) -> ValidatorIndex:
    head = get_proposal_head(store, slot)
    return get_proposer_index_at_slot(store.block_states[head.root], slot)
```

### New `get_elected_tree`

*Note*: Only blocks of the elected proposer count as proposals of `slot`. A
block of `slot` signed by the proposer of another chain of the frame is left out
of the walk, the merged views and the voter subtree. It is imported and
forwarded like any other valid block, and is an ordinary block from the next
slot on.

```python
def get_elected_tree(
    store: Store, tree: Sequence[ForkChoiceNode], slot: Slot
) -> Sequence[ForkChoiceNode]:
    """
    Return ``tree`` without the blocks of ``slot`` that the elected proposer did
    not sign.
    """
    elected_proposer_index = get_elected_proposer_index(store, slot)
    return [
        node
        for node in tree
        if store.blocks[node.root].slot != slot
        or store.blocks[node.root].proposer_index == elected_proposer_index
    ]
```

### New `get_elected_frame`

*Note*: The FG frame with the tree of
[`get_elected_tree`](#new-get_elected_tree). A dropped block is not a proposal,
but if it is a viable head it still keeps its branch viable: the node it builds
on counts as a viable head in its place. Otherwise a branch whose only viable
head is a dropped block would leave the viable tree for one slot, and a node
with a lock on that branch would move the lock and vote for another branch.

```python
def get_elected_frame(store: Store, fg_frame: FGFrame, slot: Slot) -> FGFrame:
    tree = get_elected_tree(store, fg_frame.tree, slot)
    viable_heads = set()
    for node in fg_frame.viable_heads:
        if node in tree:
            viable_heads.add(node)
        else:
            block = store.blocks[node.root]
            parent = ForkChoiceNode(
                root=block.parent_root,
                payload_status=get_parent_payload_status(store, block),
            )
            viable_heads.add(parent)
    return replace(fg_frame, tree=tree, viable_heads=viable_heads)
```

### New `get_slot_proposals`

```python
def get_slot_proposals(
    store: Store, tree: Sequence[ForkChoiceNode], slot: Slot
) -> Sequence[BeaconBlock]:
    """
    Return the blocks of ``slot`` in ``tree``.
    """
    roots = {node.root for node in tree if store.blocks[node.root].slot == slot}
    return [store.blocks[root] for root in roots]
```

### New `get_vote_for_declaration`

*Note*: A declaration is not evidence that the validator signed the vote it
names. The voter takes the vote only if it holds that vote, or holds two votes
by the validator, which prove it equivocated.

```python
def get_vote_for_declaration(
    store: Store, vote_slot: Slot, declaration: HeadVoteDeclaration
) -> ACVote | None:
    """
    Return the vote that ``declaration`` names if this node holds it. If the
    validator equivocated, return its vote for the declared head instead.
    Otherwise return ``None``.
    """
    if vote_slot not in store.head_votes:
        return None
    declared_head = ForkChoiceNode(
        root=declaration.beacon_block_root, payload_status=declaration.payload_status
    )
    validator_votes = [
        vote
        for vote in store.head_votes[vote_slot]
        if vote.validator_index == declaration.validator_index
    ]
    for vote in validator_votes:
        if vote.supported_node == declared_head:
            return vote
    # The pool keeps at most two votes per validator and slot
    if len(validator_votes) < 2:
        return None
    # An equivocator's votes share the slot, signing key, index and secret
    held_vote = validator_votes[0]
    return ACVote(
        slot=held_vote.slot,
        pubkey=held_vote.pubkey,
        supported_node=declared_head,
        validator_index=held_vote.validator_index,
        secret=held_vote.secret,
    )
```

### New `can_support_declared_head`

```python
def can_support_declared_head(store: Store, tree: Sequence[ForkChoiceNode], vote: ACVote) -> bool:
    """
    Return ``True`` if ``tree`` holds the head of ``vote`` and the head's slot and
    payload status are valid for the vote, as admission checks for a signed vote.
    """
    head = vote.supported_node
    if head not in tree:
        return False
    head_slot = store.blocks[head.root].slot
    if head_slot == vote.slot:
        return head.payload_status == PAYLOAD_STATUS_PENDING
    return head_slot < vote.slot and head.payload_status != PAYLOAD_STATUS_PENDING
```

### New `get_merged_head_votes`

*Note*: Merges the voter's frozen local view with the votes declared by the
current-slot proposal. A held vote is the same element in both views. Two or
more proposals in `tree` are an equivocation by the proposer, and the voter
merges none of their declarations.

```python
def get_merged_head_votes(
    store: Store, tree: Sequence[ForkChoiceNode], slot: Slot
) -> tuple[set[ACVote], set[ACVote]]:
    """
    Return the votes of the slot before ``slot`` received before its view
    freeze, plus the votes declared by the only proposal of ``slot`` in
    ``tree``. The second set holds the support: local votes resolved before the
    freeze, and declared votes whose support bit is set and whose head ``tree``
    can support.
    """
    vote_slot = Slot(slot - 1)
    view_freeze_ms = (
        compute_time_at_slot_ms(store.genesis_time_ms, vote_slot) + get_view_freeze_ms()
    )
    votes, support_votes = get_head_votes_by_cutoff(
        store, vote_slot, view_freeze_ms, view_freeze_ms
    )
    proposals = get_slot_proposals(store, tree, slot)
    if len(proposals) != 1:
        return votes, support_votes
    for proposal in proposals:
        for declaration, support_requested in zip(
            proposal.body.head_vote_declarations, proposal.body.head_vote_support_bits, strict=True
        ):
            vote = get_vote_for_declaration(store, vote_slot, declaration)
            if vote is None:
                continue
            votes.add(vote)
            if support_requested and can_support_declared_head(store, tree, vote):
                support_votes.add(vote)
    return votes, support_votes
```

### New `get_full_bound_root`

*Note*: A current-slot proposal binds its parent's payload when the proposer
built only that one block. The anchor of the store, which can be a block of the
current slot, binds nothing, since its parent is not in the store. Two or more
proposals in `tree` are an equivocation and bind nothing. Only imported blocks
count: an equivocating block the node has received but not imported does not
cancel the binding, by design, unlike the linked Lean `uniqueProposal`, which
also counts received proposals. See
[the Lean `fullBound`](https://github.com/ethlabs-org/verified-consensus/blob/8ab93d3c7d4c492f2cf4c50e00cf6739df2cf1a5/ConsensusLean/Instances/EpbsGoldilocks/Spec/AC.lean#L154-L159).

```python
def get_full_bound_root(store: Store, tree: Sequence[ForkChoiceNode], slot: Slot) -> Root | None:
    """
    Return the parent root whose payload the only proposal of ``slot`` in
    ``tree`` builds on, or ``None``.
    """
    proposals = get_slot_proposals(store, tree, slot)
    if len(proposals) != 1:
        return None
    (proposal,) = proposals
    # [New in EIP8453]
    # The anchor's parent is not in the store, so it binds no payload
    if proposal.parent_root not in store.blocks:
        return None
    if get_parent_payload_status(store, proposal) != PAYLOAD_STATUS_FULL:
        return None
    return proposal.parent_root
```

### New `is_fresh_full_ready`

*Note*: The voter in `slot` walks into the previous slot's *full* node only if
the proposal binds that payload, or if it received the block and verified the
payload, including its data availability, before the view freeze. A payload's
receipt time is recorded only after its data availability check. This holds even
when the voter falls back to the full FG tree. See
[the Lean `freshFullReady`](https://github.com/ethlabs-org/verified-consensus/blob/8ab93d3c7d4c492f2cf4c50e00cf6739df2cf1a5/ConsensusLean/Instances/EpbsGoldilocks/Spec/AC.lean#L183-L193).

```python
def is_fresh_full_ready(
    store: Store, node: ForkChoiceNode, slot: Slot, full_bound_root: Root | None
) -> bool:
    if node.payload_status != PAYLOAD_STATUS_FULL:
        return True
    if store.blocks[node.root].slot + 1 != slot:
        return True
    if full_bound_root is not None and node.root == full_bound_root:
        return True
    view_freeze_ms = compute_time_at_slot_ms(store.genesis_time_ms, slot - 1) + get_view_freeze_ms()
    return get_node_receipt_time(store, node) < view_freeze_ms
```

### New `get_voter_subtree`

*Note*: Return a subtree of nodes received before the previous slot's
view-freeze deadline, together with ancestors of proposals from the voting slot,
including the proposals themselves.

```python
def get_voter_subtree(
    store: Store, tree: Sequence[ForkChoiceNode], slot: Slot
) -> Sequence[ForkChoiceNode]:
    """
    Return the subtree available to the voter in ``slot``.
    """
    view_freeze_ms = compute_time_at_slot_ms(store.genesis_time_ms, slot - 1) + get_view_freeze_ms()
    slot_proposals = {node for node in tree if store.blocks[node.root].slot == slot}
    return [
        node
        for node in tree
        if get_node_receipt_time(store, node) < view_freeze_ms
        or any(is_ancestor(store, proposal, node) for proposal in slot_proposals)
    ]
```

## Confirmation and new locks

### New `get_ac_confirmation_dynasties`

*Note*: The dynasties under which another honest node may count the votes of
`slot`: the one the store gives `slot` and its two neighbours. Confirming only
with a majority under each of these dynasties makes the confirmed votes a
majority for every honest next voter, under the assumption that two honest nodes
count a slot at most one dynasty apart. The reading that matters is the
confirming node's at its confirmation against each voter's when it votes in the
next slot. The highest dynasty's snapshots hold the draws of all of them.

*Note*: The assumption rests on the skip rule and message delivery. A node
counts a slot under the highest dynasty among the blocks it holds, or the one
before it until that dynasty starts. A node that confirms `slot` held, at the
start of `slot` or as its finalized block, a block of the dynasty it counts
`slot` under or of a later one, or
[`has_stable_dynasty`](#new-has_stable_dynasty) skips the slot. If the block
that enters a dynasty reaches every awake honest node within a quarter of a slot
less `MAXIMUM_GOSSIP_CLOCK_DISPARITY`, every honest voter of the next slot holds
such a block by the view freeze of `slot`, the earliest view that
[`get_ac_vote_head`](../fork-choice.md#new-get_ac_vote_head) counts `slot` by,
and counts `slot` at most one dynasty lower, unless the node's finalized block
arrived after the start of `slot`. If the blocks a voter holds when it votes
also reach the confirming node by its confirmation, the voter counts `slot` at
most one dynasty higher. Gossip forwards only the first block of a slot and
proposer, so a proposer that signs two blocks can keep a block from some honest
nodes unless they request it as the parent of a later block and the request
completes within that time. A node also refuses a block that does not descend
from its finalized block, which matters only if two conflicting blocks are
finalized.

```python
def get_ac_confirmation_dynasties(store: Store, slot: Slot) -> Sequence[Dynasty]:
    _, dynasty = get_ac_snapshots_and_dynasty(store, slot)
    return [Dynasty(d) for d in range(max(int(dynasty) - 1, 0), int(dynasty) + 2)]
```

### New `has_stable_dynasty`

*Note*: Votes are admitted under the dynasties from two below to one above the
node's highest dynasty when they arrive, see [`has_ac_seat`](#new-has_ac_seat).
Confirmation counts `slot` under up to one above the dynasty that the store
gives it. If that is more than one above the highest dynasty the node held when
votes of `slot` could first arrive, a vote seated only under it was not
admitted, so the node does not confirm `slot`. This happens only when the block
that enters a dynasty reaches the node after the dynasty has started. A block
that arrives on time raises the highest dynasty before its start, and the
dynasty that the store gives the slot stays the one before.

```python
def has_stable_dynasty(store: Store, slot: Slot) -> bool:
    slot_start_ms = compute_time_at_slot_ms(store.genesis_time_ms, slot)
    earlier_store = replace(
        store, dynasty_cutoff_ms=saturating_sub(slot_start_ms, MAXIMUM_GOSSIP_CLOCK_DISPARITY)
    )
    highest_confirmation_dynasty = max(get_ac_confirmation_dynasties(store, slot))
    return highest_confirmation_dynasty <= get_ac_dynasty_state(earlier_store).dynasty + 1
```

### New `get_confirmed_head`

*Note*: Nodes with a strict majority of participating seats form a single chain:
non-equivocating support cannot extend two conflicting nodes. The majority must
hold under each of
[`get_ac_confirmation_dynasties`](#new-get_ac_confirmation_dynasties).

```python
def get_confirmed_head(
    store: Store,
    tree: Sequence[ForkChoiceNode],
    votes: set[ACVote],
    support_votes: set[ACVote],
    slot: Slot,
) -> ForkChoiceNode | None:
    """
    Return the highest node with a strict majority of participating seats,
    or ``None`` if no node has sufficient support.
    """
    # [Modified in EIP8453]
    # A majority under every dynasty another honest node may use for the slot
    dynasties = get_ac_confirmation_dynasties(store, slot)
    voting_seat_counts = {
        dynasty: count_head_vote_seats(store, votes, slot, dynasty) for dynasty in dynasties
    }
    candidates = {
        node
        for node in tree
        if all(
            2
            * count_non_equivocating_support_seats(store, votes, support_votes, slot, node, dynasty)
            > voting_seat_counts[dynasty]
            for dynasty in dynasties
        )
    }
    return get_highest_node(store, candidates) if candidates else None
```

### New `get_lock_path_candidates`

*Note*: Returns the nodes on the path to `confirmed` within the FG frame,
excluding genesis and nodes that conflict with the highest live lock. A lock is
the highest candidate that passes its own test.

```python
def get_lock_path_candidates(
    store: Store,
    tree: Sequence[ForkChoiceNode],
    highest_lock_node: ForkChoiceNode,
    confirmed: ForkChoiceNode,
) -> set[ForkChoiceNode]:
    """
    Return the path nodes that a lock may be on.
    """
    return {
        node
        for node in tree
        if is_ancestor(store, confirmed, node)
        and store.blocks[node.root].slot > GENESIS_SLOT
        and is_compatible(store, highest_lock_node, node)
    }
```

### New `compute_fast_lock`

*Note*: Selects non-genesis nodes on the path to `confirmed` within the FG frame
whose confirmation support reaches the fast-lock seat threshold under each of
[`get_ac_confirmation_dynasties`](#new-get_ac_confirmation_dynasties), so that
the threshold holds under whichever of them an unlocking node uses. The highest
selected node is the fast lock.

```python
def compute_fast_lock(
    store: Store,
    tree: Sequence[ForkChoiceNode],
    highest_lock_node: ForkChoiceNode,
    votes: set[ACVote],
    support_votes: set[ACVote],
    slot: Slot,
    confirmed: ForkChoiceNode,
) -> ForkChoiceNode | None:
    """
    Return the fast lock, or ``None``.
    """
    path = {
        node
        for node in get_lock_path_candidates(store, tree, highest_lock_node, confirmed)
        # [Modified in EIP8453]
        if all(
            count_non_equivocating_support_seats(store, votes, support_votes, slot, node, dynasty)
            >= HEAD_VOTE_FAST_LOCK_THRESHOLD
            for dynasty in get_ac_confirmation_dynasties(store, slot)
        )
    }
    return get_highest_node(store, path) if len(path) > 0 else None
```

### New `compute_slow_lock`

*Note*: The slow lock requires:

- Saved confirmations in the FG frame for each of the previous
  `SLOW_LOCK_WINDOW - 1` slots.
- A non-genesis node in the FG frame that is an ancestor of or equal to both the
  current candidate and every saved confirmation in that window.

The highest such node is the slow lock.

```python
def compute_slow_lock(
    store: Store,
    tree: Sequence[ForkChoiceNode],
    highest_lock_node: ForkChoiceNode,
    slot: Slot,
    confirmed: ForkChoiceNode,
) -> ForkChoiceNode | None:
    """
    Return the slow lock, or ``None`` if the window or common ancestor is missing.
    """
    if slot + 1 < SLOW_LOCK_WINDOW:
        return None

    previous_slots = [Slot(j) for j in range(slot + 1 - SLOW_LOCK_WINDOW, slot)]
    if not all(
        previous_slot in store.saved_confirmations
        and store.saved_confirmations[previous_slot] in tree
        for previous_slot in previous_slots
    ):
        return None

    path = {
        node
        for node in get_lock_path_candidates(store, tree, highest_lock_node, confirmed)
        if all(
            is_ancestor(store, store.saved_confirmations[previous_slot], node)
            for previous_slot in previous_slots
        )
    }
    return get_highest_node(store, path) if len(path) > 0 else None
```

### New `compute_fast_lock_expiry`

*Note*: A new fast lock expires `FAST_LOCK_EXTENSION` slots after the latest
expiry of the live fast locks, or after `slot` when there is none, and at most
`SLOW_LOCK_WINDOW` slots after `slot`. A lock moved to the finalized node still
contributes. At the update for vote slot `slot`, the store clock is in
`slot + 1`, so each live lock expires in `slot + 1` or later.

```python
def compute_fast_lock_expiry(live_locks: set[ACLock], slot: Slot) -> Slot:
    expiries = {lock.expiry_slot for lock in live_locks if lock.fast}
    extension_start = max(expiries) if len(expiries) > 0 else slot
    return min(slot + SLOW_LOCK_WINDOW, extension_start + FAST_LOCK_EXTENSION)
```

### New `update_locks_and_confirmation`

```python
def update_locks_and_confirmation(
    store: Store,
    slot: Slot,
    fg_frame: FGFrame,
    live_locks: set[ACLock],
    highest_lock_node: ForkChoiceNode,
    confirmed: ForkChoiceNode,
    fast_lock: ForkChoiceNode | None,
    slow_lock: ForkChoiceNode | None,
) -> None:
    """
    Record the candidate and separate fast and slow locks, even when confirmation is vetoed.
    """
    store.saved_confirmations[slot] = confirmed
    vetoed = not is_compatible(store, highest_lock_node, confirmed)

    locks = set()
    if fast_lock is not None:
        locks.add(
            ACLock(
                node=fast_lock,
                vote_slot=slot,
                fast=True,
                expiry_slot=compute_fast_lock_expiry(live_locks, slot),
            )
        )
    if slow_lock is not None:
        locks.add(
            ACLock(node=slow_lock, vote_slot=slot, fast=False, expiry_slot=slot + SLOW_LOCK_WINDOW)
        )

    # A veto stops the confirmation record, not locks on compatible ancestors.
    if not vetoed and not (
        store.latest_confirmed in fg_frame.tree
        and is_ancestor(store, store.latest_confirmed, confirmed)
    ):
        store.latest_confirmed = confirmed

    # Store viable ancestors even when neither test creates a new lock.
    add_locks(store, fg_frame, locks)
```

### New `update_confirmation`

*Notes*: This function:

- Computes and records a confirmation candidate using all locally known votes
  for the slot and support resolved before the cutoff.
- Updates the confirmed head only when the highest live lock does not veto the
  candidate.
- Adds separate fast and slow locks on qualifying ancestors not vetoed by the
  highest live lock, even when the candidate itself is vetoed.

```python
def update_confirmation(store: Store, slot: Slot) -> None:
    fg_frame = get_fg_frame(store)
    support_cutoff_ms = (
        compute_time_at_slot_ms(store.genesis_time_ms, slot) + get_support_cutoff_ms()
    )
    votes, support_votes = get_head_votes_by_cutoff(
        store, slot, INFINITE_TIME_MS, support_cutoff_ms
    )
    confirmed = get_confirmed_head(store, fg_frame.tree, votes, support_votes, slot)

    # Return if there is no confirmation
    # [Modified in EIP8453]
    if confirmed is None or not has_stable_dynasty(store, slot):
        store.saved_confirmations.pop(slot, None)
        return

    live_locks = get_live_locks(store, fg_frame)
    highest_lock_node = get_highest_live_lock_node(store, fg_frame)
    fast_lock = compute_fast_lock(
        store=store,
        tree=fg_frame.tree,
        highest_lock_node=highest_lock_node,
        votes=votes,
        support_votes=support_votes,
        slot=slot,
        confirmed=confirmed,
    )
    slow_lock = compute_slow_lock(store, fg_frame.tree, highest_lock_node, slot, confirmed)

    # Write updates to store
    update_locks_and_confirmation(
        store,
        slot,
        fg_frame,
        live_locks,
        highest_lock_node,
        confirmed,
        fast_lock,
        slow_lock,
    )
```
