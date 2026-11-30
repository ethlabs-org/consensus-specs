# EIP8453 -- Available Chain

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Constants](#constants)
  - [Time](#time)
- [Configs](#configs)
  - [Misc](#misc)
- [Helpers](#helpers)
  - [New `ACLock`](#new-aclock)
  - [New `get_head_vote_due_ms`](#new-get_head_vote_due_ms)
  - [New `get_support_cutoff_ms`](#new-get_support_cutoff_ms)
  - [New `get_view_freeze_ms`](#new-get_view_freeze_ms)
  - [Head votes and locks](#head-votes-and-locks)
    - [New `ACVote`](#new-acvote)
    - [New `get_ac_vote_from_message`](#new-get_ac_vote_from_message)
    - [New `get_ac_committees_state`](#new-get_ac_committees_state)
    - [New `compute_ac_vote_seat_count`](#new-compute_ac_vote_seat_count)
    - [New `has_ac_admission_seat`](#new-has_ac_admission_seat)
    - [New `count_head_vote_seats`](#new-count_head_vote_seats)
    - [New `get_block_and_payload_receipt_time`](#new-get_block_and_payload_receipt_time)
    - [New `get_vote_resolution_time`](#new-get_vote_resolution_time)
    - [New `get_head_vote_messages_by_cutoff`](#new-get_head_vote_messages_by_cutoff)
    - [New `index_local_head_votes`](#new-index_local_head_votes)
    - [New `get_vote_for_declaration`](#new-get_vote_for_declaration)
    - [New `can_support_declared_head`](#new-can_support_declared_head)
    - [New `get_proposal_votes_for_head_choice`](#new-get_proposal_votes_for_head_choice)
    - [New `compute_merged_view`](#new-compute_merged_view)
    - [New `get_ptc_ballots_by_cutoff`](#new-get_ptc_ballots_by_cutoff)
    - [New `get_proposal_ptc_ballots_for_payload_choice`](#new-get_proposal_ptc_ballots_for_payload_choice)
    - [New `get_head_votes_by_cutoff`](#new-get_head_votes_by_cutoff)
    - [New `get_equivocating_pubkeys`](#new-get_equivocating_pubkeys)
    - [New `get_viable_ancestor`](#new-get_viable_ancestor)
    - [New `get_live_locks`](#new-get_live_locks)
    - [New `get_highest_live_lock_node`](#new-get_highest_live_lock_node)
    - [New `conflicts_with_lock`](#new-conflicts_with_lock)
    - [New `compute_fast_lock_expiry`](#new-compute_fast_lock_expiry)
    - [Modified `should_extend_payload`](#modified-should_extend_payload)
    - [Modified `get_payload_status_tiebreaker`](#modified-get_payload_status_tiebreaker)
    - [New `compute_ghost_head`](#new-compute_ghost_head)
    - [New `compute_head_walk_score`](#new-compute_head_walk_score)
    - [New `is_eligible_for_head_walk`](#new-is_eligible_for_head_walk)
    - [New `get_head_walk_anchor`](#new-get_head_walk_anchor)
    - [New `get_head_in_tree`](#new-get_head_in_tree)
    - [New `get_voter_subtree`](#new-get_voter_subtree)
    - [New `count_non_equivocating_support_seats`](#new-count_non_equivocating_support_seats)
    - [New `get_confirmed_head`](#new-get_confirmed_head)
    - [New `compute_confirmed_lock`](#new-compute_confirmed_lock)
    - [New `compute_fast_lock`](#new-compute_fast_lock)
    - [New `compute_slow_lock`](#new-compute_slow_lock)
  - [Store mutators](#store-mutators)
    - [New `add_locks`](#new-add_locks)
    - [New `update_locks_and_confirmation`](#new-update_locks_and_confirmation)
    - [New `record_head_vote_message`](#new-record_head_vote_message)
  - [`on_tick` helpers](#on_tick-helpers)
    - [New `update_confirmation`](#new-update_confirmation)
    - [New `count_opposing_seats`](#new-count_opposing_seats)
    - [New `unlock`](#new-unlock)
  - [`on_head_vote_message` helpers](#on_head_vote_message-helpers)
    - [New `is_valid_head_vote_opening`](#new-is_valid_head_vote_opening)
    - [New `is_valid_head_vote_signature`](#new-is_valid_head_vote_signature)

<!-- mdformat-toc end -->

## Introduction

The available chain uses the shared
[fork-choice store](./local-store.md#modified-store) and the
[FG frame](./finality-gadget.md#new-get_fg_frame). Its live locks anchor the
[FG source](../fork-choice.md#new-get_ac_frame).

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

Both `SLOW_LOCK_WINDOW` and `FAST_LOCK_EXTENSION` must be at least two.

## Helpers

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

### New `get_head_vote_due_ms`

```python
def get_head_vote_due_ms() -> Uint64:
    return get_slot_component_duration_ms(HEAD_VOTE_DUE_BPS)
```

### New `get_support_cutoff_ms`

```python
def get_support_cutoff_ms() -> Uint64:
    return get_slot_component_duration_ms(SUPPORT_CUTOFF_BPS)
```

### New `get_view_freeze_ms`

```python
def get_view_freeze_ms() -> Uint64:
    return get_slot_component_duration_ms(VIEW_FREEZE_BPS)
```

### Head votes and locks

#### New `ACVote`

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

#### New `get_ac_vote_from_message`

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

#### New `get_ac_committees_state`

The dynasty and snapshots determine AC seats for the vote's validator index.

Use the accepted EIP8453 post-state with the highest dynasty, breaking ties by
block root. This high-water mark includes accepted blocks that later fail the FG
height filter; the filter still controls which heads receive support. Before the
first EIP8453 block, use the upgraded finalized state for dynasty zero. The
state is not pinned to a slot. Importing a block can change the next tally,
without revisiting locks or votes already prepared at their scheduled times.

```python
def get_ac_committees_state(store: Store) -> BeaconState:
    ac_committees_root = store.ac_committees_root
    if ac_committees_root is None:
        return get_block_state(store, store.finalized_checkpoint.root)
    return get_block_state(store, ac_committees_root)
```

#### New `compute_ac_vote_seat_count`

The tally uses its current dynasty, even for a vote from the preceding slot.
With the same snapshot history, adjacent dynasties replace the draws for
`HEAD_VOTE_SEATS_PER_DYNASTY` seat indices. Each seat index is drawn once in
expectation in each snapshot.

```python
def compute_ac_vote_seat_count(state: BeaconState, vote: ACVote) -> Uint64:
    return count_ac_seats(state, state.dynasty, vote.slot, vote.validator_index, vote.secret)
```

#### New `has_ac_admission_seat`

Check the local AC committees state's current and previous lotteries for a vote
from a signed message, which has one opening. A previous-only winner can
propagate without contributing to a current tally.

```python
def has_ac_admission_seat(state: BeaconState, vote: ACVote) -> bool:
    return count_ac_seats(
        state, state.dynasty, vote.slot, vote.validator_index, vote.secret
    ) > 0 or (
        state.dynasty > 0
        and count_ac_seats(state, state.dynasty - 1, vote.slot, vote.validator_index, vote.secret)
        > 0
    )
```

#### New `count_head_vote_seats`

Each vote names one head. Count a validator's seats once per slot, even if it
voted for multiple heads.

```python
def count_head_vote_seats(
    store: Store, votes: Sequence[ACVote] | set[ACVote], slot: Slot
) -> Uint64:
    state = get_ac_committees_state(store)
    # A validator's votes in one slot share its index and secret, so any one
    # of them gives its seat count.
    vote_by_pubkey = {vote.pubkey: vote for vote in votes if vote.slot == slot}
    return Uint64(sum(compute_ac_vote_seat_count(state, vote) for vote in vote_by_pubkey.values()))
```

#### New `get_block_and_payload_receipt_time`

*Note*: An *empty* or *pending* node uses the beacon block’s receipt time. A
*full* node uses the later of the beacon block and payload receipt times.

```python
def get_block_and_payload_receipt_time(store: Store, node: ForkChoiceNode) -> Uint64:
    """
    Return ``node`` receipt time.
    """
    if node.payload_status == PAYLOAD_STATUS_FULL:
        return max(store.block_receipt_times[node.root], store.payload_receipt_times[node.root])
    else:
        return store.block_receipt_times[node.root]
```

#### New `get_vote_resolution_time`

*Note*: For unresolved votes `INFINITE_TIME_MS` is returned.

```python
def get_vote_resolution_time(
    store: Store, supported_node: ForkChoiceNode, vote_receipt_time: Uint64
) -> Uint64:
    """
    Return the resolution time of the vote.
    """
    block_root = supported_node.root
    payload_status = supported_node.payload_status

    # Votes must be for a known block
    if block_root not in store.blocks:
        return INFINITE_TIME_MS

    # on_head_vote_message admits only heads at or before the vote slot, with
    # PENDING exactly for the vote's own-slot block.

    # Full votes require a verified payload
    if payload_status == PAYLOAD_STATUS_FULL and not is_payload_verified(store, block_root):
        return INFINITE_TIME_MS

    # Votes must support blocks belonging to the FG frame
    if not is_ancestor_root(store, supported_node.root, store.finalized_checkpoint.root):
        return INFINITE_TIME_MS

    return max(vote_receipt_time, get_block_and_payload_receipt_time(store, supported_node))
```

#### New `get_head_vote_messages_by_cutoff`

*Note*: Builds an AC view from P2P messages using locally observed receipt and
resolution times.

```python
def get_head_vote_messages_by_cutoff(
    store: Store, vote_slot: Slot, receipt_threshold_ms: Uint64, resolution_threshold_ms: Uint64
) -> tuple[list[HeadVoteMessage], list[int]]:
    """
    Return messages for ``vote_slot`` received before ``receipt_threshold_ms``,
    and indices of those votes that are resolved before ``resolution_threshold_ms``.
    """
    vote_messages: list[HeadVoteMessage] = []
    support_indices: list[int] = []

    for message in store.head_vote_messages.get(vote_slot, []):
        data = message.data
        message_root = hash_tree_root(message)
        message_receipt_ms = store.head_vote_message_receipt_times[message_root]
        # Include messages received before the receipt threshold
        if message_receipt_ms < receipt_threshold_ms:
            vote_messages.append(message)
            supported_node = ForkChoiceNode(
                root=data.beacon_block_root, payload_status=data.payload_status
            )
            # Record the indices of included messages whose votes resolve before the support threshold
            if (
                get_vote_resolution_time(store, supported_node, message_receipt_ms)
                < resolution_threshold_ms
            ):
                support_indices.append(len(vote_messages) - 1)

    return vote_messages, support_indices
```

#### New `index_local_head_votes`

```python
def index_local_head_votes(
    store: Store, slot: Slot
) -> tuple[dict[HeadVoteDeclaration, ACVote], dict[XMSSPubkey, set[ACVote]]]:
    """
    Index the slot's authenticated votes by exact declaration and by signing key.
    """
    local_votes_by_declaration: dict[HeadVoteDeclaration, ACVote] = {}
    votes_by_validator: dict[XMSSPubkey, set[ACVote]] = {}
    for message in store.head_vote_messages.get(slot, []):
        vote = store.validated_head_votes[hash_tree_root(message)]
        declaration = HeadVoteDeclaration(
            validator_index=message.validator_index,
            beacon_block_root=message.data.beacon_block_root,
            payload_status=message.data.payload_status,
        )
        local_votes_by_declaration[declaration] = vote
        votes_by_validator.setdefault(vote.pubkey, set()).add(vote)
    conflicting_votes_by_validator = {
        pubkey: votes for pubkey, votes in votes_by_validator.items() if len(votes) == 2
    }
    return local_votes_by_declaration, conflicting_votes_by_validator
```

#### New `get_vote_for_declaration`

```python
def get_vote_for_declaration(
    store: Store,
    declaration: HeadVoteDeclaration,
    local_votes_by_declaration: dict[HeadVoteDeclaration, ACVote],
    conflicting_votes_by_validator: dict[XMSSPubkey, set[ACVote]],
) -> ACVote | None:
    if declaration in local_votes_by_declaration:
        return local_votes_by_declaration[declaration]

    root = declaration.beacon_block_root
    if root not in store.block_states:
        return None
    validators = get_block_state(store, root).validators
    if declaration.validator_index >= len(validators):
        return None
    pubkey = validators[declaration.validator_index].pubkey
    if pubkey not in conflicting_votes_by_validator:
        return None

    # Both conflicting votes share the slot, key, index and secret.
    signed_vote = next(iter(conflicting_votes_by_validator[pubkey]))
    return ACVote(
        slot=signed_vote.slot,
        pubkey=pubkey,
        supported_node=ForkChoiceNode(root=root, payload_status=declaration.payload_status),
        validator_index=signed_vote.validator_index,
        secret=signed_vote.secret,
    )
```

#### New `can_support_declared_head`

```python
def can_support_declared_head(
    store: Store, tree: Sequence[ForkChoiceNode], vote: ACVote, have_signed_vote: bool
) -> bool:
    head = vote.supported_node
    if head not in tree:
        return False
    if have_signed_vote:
        return True  # Admission already checked this head's slot and payload status.
    head_slot = store.blocks[head.root].slot
    return head_slot <= vote.slot and (head_slot == vote.slot) == (
        head.payload_status == PAYLOAD_STATUS_PENDING
    )
```

#### New `get_proposal_votes_for_head_choice`

Each proposal declares votes from the preceding slot. Before the deadline, the
receiver needs a vote for every declaration across all proposals. At least one
proposal must also have support for every head whose support bit it sets. A
timely vote held by the proposer can fall outside the receiver's admission
window. In that case the receiver can wait until the head-vote deadline even if
it received the declared message.

```python
def get_proposal_votes_for_head_choice(
    store: Store, tree: Sequence[ForkChoiceNode], slot: Slot
) -> tuple[set[ACVote], set[ACVote], bool]:
    if slot == GENESIS_SLOT:
        return set(), set(), False
    proposals = [
        cast("BeaconBlock", store.blocks[root])
        for root in {node.root for node in tree}
        if store.blocks[root].slot == slot
    ]
    vote_slot = Slot(slot - 1)
    local_votes_by_declaration, conflicting_votes_by_validator = index_local_head_votes(
        store, vote_slot
    )
    declared_votes: set[ACVote] = set()
    declared_votes_supporting_heads: set[ACVote] = set()
    have_votes_for_all_declarations = True
    some_proposal_has_all_requested_support = False
    for proposal in proposals:
        proposal_has_all_requested_support = True
        for declaration, support_requested in zip(
            proposal.body.head_vote_declarations, proposal.body.head_vote_support_bits, strict=True
        ):
            vote = get_vote_for_declaration(
                store,
                declaration,
                local_votes_by_declaration,
                conflicting_votes_by_validator,
            )
            if vote is None:
                have_votes_for_all_declarations = False
            else:
                declared_votes.add(vote)
            if support_requested:
                if vote is not None and can_support_declared_head(
                    store, tree, vote, declaration in local_votes_by_declaration
                ):
                    declared_votes_supporting_heads.add(vote)
                else:
                    proposal_has_all_requested_support = False
        some_proposal_has_all_requested_support |= proposal_has_all_requested_support
    can_vote_before_deadline = (
        have_votes_for_all_declarations and some_proposal_has_all_requested_support
    )
    return declared_votes, declared_votes_supporting_heads, can_vote_before_deadline
```

#### New `compute_merged_view`

*Note*: Merges votes by their logical identity and combines their support. An
exact pool match supplies the same validator index and secret in both views.
Conflicting votes are used only when the exact signed vote is absent from the
pool.

```python
def compute_merged_view(
    store: Store,
    votes_from_messages: tuple[list[HeadVoteMessage], list[int]],
    votes_from_blocks: tuple[set[ACVote], set[ACVote]],
) -> tuple[set[ACVote], set[ACVote]]:
    """
    Return the merged vote set and its supporting subset.
    """
    votes: set[ACVote] = set()
    support_votes: set[ACVote] = set()

    # Process p2p message votes
    for index, message_vote in enumerate(votes_from_messages[0]):
        vote = store.validated_head_votes[hash_tree_root(message_vote)]
        votes.add(vote)
        if index in votes_from_messages[1]:
            support_votes.add(vote)

    return votes | votes_from_blocks[0], support_votes | votes_from_blocks[1]
```

#### New `get_ptc_ballots_by_cutoff`

*Note*: A PTC ballot is a held, signed PTC vote, written as the declaration that
names it.

```python
def get_ptc_ballots_by_cutoff(
    store: Store, slot: Slot, receipt_threshold_ms: Uint64
) -> set[PTCVoteDeclaration]:
    """
    Return the PTC votes for ``slot`` received before ``receipt_threshold_ms``.
    """
    return {
        PTCVoteDeclaration(
            validator_index=message.validator_index,
            beacon_block_root=message.data.beacon_block_root,
            payload_present=message.data.payload_present,
            blob_data_available=message.data.blob_data_available,
        )
        for message in store.ptc_messages.get(slot, [])
        if store.ptc_message_receipt_times[hash_tree_root(message)] < receipt_threshold_ms
    }
```

#### New `get_proposal_ptc_ballots_for_payload_choice`

Each proposal declares the PTC votes from the preceding slot that its proposer
counted. A declaration counts once the store holds its signed vote, at any
receipt time. Two distinct held votes by the declared validator back any
declaration by that validator, since it counts only once and never as timely.
Before the deadline, the receiver needs every declaration across all proposals
to be backed.

```python
def get_proposal_ptc_ballots_for_payload_choice(
    store: Store, tree: Sequence[ForkChoiceNode], slot: Slot
) -> tuple[set[PTCVoteDeclaration], bool]:
    ballots: set[PTCVoteDeclaration] = set()
    have_votes_for_all_declarations = True
    if slot == GENESIS_SLOT:
        return ballots, have_votes_for_all_declarations
    held = get_ptc_ballots_by_cutoff(store, Slot(slot - 1), INFINITE_TIME_MS)
    proposals = [
        cast("BeaconBlock", store.blocks[root])
        for root in {node.root for node in tree}
        if store.blocks[root].slot == slot
    ]
    for proposal in proposals:
        for declaration in proposal.body.ptc_vote_declarations:
            evidence = {
                ballot for ballot in held if ballot.validator_index == declaration.validator_index
            }
            if declaration in held:
                ballots.add(declaration)
            elif len(evidence) == 2:
                ballots |= evidence
            else:
                have_votes_for_all_declarations = False
    return ballots, have_votes_for_all_declarations
```

#### New `get_head_votes_by_cutoff`

```python
def get_head_votes_by_cutoff(
    store: Store, slot: Slot, resolution_threshold_ms: Uint64
) -> tuple[set[ACVote], set[ACVote]]:
    """
    Return all signed pool votes for ``slot`` and the subset resolved before the
    resolution threshold.
    """
    votes_from_messages = get_head_vote_messages_by_cutoff(
        store, slot, INFINITE_TIME_MS, resolution_threshold_ms
    )
    return compute_merged_view(store, votes_from_messages, (set(), set()))
```

#### New `get_equivocating_pubkeys`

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

#### New `get_viable_ancestor`

```python
def get_viable_ancestor(
    store: Store,
    fg_frame: FGFrame,
    viable_tree: Sequence[ForkChoiceNode],
    node: ForkChoiceNode,
) -> ForkChoiceNode:
    """
    Return the deepest ancestor in the viable subtree, or the finalized node.
    """
    ancestors = {ancestor for ancestor in viable_tree if is_ancestor(store, node, ancestor)}
    return get_deepest_node(store, ancestors) if ancestors else fg_frame.finalized_node
```

#### New `get_live_locks`

*Note*: Every lock read uses its viable ancestor. Lock updates store this
ancestor so that a later change to the FG frame cannot restore the old node.

```python
def get_live_locks(store: Store, fg_frame: FGFrame) -> set[ACLock]:
    """
    Return unexpired locks in the frame, each moved to its viable ancestor.
    """
    viable_tree = get_viable_subtree(store, fg_frame, fg_frame.tree)
    return {
        ACLock(
            node=get_viable_ancestor(store, fg_frame, viable_tree, lock.node),
            vote_slot=lock.vote_slot,
            fast=lock.fast,
            expiry_slot=lock.expiry_slot,
        )
        for lock in store.locks
        if lock.node in fg_frame.tree
        and store.time_ms < compute_time_at_slot_ms(store.genesis_time_ms, lock.expiry_slot + 1)
    }
```

#### New `get_highest_live_lock_node`

*Note*: Live lock nodes form a chain. Compatibility with the highest node
therefore implies compatibility with every live lock.

```python
def get_highest_live_lock_node(store: Store, live_locks: set[ACLock]) -> ForkChoiceNode | None:
    if not live_locks:
        return None
    return get_deepest_node(store, {lock.node for lock in live_locks})
```

#### New `conflicts_with_lock`

```python
def conflicts_with_lock(
    store: Store, highest_lock_node: ForkChoiceNode | None, node: ForkChoiceNode
) -> bool:
    return highest_lock_node is not None and not is_compatible(store, highest_lock_node, node)
```

#### New `compute_fast_lock_expiry`

*Note*: At the update for vote slot `slot`, the store clock is in `slot + 1`, so
each live lock expires in `slot + 1` or later. A lock moved to the finalized
node still contributes.

```python
def compute_fast_lock_expiry(live_locks: set[ACLock], slot: Slot) -> Slot:
    expiries = {lock.expiry_slot for lock in live_locks if lock.fast}
    if len(expiries) == 0:
        return slot + 2
    return min(slot + SLOW_LOCK_WINDOW, max(expiries) + FAST_LOCK_EXTENSION)
```

#### Modified `should_extend_payload`

*Note*: Decides between the *full* and *empty* nodes of the previous slot's
block `root`. It extends a verified payload only if a strict majority of the
distinct PTC participants in `ptc_ballots` voted the payload present and its
blob data available for `root`. Votes for other roots and votes that are not
timely count only toward participation. An equivocating participant counts once
and never as timely. Without a majority, including a tie or no votes, the choice
is *empty*. The proposer boost plays no part.

```python
def should_extend_payload(
    store: Store,
    root: Root,
    # [New in EIP8453]
    ptc_ballots: set[PTCVoteDeclaration],
) -> bool:
    assert store.blocks[root].slot + 1 == get_current_slot(store)
    if not is_payload_verified(store, root):
        return False
    # [Modified in EIP8453]
    participants = [ballot.validator_index for ballot in ptc_ballots]
    timely = {
        ballot.validator_index
        for ballot in ptc_ballots
        if participants.count(ballot.validator_index) == 1
        and ballot.beacon_block_root == root
        and ballot.payload_present
        and ballot.blob_data_available
    }
    return 2 * len(timely) > len(set(participants))
```

#### Modified `get_payload_status_tiebreaker`

```python
def get_payload_status_tiebreaker(
    store: Store,
    node: ForkChoiceNode,
    # [New in EIP8453]
    ptc_ballots: set[PTCVoteDeclaration],
) -> Uint8:
    if is_previous_slot_payload_decision(store, node):
        # To decide on a payload from the previous slot, choose
        # between FULL and EMPTY based on `should_extend_payload`
        if node.payload_status == PAYLOAD_STATUS_EMPTY:
            return Uint8(1)
        # [Modified in EIP8453]
        if should_extend_payload(store, node.root, ptc_ballots):
            return Uint8(2)
        return Uint8(0)
    else:
        return node.payload_status
```

#### New `compute_ghost_head`

```python
def compute_ghost_head(
    store: Store,
    anchor: ForkChoiceNode,
    tree: Sequence[ForkChoiceNode],
    get_score: Callable[[ForkChoiceNode], Uint64],
    is_eligible: Callable[[ForkChoiceNode], bool],
    ptc_ballots: set[PTCVoteDeclaration],
) -> ForkChoiceNode:
    """
    Return the head reached by a GHOST walk from ``anchor``,
    using the supplied scoring and eligibility functions, and the PTC ballots
    that decide the previous slot's payload.
    """
    head = anchor
    while True:
        eligible_children = [
            child
            for child in get_node_children(store, head)
            if child in tree and is_eligible(child)
        ]
        if len(eligible_children) == 0:
            return head
        head = max(
            eligible_children,
            key=lambda child: (
                get_score(child),
                child.root,
                get_payload_status_tiebreaker(store, child, ptc_ballots),
            ),
        )
```

#### New `compute_head_walk_score`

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

#### New `is_eligible_for_head_walk`

*Note*: A node is eligible for the head walk if it is a full or empty node from
the previous slot, an empty node, a pending node whose parent block is not yet a
viable head, a node whose block is from the current slot, or a node whose
head-walk score exceeds half the participating seats. So from two slots after
its block on, a full node needs that majority, and the walk otherwise takes the
empty node.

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
    # A full node gets no waiver for a non-viable parent
    if node.payload_status == PAYLOAD_STATUS_PENDING and parent not in fg_frame.viable_heads:
        return True

    if block.slot == get_current_slot(store):
        return True

    voting_seat_count = count_head_vote_seats(store, votes, slot)
    score = compute_head_walk_score(store, votes, support_votes, slot, node)

    # Require a strict majority of participating seats
    return 2 * score > voting_seat_count
```

#### New `get_head_walk_anchor`

*Note*: Use the full FG frame even when the caller selects votes and blocks from
a restricted view.

```python
def get_head_walk_anchor(store: Store, fg_frame: FGFrame) -> ForkChoiceNode:
    """
    Return the highest live lock node, or the finalized node if there is no lock.
    """
    highest_lock_node = get_highest_live_lock_node(store, get_live_locks(store, fg_frame))
    if highest_lock_node is None:
        return fg_frame.finalized_node
    return highest_lock_node
```

#### New `get_head_in_tree`

*Note*: The anchor always uses the full FG frame, even when the walk is
restricted to a smaller viable subtree.

```python
def get_head_in_tree(
    store: Store,
    fg_frame: FGFrame,
    viable_tree: Sequence[ForkChoiceNode],
    votes: set[ACVote],
    support_votes: set[ACVote],
    slot: Slot,
    ptc_ballots: set[PTCVoteDeclaration],
) -> ForkChoiceNode:
    """
    Return the head reached in the supplied viable subtree.
    """
    anchor = get_head_walk_anchor(store, fg_frame)
    return compute_ghost_head(
        store=store,
        anchor=anchor,
        tree=viable_tree,
        get_score=lambda node: compute_head_walk_score(store, votes, support_votes, slot, node),
        is_eligible=lambda node: is_eligible_for_head_walk(
            store, fg_frame, votes, support_votes, slot, node
        ),
        ptc_ballots=ptc_ballots,
    )
```

#### New `get_voter_subtree`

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
        if get_block_and_payload_receipt_time(store, node) < view_freeze_ms
        or any(is_ancestor(store, proposal, node) for proposal in slot_proposals)
    ]
```

#### New `count_non_equivocating_support_seats`

*Note*: Counts the seats of non-equivocating validators whose support votes name
the node or one of its descendants.

```python
def count_non_equivocating_support_seats(
    store: Store,
    votes: set[ACVote],
    support_votes: set[ACVote],
    slot: Slot,
    node: ForkChoiceNode,
) -> Uint64:
    """
    Count non-equivocating seats supporting ``node``.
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
    )
```

#### New `get_confirmed_head`

*Note*: Nodes with a strict majority of participating seats form a single chain:
non-equivocating support cannot extend two conflicting nodes.

```python
def get_confirmed_head(
    store: Store,
    tree: Sequence[ForkChoiceNode],
    votes: set[ACVote],
    support_votes: set[ACVote],
    slot: Slot,
) -> ForkChoiceNode | None:
    """
    Return the deepest node with a strict majority of participating seats,
    or ``None`` if no node has sufficient support.
    """
    voting_seat_count = count_head_vote_seats(store, votes, slot)
    candidates = {
        node
        for node in tree
        if 2 * count_non_equivocating_support_seats(store, votes, support_votes, slot, node)
        > voting_seat_count
    }
    return get_deepest_node(store, candidates) if candidates else None
```

#### New `compute_confirmed_lock`

*Note*: Computes the confirmed path and the lock as the deepest node in the
confirmed path. Candidate nodes are selected from the FG frame, excluding
genesis and nodes that conflict with the highest live lock.

```python
def compute_confirmed_lock(
    store: Store,
    tree: Sequence[ForkChoiceNode],
    highest_lock_node: ForkChoiceNode | None,
    confirmed: ForkChoiceNode,
    test_predicate: Callable[[ForkChoiceNode], bool],
) -> ForkChoiceNode | None:
    """
    Return the deepest selected path node, or ``None``.
    """
    path = {
        node
        for node in tree
        if is_ancestor(store, confirmed, node)
        and store.blocks[node.root].slot > GENESIS_SLOT
        and not conflicts_with_lock(store, highest_lock_node, node)
        and test_predicate(node)
    }

    return get_deepest_node(store, path) if len(path) > 0 else None
```

#### New `compute_fast_lock`

*Note*: Selects non-genesis nodes on the path to `confirmed` within the FG frame
whose confirmation support reaches the fast-lock seat threshold. The deepest
selected node is the fast lock.

```python
def compute_fast_lock(
    store: Store,
    tree: Sequence[ForkChoiceNode],
    highest_lock_node: ForkChoiceNode | None,
    votes: set[ACVote],
    support_votes: set[ACVote],
    slot: Slot,
    confirmed: ForkChoiceNode,
) -> ForkChoiceNode | None:
    """
    Return the fast lock, or ``None``.
    """
    return compute_confirmed_lock(
        store=store,
        tree=tree,
        highest_lock_node=highest_lock_node,
        confirmed=confirmed,
        test_predicate=lambda node: (
            count_non_equivocating_support_seats(store, votes, support_votes, slot, node)
            >= HEAD_VOTE_FAST_LOCK_THRESHOLD
        ),
    )
```

#### New `compute_slow_lock`

*Note*: The slow lock requires:

- Saved confirmations in the FG frame for each of the previous
  `SLOW_LOCK_WINDOW - 1` slots.
- A non-genesis node in the FG frame that is an ancestor of or equal to both the
  current candidate and every saved confirmation in that window.

The deepest such node is the slow lock.

```python
def compute_slow_lock(
    store: Store,
    tree: Sequence[ForkChoiceNode],
    highest_lock_node: ForkChoiceNode | None,
    slot: Slot,
    confirmed: ForkChoiceNode,
) -> ForkChoiceNode | None:
    """
    Return the slow lock, or ``None`` if the window or common ancestor is missing.
    """
    if slot + 1 < SLOW_LOCK_WINDOW:
        return None

    previous_slots = range(slot + 1 - SLOW_LOCK_WINDOW, slot)
    if not all(
        Slot(j) in store.saved_confirmations and store.saved_confirmations[Slot(j)] in tree
        for j in previous_slots
    ):
        return None

    slow_lock = compute_confirmed_lock(
        store=store,
        tree=tree,
        highest_lock_node=highest_lock_node,
        confirmed=confirmed,
        test_predicate=lambda node: all(
            is_ancestor(store, store.saved_confirmations[Slot(j)], node) for j in previous_slots
        ),
    )
    return slow_lock
```

### Store mutators

#### New `add_locks`

```python
def add_locks(store: Store, fg_frame: FGFrame, locks: set[ACLock]) -> None:
    """
    Add locks, remove expired or out-of-frame locks, and store their viable ancestors.
    """
    store.locks |= locks
    store.locks = get_live_locks(store, fg_frame)
```

#### New `update_locks_and_confirmation`

```python
def update_locks_and_confirmation(
    store: Store,
    slot: Slot,
    fg_frame: FGFrame,
    live_locks: set[ACLock],
    highest_lock_node: ForkChoiceNode | None,
    confirmed: ForkChoiceNode,
    fast_lock: ForkChoiceNode | None,
    slow_lock: ForkChoiceNode | None,
) -> None:
    """
    Record the candidate and separate fast and slow locks, even when confirmation is vetoed.
    """
    store.saved_confirmations[slot] = confirmed
    vetoed = conflicts_with_lock(store, highest_lock_node, confirmed)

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

#### New `record_head_vote_message`

```python
def record_head_vote_message(store: Store, message: HeadVoteMessage, vote: ACVote) -> None:
    """
    Store the vote with its receipt time, authenticated key and opening.
    """
    slot_pool = store.head_vote_messages.get(message.data.slot, [])
    slot_pool.append(message)
    store.head_vote_messages[message.data.slot] = slot_pool

    # Add receipt time
    message_root = hash_tree_root(message)
    store.head_vote_message_receipt_times[message_root] = store.time_ms
    store.validated_head_votes[message_root] = vote
```

### `on_tick` helpers

#### New `update_confirmation`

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
    votes, support_votes = get_head_votes_by_cutoff(store, slot, support_cutoff_ms)
    confirmed = get_confirmed_head(store, fg_frame.tree, votes, support_votes, slot)

    # Return if there is no confirmation
    if confirmed is None:
        store.saved_confirmations.pop(slot, None)
        return

    live_locks = get_live_locks(store, fg_frame)
    highest_lock_node = get_highest_live_lock_node(store, live_locks)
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

#### New `count_opposing_seats`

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

#### New `unlock`

```python
def unlock(
    store: Store,
    fg_frame: FGFrame,
    slot: Slot,
    votes: set[ACVote],
    support_votes: set[ACVote],
) -> None:
    """
    Move live locks using the supplied vote and support view.
    """
    equivocating_pubkeys = get_equivocating_pubkeys(votes)
    equivocating_votes = {vote for vote in votes if vote.pubkey in equivocating_pubkeys}

    locks = set()
    for lock in get_live_locks(store, fg_frame):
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
            get_deepest_node(store, fallback_path)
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

### `on_head_vote_message` helpers

#### New `is_valid_head_vote_opening`

```python
def is_valid_head_vote_opening(state: BeaconState, message: HeadVoteMessage) -> bool:
    if not is_head_vote_payload_status_valid(state, message.data):
        return False
    if compute_epoch_at_slot(message.data.slot) < EIP8453_FORK_EPOCH:
        return False
    if message.validator_index >= len(state.validators):
        return False
    return is_valid_vrf_proof(state, message.validator_index, message.data.slot, message.proof)
```

#### New `is_valid_head_vote_signature`

```python
def is_valid_head_vote_signature(state: BeaconState, message: HeadVoteMessage) -> bool:
    domain = get_domain(state, DOMAIN_HEAD_VOTE, compute_epoch_at_slot(message.data.slot))
    signing_root = compute_signing_root(message.data, domain)
    leaf_index = compute_xmss_leaf_index(message.data.slot, LEAF_OFFSET_HEAD_VOTE)
    pubkey = state.validators[message.validator_index].pubkey
    return xmss_verify(pubkey, leaf_index, signing_root, message.signature)
```
