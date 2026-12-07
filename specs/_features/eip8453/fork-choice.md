# EIP8453 -- Fork Choice

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Internal API](#internal-api)
  - [New `get_ac_frame`](#new-get_ac_frame)
  - [New `get_ac_proposal`](#new-get_ac_proposal)
  - [New `prepare_head_vote`](#new-prepare_head_vote)
  - [New `get_ac_vote_head`](#new-get_ac_vote_head)
  - [New `get_confirmed_execution_block_hash`](#new-get_confirmed_execution_block_hash)
- [External API](#external-api)
  - [New `get_confirmed_node`](#new-get_confirmed_node)
  - [Modified `get_head`](#modified-get_head)

<!-- mdformat-toc end -->

The fork-choice APIs use the [local store](./fork-choice/local-store.md), the
[available chain](./fork-choice/available-chain.md), and the
[finality gadget](./fork-choice/finality-gadget.md).

## Internal API

### New `get_ac_frame`

*Notes*: At or after the support cutoff, returns the FG confirmation node. It is
the highest viable effective live fast-lock node whose vote slot is at least the
current slot minus two. Otherwise it is the highest viable non-genesis ancestor
of the highest effective live lock (including that lock itself) accepted locally
by the start of the slot `DEEP_FG_SOURCE_SLOTS` ago. Without a live lock, the
finalized node stands in for the lock, as in
[the Lean source selection](https://github.com/ethlabs-org/verified-consensus/commit/477db78461bdfcb3b22f62ccd99d9738b60a3e06).
Time before joining, restart, or fork activation does not count. With no such
node, return `None`.

The AC frame is used by validators at scheduled FG duties. Each duty reads the
currently eligible source; publication is deduplicated by each validator's
persistent signing record rather than a node-level source watermark. A later
duty may therefore read a source equal to or ancestral to an earlier source.

```python
def get_ac_frame(store: Store) -> ForkChoiceNode | None:
    assert get_time_into_slot_ms(store) >= get_support_cutoff_ms()

    current_slot = get_current_slot(store)
    fg_frame = get_fg_frame(store)
    viable_subtree = get_viable_subtree(store, fg_frame, fg_frame.tree)
    live_locks = get_live_locks(store, fg_frame)
    candidates = {
        lock.node
        for lock in live_locks
        if lock.fast and current_slot <= lock.vote_slot + 2 and lock.node in viable_subtree
    }
    if candidates:
        return get_highest_node(store, candidates)

    if current_slot < DEEP_FG_SOURCE_SLOTS:
        return None
    anchor = get_highest_live_lock_node(store, fg_frame)
    cutoff = compute_time_at_slot_ms(store.genesis_time_ms, current_slot - DEEP_FG_SOURCE_SLOTS)
    if store.deep_since_ms > cutoff:
        return None
    deep = {
        node
        for node in viable_subtree
        if store.blocks[node.root].slot > GENESIS_SLOT
        and is_ancestor(store, anchor, node)
        and get_node_receipt_time(store, node) <= cutoff
    }
    return get_highest_node(store, deep) if deep else None
```

### New `get_ac_proposal`

*Note*: At the start of a slot, selects the proposal head using received and
resolved P2P votes from the previous slot, and every PTC vote of the previous
slot that the node holds, with no binding and no cutoff. The head's payload
status decides whether the block builds on its parent's payload. Returns the
head, declarations and support bits. PTC votes are not declared. The proposal
walk and its anchor use a temporary unlocked view; the node retains its original
locks for voting. The receipt and resolution thresholds are infinite, so whether
a vote is support depends only on its data and the store, not on when the vote
or its block was received. If the head-vote declaration cap is exceeded, votes
by pubkeys with seats under the dynasty of their slot, including their
equivocation evidence, take priority. Within each priority group, declarations
keep pool order.

See
[the Lean proposal construction](https://github.com/ethlabs-org/verified-consensus/commit/43a5db7af687087aad91520567199df476404743)
for the corresponding read-only proposal step.

```python
def get_ac_proposal(
    store: Store,
) -> tuple[ForkChoiceNode, HeadVoteDeclarations, HeadVoteSupportBits]:
    assert get_time_into_slot_ms(store) == Uint64(0)

    current_slot = get_current_slot(store)
    assert current_slot > GENESIS_SLOT

    fg_frame = get_fg_frame(store)
    # Build the view from P2P votes only
    votes, support_votes = get_head_votes_by_cutoff(
        store,
        current_slot - 1,
        receipt_threshold_ms=INFINITE_TIME_MS,
        resolution_threshold_ms=INFINITE_TIME_MS,
    )
    proposal_store = replace(store)
    unlock(proposal_store, fg_frame, current_slot - 1, votes, support_votes)
    head = get_head_in_tree(
        store=proposal_store,
        fg_frame=fg_frame,
        viable_tree=get_viable_subtree(store, fg_frame, fg_frame.tree),
        votes=votes,
        support_votes=support_votes,
        slot=current_slot - 1,
        # [New in EIP8453]
        full_bound_root=None,
        ptc_cutoff_ms=INFINITE_TIME_MS,
    )

    # Convert a pending head to empty for proposal construction
    if head.payload_status == PAYLOAD_STATUS_PENDING:
        head = ForkChoiceNode(root=head.root, payload_status=PAYLOAD_STATUS_EMPTY)

    # In admission order
    if current_slot - 1 in store.head_votes:
        pool_votes = store.head_votes[current_slot - 1]
    else:
        pool_votes = []
    vote_indices = list(range(len(pool_votes)))
    declaration_limit = 4 * HEAD_VOTE_COMMITTEE_SIZE
    if len(vote_indices) > declaration_limit:
        snapshots, dynasty = get_ac_snapshots_and_dynasty(store, current_slot - 1)
        pubkeys_with_seats = {
            vote.pubkey
            for vote in votes
            if compute_ac_seat_count(
                snapshots, dynasty, vote.slot, vote.validator_index, vote.secret
            )
            > 0
        }
        vote_indices.sort(
            key=lambda vote_index: pool_votes[vote_index].pubkey not in pubkeys_with_seats
        )

    declarations = HeadVoteDeclarations()
    support_bits = HeadVoteSupportBits()
    for vote_index in vote_indices[:declaration_limit]:
        vote = pool_votes[vote_index]
        declarations.append(
            HeadVoteDeclaration(
                validator_index=vote.validator_index,
                beacon_block_root=vote.supported_node.root,
                payload_status=vote.supported_node.payload_status,
            )
        )
        support_bits.append(Boolean(vote in support_votes))
    return head, declarations, support_bits
```

### New `prepare_head_vote`

*Note*: Unlocks and walks for the voter in `slot` on a copy of the store, so the
store's locks change only when the vote is cast. Walks the voter's viable
subtree, falling back to the full FG tree if that subtree is empty. If the walk
starts at a block outside that tree, it may also step into the block's payload
statuses that are viable in the full FG tree, so it does not stop at the block
undecided. Either way, it walks into the previous slot's fresh *full* node only
under
[`is_fresh_full_ready`](./fork-choice/available-chain.md#new-is_fresh_full_ready),
or when that full node is in the voter's tree and its empty sibling is not. Then
the full node is the only status there, and the walk takes it rather than stop.
So an honest walk never ends at an earlier block's pending node. This matches
[the Lean walk domain](https://github.com/ethlabs-org/verified-consensus/blob/d6d4bda5209c0f27ebe5e867f544565a40b49bdd/ConsensusLean/Instances/EpbsGoldilocks/Spec/AC.lean#L208-L214).
The previous slot's payload counts its PTC votes against the proposal's binding,
with single votes cut off at the view freeze. Returns the head and the unlocked
locks.

```python
def prepare_head_vote(
    store: Store,
    fg_frame: FGFrame,
    votes: set[ACVote],
    support_votes: set[ACVote],
    slot: Slot,
) -> tuple[ForkChoiceNode, set[ACLock]]:
    vote_store = replace(store)
    unlock(vote_store, fg_frame, slot - 1, votes, support_votes)
    voter_tree = get_voter_subtree(vote_store, fg_frame.tree, slot)
    frozen_tree = get_viable_subtree(vote_store, fg_frame, voter_tree)
    if len(frozen_tree) == 0:
        frozen_tree = get_viable_subtree(vote_store, fg_frame, fg_frame.tree)
    # [New in EIP8453]
    # A walk that starts at a block outside the frozen tree may step into the
    # block's payload statuses that are viable in the full FG tree
    start = get_highest_live_lock_node(vote_store, fg_frame)
    start_block = ForkChoiceNode(root=start.root, payload_status=PAYLOAD_STATUS_PENDING)
    start_nodes = []
    if start_block not in frozen_tree:
        start_nodes = [
            node
            for node in get_viable_subtree(vote_store, fg_frame, fg_frame.tree)
            if node.root == start.root and node.payload_status != PAYLOAD_STATUS_PENDING
        ]
    full_bound_root = get_full_bound_root(store, fg_frame.tree, slot)
    viable_tree = [
        node
        for node in list(frozen_tree) + start_nodes
        if is_fresh_full_ready(store, node, slot, full_bound_root)
        # A frozen full node whose empty sibling is not frozen is the only status
        or (
            node in frozen_tree
            and ForkChoiceNode(root=node.root, payload_status=PAYLOAD_STATUS_EMPTY)
            not in frozen_tree
        )
    ]
    view_freeze_ms = compute_time_at_slot_ms(store.genesis_time_ms, slot - 1) + get_view_freeze_ms()
    head = get_head_in_tree(
        store=vote_store,
        fg_frame=fg_frame,
        viable_tree=viable_tree,
        votes=votes,
        support_votes=support_votes,
        slot=slot - 1,
        # [New in EIP8453]
        full_bound_root=full_bound_root,
        ptc_cutoff_ms=view_freeze_ms,
    )
    return head, vote_store.locks
```

### New `get_ac_vote_head`

*Note*: Prepares the head as soon as the voter's walk reaches a current-slot
proposal, or at the head-vote deadline for any head. Before the deadline, a walk
that ends elsewhere leaves the store unchanged, so the voter waits for more
evidence instead of voting against the proposal. Returns `None` before then or
after a missed deadline. The prepared result remains stable for the slot. Merges
the frozen local P2P view with views from current slot proposals. This matches
[the Lean `tryVote`](https://github.com/ethlabs-org/verified-consensus/blob/0b2c36d337048bf67c01d25314ca4ce3d01004f7/ConsensusLean/Instances/Goldilocks/Spec/AC/Actions.lean#L53-L62)
and its ePBS counterpart
[`tryHead`](https://github.com/ethlabs-org/verified-consensus/blob/327a4df5050ae3a84393946aeea6efb528cb7181/ConsensusLean/Instances/EpbsGoldilocks/Spec/AC.lean#L253-L263),
whose extra payload-readiness condition holds because *full* nodes enter the
walk only once their payload is verified. Lean briefly also waited for every
declared head vote of the proposal before an early vote, and dropped that wait
in
[`tryHead` at fbd37afea1b2](https://github.com/ethlabs-org/verified-consensus/blob/fbd37afea1b2b9c4736195080e0cba780dc4487e/ConsensusLean/Instances/EpbsGoldilocks/Spec/AC.lean#L277-L287),
which matches this rule.

The walk counts the previous slot's seats under the dynasty that the blocks the
voter holds now give that slot. The proposer counted under the blocks it held at
the start of the slot, which include the blocks the voter received before the
previous slot's view freeze. A block that reached the voter after that freeze
can therefore have changed the dynasty of the previous slot for the voter and
not for the proposer. This happens only when the block that enters a dynasty
spreads after the dynasty has started. If the walk does not reach a proposal and
the blocks received before the freeze give the previous slot another dynasty,
the voter walks again on a copy of the store that reads only those blocks, and
keeps that walk if it reaches a proposal. Otherwise the voter keeps the first
walk.

Only blocks of the slot's
[elected proposer](./fork-choice/available-chain.md#new-get_elected_tree) count
as proposals, for the walk, the second walk and the early vote. An extra
proposal that the first walk reached would otherwise end the search before the
second walk could reach the elected one.

```python
def get_ac_vote_head(store: Store) -> ForkChoiceNode | None:
    current_slot = get_current_slot(store)
    if store.prepared_head_vote is not None and store.prepared_head_vote[0] == current_slot:
        return store.prepared_head_vote[1]
    elapsed = get_time_into_slot_ms(store)
    if elapsed > get_head_vote_due_ms():
        return None
    fg_frame = get_fg_frame(store)
    # [New in EIP8453]
    # Only the elected proposer's blocks are proposals of this slot
    fg_frame = replace(fg_frame, tree=get_elected_tree(store, fg_frame.tree, current_slot))

    if current_slot == GENESIS_SLOT:
        if elapsed < get_head_vote_due_ms():
            return None
        store.prepared_head_vote = (current_slot, fg_frame.finalized_node)
        return fg_frame.finalized_node
    votes, support_votes = get_merged_head_votes(store, fg_frame.tree, current_slot)
    head, locks = prepare_head_vote(store, fg_frame, votes, support_votes, current_slot)
    if store.blocks[head.root].slot != current_slot:
        view_freeze_ms = (
            compute_time_at_slot_ms(store.genesis_time_ms, current_slot - 1) + get_view_freeze_ms()
        )
        earlier_store = replace(store, dynasty_cutoff_ms=view_freeze_ms)
        _, dynasty = get_ac_snapshots_and_dynasty(store, current_slot - 1)
        _, earlier_dynasty = get_ac_snapshots_and_dynasty(earlier_store, current_slot - 1)
        if earlier_dynasty != dynasty:
            earlier_head, earlier_locks = prepare_head_vote(
                earlier_store, fg_frame, votes, support_votes, current_slot
            )
            if store.blocks[earlier_head.root].slot == current_slot:
                head, locks = earlier_head, earlier_locks

    # Vote early only for a current-slot proposal
    is_proposal = store.blocks[head.root].slot == current_slot
    if elapsed < get_head_vote_due_ms() and not is_proposal:
        return None
    store.locks = locks

    # Current-slot votes name the block without deciding its payload. An earlier
    # head keeps its own status, including pending when the walk stopped there.
    if is_proposal:
        head = ForkChoiceNode(root=head.root, payload_status=PAYLOAD_STATUS_PENDING)
    store.prepared_head_vote = (current_slot, head)
    return head
```

### New `get_confirmed_execution_block_hash`

*Note*: Returns the confirmed execution block hash for the Engine API. In the
case of an empty slot a payload from a past slot can still be confirmed.

```python
def get_confirmed_execution_block_hash(store: Store) -> Hash32:
    confirmed_node = get_confirmed_node(store)
    confirmed_block = store.blocks[confirmed_node.root]
    bid = confirmed_block.body.signed_execution_payload_bid.message
    if confirmed_node.payload_status == PAYLOAD_STATUS_FULL:
        return bid.block_hash
    else:
        return bid.parent_block_hash
```

## External API

### New `get_confirmed_node`

*Note*: Returns the highest common ancestor of the current head and the latest
confirmed node, using the finalized node when the latter is outside the FG
frame. Ancestry includes payload status, so the result can be pending.

```python
def get_confirmed_node(store: Store) -> ForkChoiceNode:
    fg_frame = get_fg_frame(store)
    confirmed = (
        store.latest_confirmed
        if store.latest_confirmed in fg_frame.tree
        else fg_frame.finalized_node
    )
    head = get_head(store)
    return get_highest_node(
        store,
        {
            node
            for node in fg_frame.tree
            if is_ancestor(store, confirmed, node) and is_ancestor(store, head, node)
        },
    )
```

### Modified `get_head`

*Note*: This function is modified to use the new fork-choice algorithm. It uses
current slot votes at or after the support cutoff, and previous slot votes
otherwise. The previous slot's payload counts its PTC votes against the binding
of the current-slot proposal, with single votes cut off at the view freeze, as
the voter does.

```python
def get_head(store: Store) -> ForkChoiceNode:
    current_slot = get_current_slot(store)
    if current_slot == GENESIS_SLOT:
        return ForkChoiceNode(
            root=store.finalized_checkpoint.root,
            payload_status=PAYLOAD_STATUS_EMPTY,
        )

    if get_time_into_slot_ms(store) >= get_support_cutoff_ms():
        slot = current_slot
    else:
        slot = current_slot - 1

    fg_frame = get_fg_frame(store)
    # [New in EIP8453]
    # Only the elected proposer's blocks are proposals of the current slot
    fg_frame = replace(fg_frame, tree=get_elected_tree(store, fg_frame.tree, current_slot))
    votes, support_votes = get_head_votes_by_cutoff(store, slot, INFINITE_TIME_MS, INFINITE_TIME_MS)
    # [New in EIP8453]
    view_freeze_ms = (
        compute_time_at_slot_ms(store.genesis_time_ms, current_slot - 1) + get_view_freeze_ms()
    )
    head = get_head_in_tree(
        store=store,
        fg_frame=fg_frame,
        viable_tree=get_viable_subtree(store, fg_frame, fg_frame.tree),
        votes=votes,
        support_votes=support_votes,
        slot=slot,
        full_bound_root=get_full_bound_root(store, fg_frame.tree, current_slot),
        ptc_cutoff_ms=view_freeze_ms,
    )

    # Never return pending
    if head.payload_status == PAYLOAD_STATUS_PENDING:
        return ForkChoiceNode(root=head.root, payload_status=PAYLOAD_STATUS_EMPTY)
    else:
        return head
```
