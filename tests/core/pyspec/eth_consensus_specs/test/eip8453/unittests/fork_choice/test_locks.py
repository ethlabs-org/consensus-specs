"""Locks and confirmed tips on a small fork with real payload-status nodes."""

from dataclasses import replace
from importlib import import_module
from types import SimpleNamespace

import pytest

from eth_consensus_specs.test import context
from eth_consensus_specs.test.helpers.keys import get_vrf_proof, get_vrf_root

pytestmark = pytest.mark.usefixtures("fake_xmss")


@pytest.fixture
def spec(preset, monkeypatch):
    spec = import_module(f"eth_consensus_specs.eip8453.{context.DEFAULT_TEST_PRESET}")
    monkeypatch.setattr(spec, "config", spec.config._replace(EIP8453_FORK_EPOCH=0))
    return spec


def at_slot(spec, slot):
    return spec.compute_time_at_slot_ms(spec.Uint64(0), spec.Slot(slot))


def finalized_subtree(spec, store):
    return spec.get_fg_frame(store).tree


def patch_synthetic_seats(spec, monkeypatch):
    # Synthetic votes encode their seat count in the low eight bytes of the secret.
    compute_count = spec.compute_ac_seat_count

    def seat_count(snapshots, dynasty, slot, validator_index, secret):
        if secret[8:] == bytes(24):
            return spec.bytes_to_uint64(secret[:8])
        return compute_count(snapshots, dynasty, slot, validator_index, secret)

    monkeypatch.setattr(spec, "compute_ac_seat_count", seat_count)
    compute_ptc_count = spec.compute_ptc_seat_count

    def ptc_seat_count(snapshots, dynasty, slot, validator_index, secret):
        if secret[8:] == bytes(24):
            return spec.bytes_to_uint64(secret[:8])
        return compute_ptc_count(snapshots, dynasty, slot, validator_index, secret)

    monkeypatch.setattr(spec, "compute_ptc_seat_count", ptc_seat_count)


@pytest.fixture
def tree(spec, monkeypatch):
    patch_synthetic_seats(spec, monkeypatch)
    # F -- P -- A -- A1
    #       \-- B -- B1
    blocks = {}
    states = {}
    nodes = {}
    for index, (name, parent, slot) in enumerate(
        [
            ("F", None, 0),
            ("P", "F", 1),
            ("A", "P", 2),
            ("B", "P", 3),
            ("A1", "A", 4),
            ("B1", "B", 5),
        ],
        start=1,
    ):
        root = spec.Root(index.to_bytes(32, "little"))
        block = spec.BeaconBlock(
            slot=slot, parent_root=nodes[parent].root if parent else spec.Root()
        )
        # Children build on EMPTY. Payloads are absent unless a test adds one.
        block.body.signed_execution_payload_bid.message.block_hash = root
        blocks[root] = block
        states[root] = spec.BeaconState(slot=11)
        nodes[name] = spec.ForkChoiceNode(root=root, payload_status=spec.PAYLOAD_STATUS_EMPTY)
    finalized = spec.HeightCheckpoint(height=0, root=nodes["F"].root)
    store = spec.Store(
        time_ms=at_slot(spec, 11) + spec.get_support_cutoff_ms(),
        genesis_time_ms=spec.Uint64(0),
        justified_checkpoint=finalized,
        finalized_checkpoint=finalized,
        blocks=blocks,
        block_states=states,
        payloads={},
        max_height=spec.Height(0),
        deep_since_ms=spec.Uint64(0),
        block_receipt_times=dict.fromkeys(blocks, spec.Uint64(0)),
        payload_receipt_times={},
        latest_confirmed=spec.ForkChoiceNode(
            root=nodes["F"].root, payload_status=spec.PAYLOAD_STATUS_PENDING
        ),
        saved_confirmations={},
        locks=set(),
        head_votes={},
        head_vote_receipt_times={},
    )
    return store, nodes


def lock(spec, node, slot=9, fast=True, expiry=13):
    return spec.ACLock(
        node=node, vote_slot=spec.Slot(slot), fast=fast, expiry_slot=spec.Slot(expiry)
    )


def vote(spec, store, node, validator, slot=10, received=None, seat_count=1):
    message = spec.HeadVoteMessage(
        validator_index=validator,
        data=spec.HeadVoteData(
            slot=slot, beacon_block_root=node.root, payload_status=node.payload_status
        ),
    )
    ac_vote = spec.ACVote(
        slot=message.data.slot,
        pubkey=spec.XMSSPubkey(validator.to_bytes(32, "little")),
        supported_node=node,
        validator_index=spec.ValidatorIndex(validator),
        secret=spec.Bytes32(seat_count.to_bytes(32, "little")),
    )
    if slot not in store.head_votes:
        store.head_votes[slot] = []
    if ac_vote not in store.head_votes[slot]:
        store.head_votes[slot].append(ac_vote)
    store.head_vote_receipt_times[ac_vote] = at_slot(spec, slot) if received is None else received


def held_votes(spec, store, messages):
    # The ACVotes the store holds for these admitted messages
    return [
        spec.get_ac_vote_from_message(store.block_states[m.data.beacon_block_root], m)
        for m in messages
    ]


def add_elected_validator(spec, state):
    state.validators.append(spec.Validator(pubkey=spec.xmss.SkToPk(1), vrf_root=get_vrf_root(0)))
    state.ac_snapshots[0] = spec.ACSnapshot(weights=spec.ACWeights(data=[1]))


def test_fast_expiry_grows_and_is_capped(spec, tree):
    store, nodes = tree
    expiries = []
    for slot in range(10, 43):
        store.time_ms = at_slot(spec, slot + 1) + spec.get_support_cutoff_ms()
        vote(spec, store, nodes["A"], 0, slot=slot, seat_count=spec.HEAD_VOTE_FAST_LOCK_THRESHOLD)
        spec.update_confirmation(store, spec.Slot(slot))
        current = [item for item in store.locks if item.vote_slot == slot and item.fast]
        assert len(current) == 1
        expiries.append(int(current[0].expiry_slot))
    assert expiries == list(range(12, 73, 2)) + [73, 74]


@pytest.mark.parametrize("expiry", [10, 11, 41])
def test_fast_expiry_matches_previous_rule_at_cutoff(spec, tree, expiry):
    store, nodes = tree
    slot = spec.Slot(10)
    store.time_ms = at_slot(spec, slot + 1) - 1
    store.locks = {lock(spec, nodes["A"], expiry=expiry)}
    vote(spec, store, nodes["A"], 0, slot=slot, seat_count=spec.HEAD_VOTE_FAST_LOCK_THRESHOLD)

    # At the cutoff, a lock expiring in the vote slot has already expired.
    latest_expiry = max(slot, expiry)
    previous_expiry = min(slot + spec.SLOW_LOCK_WINDOW, latest_expiry + spec.FAST_LOCK_EXTENSION)
    spec.on_tick(store, at_slot(spec, slot + 1) + spec.get_support_cutoff_ms())
    assert {item for item in store.locks if item.vote_slot == slot} == {
        lock(spec, nodes["A"], slot=slot, expiry=previous_expiry)
    }


def test_fast_expiry_paper_example_and_gap(spec, tree, monkeypatch):
    store, nodes = tree
    monkeypatch.setattr(spec, "SLOW_LOCK_WINDOW", spec.Slot(6))
    expiries = []
    for slot in [10, 11, 12, 13, 14, 16]:
        store.time_ms = at_slot(spec, slot + 1) + spec.get_support_cutoff_ms()
        vote(spec, store, nodes["A"], 0, slot=slot, seat_count=spec.HEAD_VOTE_FAST_LOCK_THRESHOLD)
        spec.update_confirmation(store, spec.Slot(slot))
        current = [item for item in store.locks if item.vote_slot == slot and item.fast]
        assert len(current) == 1
        expiries.append(int(current[0].expiry_slot))
    assert expiries == [12, 14, 16, 18, 20, 22]


@pytest.mark.parametrize("kind", ["slow", "expired", "outside_frame", "unverified_full"])
def test_fast_expiry_ignores_ineligible_locks(spec, tree, monkeypatch, kind):
    # A first fast lock gets the same extension as a renewal
    monkeypatch.setattr(spec, "FAST_LOCK_EXTENSION", spec.Slot(3))
    store, nodes = tree
    existing = lock(spec, nodes["A"])
    if kind == "slow":
        existing = replace(existing, fast=False)
    elif kind == "expired":
        existing = replace(existing, expiry_slot=spec.Slot(10))
    elif kind == "unverified_full":
        existing = replace(
            existing, node=replace(nodes["A"], payload_status=spec.PAYLOAD_STATUS_FULL)
        )
    else:
        existing = replace(existing, node=replace(nodes["A"], root=spec.Root(b"\xff" * 32)))
    store.locks = {existing}
    assert (
        spec.compute_fast_lock_expiry(
            spec.get_live_locks(store, spec.get_fg_frame(store)),
            spec.Slot(10),
        )
        == 13
    )


def test_fast_expiry_counts_lock_moved_to_finalized(spec, tree):
    store, _ = tree
    frame = spec.get_fg_frame(store)
    store.locks = {lock(spec, frame.finalized_node, expiry=12)}
    assert (
        spec.compute_fast_lock_expiry(
            spec.get_live_locks(store, frame),
            spec.Slot(10),
        )
        == 14
    )


def test_fast_and_slow_locks_with_same_node_and_expiry(spec, tree, monkeypatch):
    monkeypatch.setattr(spec, "SLOW_LOCK_WINDOW", spec.Slot(4))
    store, nodes = tree
    store.saved_confirmations = dict.fromkeys(range(7, 10), nodes["A"])
    store.locks = {lock(spec, nodes["A"], expiry=12)}
    vote(spec, store, nodes["A"], 0, seat_count=spec.HEAD_VOTE_FAST_LOCK_THRESHOLD)
    spec.update_confirmation(store, spec.Slot(10))
    new = {item for item in store.locks if item.vote_slot == 10}
    assert new == {
        lock(spec, nodes["A"], slot=10, fast=True, expiry=14),
        lock(spec, nodes["A"], slot=10, fast=False, expiry=14),
    }
    assert store.latest_confirmed == nodes["A"]


def test_fast_and_slow_locks_can_have_different_nodes(spec, tree, monkeypatch):
    monkeypatch.setattr(spec, "SLOW_LOCK_WINDOW", spec.Slot(4))
    store, nodes = tree
    store.saved_confirmations = dict.fromkeys(range(7, 10), nodes["P"])
    vote(spec, store, nodes["A"], 0, seat_count=spec.HEAD_VOTE_FAST_LOCK_THRESHOLD)
    spec.update_confirmation(store, spec.Slot(10))
    assert store.locks == {
        lock(spec, nodes["A"], slot=10, fast=True, expiry=12),
        lock(spec, nodes["P"], slot=10, fast=False, expiry=14),
    }


def test_veto_records_candidate_and_locks_shared_ancestor(spec, tree, monkeypatch):
    monkeypatch.setattr(spec, "SLOW_LOCK_WINDOW", spec.Slot(4))
    store, nodes = tree
    store.latest_confirmed = nodes["A"]
    existing = lock(spec, nodes["A"])
    store.locks = {existing}
    store.saved_confirmations = dict.fromkeys(range(7, 10), nodes["B"])
    vote(spec, store, nodes["B"], 0, seat_count=spec.HEAD_VOTE_FAST_LOCK_THRESHOLD)
    spec.update_confirmation(store, spec.Slot(10))
    assert store.saved_confirmations[10] == nodes["B"]
    assert store.latest_confirmed == nodes["A"]
    assert store.locks == {
        existing,
        lock(spec, nodes["P"], slot=10, fast=True, expiry=14),
        lock(spec, nodes["P"], slot=10, fast=False, expiry=14),
    }


@pytest.mark.parametrize("missing", ["absent", "removed"])
def test_missing_candidate_breaks_slow_streak(spec, tree, missing):
    store, nodes = tree
    store.saved_confirmations = dict.fromkeys(range(10, 41), nodes["A"])
    assert (
        spec.compute_slow_lock(
            store,
            finalized_subtree(spec, store),
            spec.get_fg_frame(store).finalized_node,
            spec.Slot(41),
            nodes["A"],
        )
        == nodes["A"]
    )
    if missing == "absent":
        del store.saved_confirmations[10]
    else:
        store.saved_confirmations[10] = replace(nodes["A"], root=spec.Root(b"\xff" * 32))
    assert (
        spec.compute_slow_lock(
            store,
            finalized_subtree(spec, store),
            spec.get_fg_frame(store).finalized_node,
            spec.Slot(41),
            nodes["A"],
        )
        is None
    )


def test_no_candidate_clears_saved_slot(spec, tree):
    store, nodes = tree
    store.saved_confirmations[10] = nodes["A"]
    spec.update_confirmation(store, spec.Slot(10))
    assert 10 not in store.saved_confirmations


def test_expiry_at_slot_start(spec, tree):
    store, nodes = tree
    store.locks = {lock(spec, nodes["A"], expiry=12)}
    frame = spec.get_fg_frame(store)
    boundary = at_slot(spec, 13)
    store.time_ms = boundary - 1
    assert len(spec.get_live_locks(store, frame)) == 1
    store.time_ms = boundary
    assert not spec.get_live_locks(store, frame)
    store.time_ms = boundary + 1
    assert not spec.get_live_locks(store, frame)


def test_live_locks_move_to_viable_ancestor_and_stay_there(spec, tree):
    store, nodes = tree
    original = lock(spec, nodes["A"])
    store.locks = {original}
    full_frame = spec.get_fg_frame(store)
    frame = replace(full_frame, viable_heads={nodes["B"]})
    moved = replace(original, node=nodes["P"])
    assert spec.get_live_locks(store, frame) == {moved}
    assert spec.get_highest_live_lock_node(store, frame) == nodes["P"]
    assert spec.is_compatible(store, moved.node, nodes["B"])
    # Even an empty lock update must store the moved node.
    spec.add_locks(store, frame, set())
    assert spec.get_live_locks(store, full_frame) == {moved}


@pytest.mark.parametrize("justified", ["F", "A"])
def test_fg_viability_at_frontier(spec, tree, justified):
    store, nodes = tree
    store.max_height = spec.Height(2)
    store.justified_checkpoint = spec.HeightCheckpoint(
        height=int(justified == "A"), root=nodes[justified].root
    )
    # A1 is a proper descendant of A at the same height as A.
    for name, height in [("A", 1), ("B", 1), ("A1", 1), ("B1", 2)]:
        store.block_states[nodes[name].root].target_checkpoint.height = spec.Height(height)

    frame = spec.get_fg_frame(store)
    assert spec.get_highest_live_lock_node(store, frame) == frame.finalized_node
    expected_heads = {nodes[name].root for name in ("A", "A1", "B1")}
    if justified == "F":
        expected_heads.add(nodes["B"].root)
    assert {node.root for node in frame.viable_heads} == expected_heads

    # A restricted walk cannot use a frontier block outside its domain to make B viable.
    restricted = [node for node in frame.tree if node.root != nodes["B1"].root]
    viable = spec.get_viable_subtree(store, frame, restricted)
    assert nodes["P"] in viable
    assert (nodes["B"] in viable) == (justified == "F")

    # With only A's branch at the frontier, finality's guard uses the same rule.
    store.block_states[nodes["A1"].root].target_checkpoint.height = spec.Height(2)
    store.block_states[nodes["B1"].root].target_checkpoint.height = spec.Height(1)
    assert spec.has_viable_descendant(store, nodes["B"].root) == (justified == "F")
    assert spec.get_highest_live_lock_node(store, spec.get_fg_frame(store)) == frame.finalized_node


@pytest.mark.parametrize("branch", ["A", "B"])
def test_highest_live_lock_matches_chain_veto_and_anchor(spec, tree, branch):
    store, nodes = tree
    pending = replace(nodes[branch], payload_status=spec.PAYLOAD_STATUS_PENDING)
    store.locks = {lock(spec, nodes["P"], vote_slot, fast=False) for vote_slot in (7, 8)} | {
        lock(spec, pending, 9),
        lock(spec, nodes[branch], 10),
    }
    frame = spec.get_fg_frame(store)
    live_locks = spec.get_live_locks(store, frame)
    highest = spec.get_highest_live_lock_node(store, frame)
    assert highest == nodes[branch]
    for node in frame.tree:
        old_veto = any(not spec.is_compatible(store, item.node, node) for item in live_locks)
        assert (not spec.is_compatible(store, highest, node)) == old_veto


def test_unlock_at_threshold_moves_to_common_ancestor_preserving_fields(spec, tree):
    store, nodes = tree
    original = lock(spec, nodes["A"], fast=False)
    store.locks = {original}
    for validator in range(spec.HEAD_VOTE_UNLOCK_THRESHOLD):
        vote(spec, store, nodes["B"], validator)
    spec.unlock(
        store,
        spec.get_fg_frame(store),
        spec.Slot(10),
        *spec.get_head_votes_by_cutoff(
            store, spec.Slot(10), spec.INFINITE_TIME_MS, spec.INFINITE_TIME_MS
        ),
    )
    assert store.locks == {replace(original, node=nodes["P"])}


def test_unlock_below_threshold_keeps_lock(spec, tree):
    store, nodes = tree
    original = lock(spec, nodes["A"])
    store.locks = {original}
    for validator in range(spec.HEAD_VOTE_UNLOCK_THRESHOLD - 1):
        vote(spec, store, nodes["B"], validator)
    spec.unlock(
        store,
        spec.get_fg_frame(store),
        spec.Slot(10),
        *spec.get_head_votes_by_cutoff(
            store, spec.Slot(10), spec.INFINITE_TIME_MS, spec.INFINITE_TIME_MS
        ),
    )
    assert store.locks == {original}


@pytest.mark.parametrize("lock_slot", [10, 11])
def test_unlock_does_not_move_same_or_newer_slot_lock(spec, tree, lock_slot):
    store, nodes = tree
    original = lock(spec, nodes["A"], slot=lock_slot)
    store.locks = {original}
    vote(spec, store, nodes["B"], 0, seat_count=spec.HEAD_VOTE_UNLOCK_THRESHOLD)
    spec.unlock(
        store,
        spec.get_fg_frame(store),
        spec.Slot(10),
        *spec.get_head_votes_by_cutoff(
            store, spec.Slot(10), spec.INFINITE_TIME_MS, spec.INFINITE_TIME_MS
        ),
    )
    assert store.locks == {original}


def test_election_after_the_cutoff_keeps_the_new_lock(spec, tree):
    store, nodes = tree
    name_slot_11_proposers(spec, store, nodes)
    store.time_ms = at_slot(spec, 11) + spec.get_support_cutoff_ms()
    # Slot 10 on time: 157 honest and 170 faulty seats for B, 107 honest for A,
    # 434 seats in all. B has 327 non-equivocating seats, a fast lock.
    vote(spec, store, nodes["B"], 0, seat_count=157)
    vote(spec, store, nodes["B"], 1, seat_count=170)
    vote(spec, store, nodes["A"], 2, seat_count=107)
    spec.update_confirmation(store, spec.Slot(10))
    assert {(held.node.root, held.vote_slot) for held in store.locks} == {(nodes["B"].root, 10)}
    assert spec.get_elected_proposer_index(store, spec.Slot(11)) == 2
    # After the cutoff the faulty seats also vote for A, and 60 honest seats for A
    # arrive late: 337 seats oppose B, and A outweighs B from the finalized node
    late = store.time_ms + 1
    store.time_ms = late
    vote(spec, store, nodes["A"], 1, received=late, seat_count=170)
    vote(spec, store, nodes["A"], 3, received=late, seat_count=60)
    # The election, like the walk of get_head, still starts from the lock on B
    assert spec.get_elected_proposer_index(store, spec.Slot(11)) == 2
    assert spec.is_ancestor(store, spec.get_head(store), nodes["B"])


def test_unlock_equivocators_count_without_resolved_votes(spec, tree):
    store, nodes = tree
    original = lock(spec, nodes["A"])
    store.locks = {original}
    unknown_a = replace(nodes["A"], root=spec.Root(b"\xfe" * 32))
    unknown_b = replace(nodes["B"], root=spec.Root(b"\xff" * 32))
    for validator in range(spec.HEAD_VOTE_UNLOCK_THRESHOLD):
        vote(spec, store, unknown_a, validator)
        vote(spec, store, unknown_b, validator)
    spec.unlock(
        store,
        spec.get_fg_frame(store),
        spec.Slot(10),
        *spec.get_head_votes_by_cutoff(
            store, spec.Slot(10), spec.INFINITE_TIME_MS, spec.INFINITE_TIME_MS
        ),
    )
    # Equivocating seats at the threshold oppose every ancestor, including F.
    assert store.locks == {replace(original, node=spec.get_fg_frame(store).finalized_node)}


def test_unlock_equivocator_not_counted_twice(spec, tree):
    store, nodes = tree
    original = lock(spec, nodes["A"])
    store.locks = {original}
    # Counting the equivocator twice would reach the unlock threshold.
    vote(spec, store, nodes["A"], 0)
    vote(spec, store, nodes["B"], 0)
    for validator in range(1, spec.HEAD_VOTE_UNLOCK_THRESHOLD - 1):
        vote(spec, store, nodes["B"], validator)
    spec.unlock(
        store,
        spec.get_fg_frame(store),
        spec.Slot(10),
        *spec.get_head_votes_by_cutoff(
            store, spec.Slot(10), spec.INFINITE_TIME_MS, spec.INFINITE_TIME_MS
        ),
    )
    assert store.locks == {original}


def test_unlock_counts_duplicate_committee_seats(spec, tree):
    store, nodes = tree
    original = lock(spec, nodes["A"])
    store.locks = {original}
    vote(spec, store, nodes["B"], 0, seat_count=spec.HEAD_VOTE_UNLOCK_THRESHOLD)
    spec.unlock(
        store,
        spec.get_fg_frame(store),
        spec.Slot(10),
        *spec.get_head_votes_by_cutoff(
            store, spec.Slot(10), spec.INFINITE_TIME_MS, spec.INFINITE_TIME_MS
        ),
    )
    assert store.locks == {replace(original, node=nodes["P"])}


def test_unlock_full_empty_conflict_moves_to_pending(spec, tree):
    store, nodes = tree
    original = lock(spec, nodes["A"])
    store.locks = {original}
    store.payloads[nodes["A"].root] = spec.ExecutionPayloadEnvelope()
    store.payload_receipt_times[nodes["A"].root] = spec.Uint64(0)
    full = replace(nodes["A"], payload_status=spec.PAYLOAD_STATUS_FULL)
    vote(spec, store, full, 0, seat_count=spec.HEAD_VOTE_UNLOCK_THRESHOLD)
    spec.unlock(
        store,
        spec.get_fg_frame(store),
        spec.Slot(10),
        *spec.get_head_votes_by_cutoff(
            store, spec.Slot(10), spec.INFINITE_TIME_MS, spec.INFINITE_TIME_MS
        ),
    )
    pending = replace(nodes["A"], payload_status=spec.PAYLOAD_STATUS_PENDING)
    assert store.locks == {replace(original, node=pending)}


def test_unlock_removes_expired_locks(spec, tree):
    store, nodes = tree
    store.locks = {lock(spec, nodes["A"], expiry=10)}
    spec.unlock(
        store,
        spec.get_fg_frame(store),
        spec.Slot(10),
        *spec.get_head_votes_by_cutoff(
            store, spec.Slot(10), spec.INFINITE_TIME_MS, spec.INFINITE_TIME_MS
        ),
    )
    assert not store.locks


def test_confirmation_tick_uses_current_time_for_lock_expiry(spec, tree):
    store, nodes = tree
    store.latest_confirmed = nodes["A"]
    store.locks = {lock(spec, nodes["A"], slot=8, expiry=10)}
    store.time_ms = at_slot(spec, 11) - 1
    vote(spec, store, nodes["B"], 0, seat_count=spec.HEAD_VOTE_FAST_LOCK_THRESHOLD)
    tick_time = at_slot(spec, 11) + spec.get_support_cutoff_ms()
    spec.on_tick(store, tick_time)
    assert store.time_ms == tick_time
    assert store.latest_confirmed == nodes["B"]
    assert store.locks == {lock(spec, nodes["B"], slot=10, expiry=12)}


def test_equivocators_do_not_supply_fast_lock_support(spec, tree):
    store, nodes = tree
    vote(spec, store, nodes["A"], 0)
    vote(spec, store, nodes["B"], 0)
    for validator in range(1, spec.HEAD_VOTE_FAST_LOCK_THRESHOLD):
        vote(spec, store, nodes["A"], validator)
    spec.update_confirmation(store, spec.Slot(10))
    # The clean votes suffice for relative confirmation but not a fast lock.
    assert store.latest_confirmed == nodes["A"]
    assert not store.locks


def seats_by_dynasty(spec, monkeypatch, table):
    # Validators in ``table`` have the given seat count in each dynasty
    compute_count = spec.compute_ac_seat_count

    def seat_count(snapshots, dynasty, slot, validator_index, secret):
        if int(validator_index) in table:
            return spec.Uint64(table[int(validator_index)][int(dynasty)])
        return compute_count(snapshots, dynasty, slot, validator_index, secret)

    monkeypatch.setattr(spec, "compute_ac_seat_count", seat_count)


def test_confirmation_needs_a_majority_under_the_neighbouring_dynasty(spec, tree, monkeypatch):
    store, nodes = tree
    # The store counts slot 10 under dynasty 0. A node one dynasty ahead counts
    # validator 0 with one seat instead of three.
    seats_by_dynasty(spec, monkeypatch, {0: [3, 1, 1], 1: [2, 2, 2]})
    vote(spec, store, nodes["A"], 0)
    vote(spec, store, nodes["B"], 1)
    votes, support = spec.get_head_votes_by_cutoff(
        store, spec.Slot(10), spec.INFINITE_TIME_MS, spec.INFINITE_TIME_MS
    )
    tree = finalized_subtree(spec, store)
    assert spec.get_ac_confirmation_dynasties(store, spec.Slot(10)) == [0, 1]
    # A wins 3:2 under dynasty 0 but loses 1:2 under dynasty 1, so only their
    # common ancestor is confirmed
    confirmed = spec.get_confirmed_head(store, tree, votes, support, spec.Slot(10))
    assert confirmed.root == nodes["P"].root


@pytest.mark.parametrize("raised_late", [False, True])
def test_no_confirmation_when_the_dynasty_rose_during_the_slot(spec, tree, raised_late):
    store, nodes = tree
    vote(spec, store, nodes["A"], 0, seat_count=3)
    # A block of a higher dynasty, received before slot 10 or during it
    store.block_states[nodes["A1"].root].dynasty = spec.Dynasty(1)
    early = -int(spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY) - 1
    store.block_receipt_times[nodes["A1"].root] = at_slot(spec, 10) + (1 if raised_late else early)
    spec.update_confirmation(store, spec.Slot(10))
    if raised_late:
        # Votes seated only under the new neighbour may have been dropped
        assert spec.Slot(10) not in store.saved_confirmations
        assert store.latest_confirmed.root == nodes["F"].root
    else:
        assert store.latest_confirmed.root == nodes["A"].root


def test_confirmation_after_an_on_time_dynasty_switch(spec, tree):
    store, nodes = tree
    vote(spec, store, nodes["A"], 0, seat_count=3)
    # The block that enters dynasty 1 arrives during slot 10, before the
    # dynasty starts at slot 18, so slot 10 is still counted under dynasty 0
    state = store.block_states[nodes["A1"].root]
    state.dynasty = spec.Dynasty(1)
    state.dynasty_start_slot = spec.Slot(18)
    store.block_receipt_times[nodes["A1"].root] = at_slot(spec, 10) + 1
    spec.update_confirmation(store, spec.Slot(10))
    assert store.latest_confirmed.root == nodes["A"].root


def test_confirmation_needs_a_majority_under_the_lower_neighbour(spec, tree, monkeypatch):
    store, nodes = tree
    # The store counts slot 10 under dynasty 1, so it also counts under 0 and 2
    for state in store.block_states.values():
        state.dynasty = spec.Dynasty(1)
    seats_by_dynasty(spec, monkeypatch, {0: [1, 3, 3], 1: [2, 2, 2]})
    vote(spec, store, nodes["A"], 0)
    vote(spec, store, nodes["B"], 1)
    votes, support = spec.get_head_votes_by_cutoff(
        store, spec.Slot(10), spec.INFINITE_TIME_MS, spec.INFINITE_TIME_MS
    )
    assert spec.get_ac_confirmation_dynasties(store, spec.Slot(10)) == [0, 1, 2]
    # A wins 3:2 under dynasties 1 and 2 but loses 1:2 under dynasty 0
    confirmed = spec.get_confirmed_head(
        store, finalized_subtree(spec, store), votes, support, spec.Slot(10)
    )
    assert confirmed.root == nodes["P"].root


def test_fast_lock_needs_the_threshold_under_the_neighbouring_dynasty(spec, tree, monkeypatch):
    store, nodes = tree
    threshold = int(spec.HEAD_VOTE_FAST_LOCK_THRESHOLD)
    seats_by_dynasty(spec, monkeypatch, {0: [threshold, threshold - 1, threshold - 1]})
    vote(spec, store, nodes["A"], 0)
    spec.update_confirmation(store, spec.Slot(10))
    assert store.latest_confirmed.root == nodes["A"].root
    assert not store.locks
    # With the threshold in both dynasties the fast lock is created
    seats_by_dynasty(spec, monkeypatch, {0: [threshold] * 3})
    spec.update_confirmation(store, spec.Slot(10))
    assert {held.node.root for held in store.locks} == {nodes["A"].root}


@pytest.mark.parametrize(
    ("non_equivocating_seats", "expected"), [(5, None), (6, "A1"), (0, "finalized")]
)
def test_confirmed_head_matches_majority_walk(spec, tree, non_equivocating_seats, expected):
    store, nodes = tree
    if expected == "finalized":
        store.finalized_checkpoint = spec.HeightCheckpoint(height=0, root=nodes["A1"].root)
        store.justified_checkpoint = store.finalized_checkpoint.copy()
    finalized = spec.get_fg_frame(store).finalized_node
    subtree = finalized_subtree(spec, store)
    if expected == "finalized":
        slot = store.blocks[finalized.root].slot
        vote(spec, store, finalized, 0, slot=slot)
    else:
        slot = spec.Slot(10)
        vote(spec, store, nodes["A1"], 0, seat_count=non_equivocating_seats)
        vote(spec, store, nodes["A1"], 1, seat_count=4)
        vote(spec, store, nodes["B1"], 1, seat_count=4)
        vote(spec, store, nodes["B1"], 2, seat_count=1)
    votes, support = spec.get_head_votes_by_cutoff(
        store, slot, spec.INFINITE_TIME_MS, spec.INFINITE_TIME_MS
    )
    support = {v for v in support if v.supported_node != nodes["B1"]}
    equivocators = spec.get_equivocating_pubkeys(votes)
    total = spec.count_head_vote_seats(store, votes, slot)

    def clean_support(node):
        return {v for v in support if spec.is_ancestor(store, v.supported_node, node)}

    def score(node):
        return spec.count_head_vote_seats(
            store, {v for v in clean_support(node) if v.pubkey not in equivocators}, slot
        )

    def has_majority(node):
        return 2 * score(node) > total

    # The old confirmation walk: follow the highest-scoring majority child
    old_head = finalized
    while True:
        children = [
            child
            for child in spec.get_node_children(store, old_head)
            if child in subtree and has_majority(child)
        ]
        if len(children) == 0:
            break
        old_head = max(
            children,
            key=lambda child: (
                score(child),
                child.root,
                spec.get_payload_status_tiebreaker(store, child, None, spec.INFINITE_TIME_MS),
            ),
        )
    old_head = old_head if has_majority(old_head) else None
    expected_head = finalized if expected == "finalized" else nodes.get(expected)
    assert (
        spec.get_confirmed_head(store, subtree, votes, support, slot) == old_head == expected_head
    )

    equivocations = {v for v in votes if v.pubkey in equivocators}
    for node in subtree:
        old_score = spec.count_head_vote_seats(store, equivocations | clean_support(node), slot)
        assert spec.compute_head_walk_score(store, votes, support, slot, node) == old_score


@pytest.mark.parametrize(
    ("confirmed_name", "head_name", "expected_name"),
    [("A1", "A", "A"), ("A", "A1", "A"), ("A1", "B1", "P")],
)
def test_confirmed_tip_common_ancestor(spec, tree, confirmed_name, head_name, expected_name):
    store, nodes = tree
    store.latest_confirmed = nodes[confirmed_name]
    vote(spec, store, nodes[head_name], 0, slot=11)
    assert spec.get_head(store) == nodes[head_name]
    assert spec.get_confirmed_node(store) == nodes[expected_name]
    assert store.latest_confirmed == nodes[confirmed_name]


@pytest.mark.parametrize(
    ("confirmed_status", "head_status"),
    [("FULL", "EMPTY"), ("EMPTY", "FULL"), ("PENDING", "FULL")],
)
def test_confirmed_tip_payload_status(spec, tree, confirmed_status, head_status):
    store, nodes = tree
    store.payloads[nodes["A"].root] = spec.ExecutionPayloadEnvelope()
    store.payload_receipt_times[nodes["A"].root] = spec.Uint64(0)
    store.latest_confirmed = replace(
        nodes["A"], payload_status=getattr(spec, f"PAYLOAD_STATUS_{confirmed_status}")
    )
    head = replace(nodes["A"], payload_status=getattr(spec, f"PAYLOAD_STATUS_{head_status}"))
    vote(spec, store, head, 0, slot=11)
    assert spec.get_head(store) == head
    assert spec.get_confirmed_node(store) == replace(
        nodes["A"], payload_status=spec.PAYLOAD_STATUS_PENDING
    )


def test_confirmed_tip_outside_frame(spec, tree):
    store, nodes = tree
    store.latest_confirmed = replace(nodes["A"], root=spec.Root(b"\xff" * 32))
    vote(spec, store, nodes["B1"], 0, slot=11)
    assert spec.get_head(store) == nodes["B1"]
    assert spec.get_confirmed_node(store) == spec.get_fg_frame(store).finalized_node


@pytest.mark.parametrize("receipt_offset", [-1, 0, 1])
@pytest.mark.parametrize("with_payload", [False, True])
def test_ac_vote_head_viable_tree_fallback(spec, tree, receipt_offset, with_payload):
    store, nodes = tree
    store.time_ms = at_slot(spec, 11) + spec.get_head_vote_due_ms()
    freeze = at_slot(spec, 10) + spec.get_view_freeze_ms()
    store.max_height = spec.Height(2)
    # Only the two leaves pass the height floor.
    for name in ["A1", "B1"]:
        store.block_states[nodes[name].root].target_checkpoint.height = spec.Height(2)
    store.block_receipt_times[nodes["A1"].root] = freeze + receipt_offset
    store.block_receipt_times[nodes["B1"].root] = freeze
    if with_payload:
        for name in ["A1", "B1"]:
            store.payloads[nodes[name].root] = spec.ExecutionPayloadEnvelope()
            store.payload_receipt_times[nodes[name].root] = spec.Uint64(0)

    frame = spec.get_fg_frame(store)
    restricted = spec.get_voter_subtree(
        store, spec.get_subtree(store, frame.finalized_node), spec.Slot(11)
    )
    # The restricted tree is nonempty even when none of its nodes is viable.
    assert restricted
    assert bool(spec.get_viable_subtree(store, frame, restricted)) == (receipt_offset < 0)
    # Both leaves follow a parent block that is not a viable head, so without votes
    # a held payload wins the tie with the empty node
    expected = nodes["A1"] if receipt_offset < 0 else nodes["B1"]
    if with_payload:
        expected = replace(expected, payload_status=spec.PAYLOAD_STATUS_FULL)
    assert spec.get_ac_vote_head(store) == expected


def test_full_node_after_non_viable_parent_needs_no_majority(spec, tree):
    store, nodes = tree
    # A1 is a viable head whose parent block A is not
    store.max_height = spec.Height(2)
    store.block_states[nodes["A1"].root].target_checkpoint.height = spec.Height(2)
    store.payloads[nodes["A1"].root] = spec.ExecutionPayloadEnvelope()
    store.payload_receipt_times[nodes["A1"].root] = spec.Uint64(0)
    pending = replace(nodes["A1"], payload_status=spec.PAYLOAD_STATUS_PENDING)
    full = replace(nodes["A1"], payload_status=spec.PAYLOAD_STATUS_FULL)
    store.locks = {lock(spec, pending)}
    frame = spec.get_fg_frame(store)
    assert replace(nodes["A"], payload_status=spec.PAYLOAD_STATUS_PENDING) not in frame.viable_heads
    assert full in frame.viable_heads
    # The block is two or more slots old and nobody voted, yet full is eligible
    slot = spec.Slot(10)
    assert spec.is_eligible_for_head_walk(store, frame, set(), set(), slot, full)
    # Full and empty tie at zero, and the payload-status tiebreak takes full
    viable_tree = spec.get_viable_subtree(store, frame, frame.tree)
    assert (
        spec.get_head_in_tree(
            store, frame, viable_tree, set(), set(), slot, None, spec.INFINITE_TIME_MS
        )
        == full
    )


@pytest.mark.parametrize("full_voters", [2, 3])
def test_older_split_votes_for_proposal_on_empty(spec, tree, full_voters):
    store, nodes = tree
    # P (slot 1) has a held payload and a viable parent. B (slot 3) is an honest
    # proposal on P's empty node, the head presented after the slot-2 votes.
    store.payloads[nodes["P"].root] = spec.ExecutionPayloadEnvelope()
    store.payload_receipt_times[nodes["P"].root] = spec.Uint64(0)
    # The synthetic states sit at slot 11. This test votes in slot 3, so the
    # proposer of slot 3 is read from states that precede it.
    for state in store.block_states.values():
        state.slot = spec.Slot(2)
    p_full = replace(nodes["P"], payload_status=spec.PAYLOAD_STATUS_FULL)
    p_empty = replace(nodes["P"], payload_status=spec.PAYLOAD_STATUS_EMPTY)
    for validator in range(4):
        vote(spec, store, p_full if validator < full_voters else p_empty, validator, slot=2)
    store.time_ms = at_slot(spec, 3) + spec.get_head_vote_due_ms()
    frame = spec.get_fg_frame(store)
    votes, support = spec.get_head_votes_by_cutoff(
        store, spec.Slot(2), spec.INFINITE_TIME_MS, spec.INFINITE_TIME_MS
    )
    full_eligible = spec.is_eligible_for_head_walk(
        store, frame, votes, support, spec.Slot(2), p_full
    )
    assert full_eligible == (full_voters == 3)
    assert spec.is_eligible_for_head_walk(store, frame, votes, support, spec.Slot(2), p_empty)
    if full_voters == 3:
        # A majority for full wins over the empty node and its proposal
        assert spec.get_ac_vote_head(store) == p_full
    else:
        # A split takes the empty node, so the proposal on it gets the vote
        b_pending = replace(nodes["B"], payload_status=spec.PAYLOAD_STATUS_PENDING)
        assert spec.get_ac_vote_head(store) == b_pending


def test_ac_vote_head_keeps_payload_restriction(spec, tree):
    store, nodes = tree
    store.time_ms = at_slot(spec, 11) + spec.get_head_vote_due_ms()
    freeze = at_slot(spec, 10) + spec.get_view_freeze_ms()
    store.max_height = spec.Height(2)
    store.block_states[nodes["A1"].root].target_checkpoint.height = spec.Height(2)
    store.payloads[nodes["A1"].root] = spec.ExecutionPayloadEnvelope()
    store.payload_receipt_times[nodes["A1"].root] = freeze
    full = replace(nodes["A1"], payload_status=spec.PAYLOAD_STATUS_FULL)
    frame = spec.get_fg_frame(store)
    restricted = spec.get_voter_subtree(
        store, spec.get_subtree(store, frame.finalized_node), spec.Slot(11)
    )
    assert full in frame.viable_heads
    assert full not in restricted
    assert nodes["A1"] in spec.get_viable_subtree(store, frame, restricted)
    assert spec.get_ac_vote_head(store) == nodes["A1"]


@pytest.mark.parametrize("late", [False, True])
def test_proposal_unlock_does_not_change_vote_locks(spec, tree, late):
    store, nodes = tree
    original = lock(spec, nodes["A"])
    store.locks = {original}
    received = at_slot(spec, 10) + spec.get_view_freeze_ms() if late else None
    for validator in range(spec.HEAD_VOTE_UNLOCK_THRESHOLD):
        vote(spec, store, nodes["B"], validator, received=received)
    store.time_ms = at_slot(spec, 11)
    non_proposer = replace(store)

    head, _, _ = spec.get_ac_proposal(store)
    assert head == nodes["B"]
    assert store.locks == non_proposer.locks == {original}

    for voter in (store, non_proposer):
        spec.on_tick(voter, voter.time_ms + spec.get_head_vote_due_ms())
        assert spec.get_ac_vote_head(voter) == nodes["A" if late else "B"]
        assert voter.locks == {original if late else replace(original, node=nodes["P"])}


def test_proposal_declaration_cap_prioritizes_voters_with_seats(spec, tree):
    store, nodes = tree
    store.time_ms = at_slot(spec, 11)
    limit = 4 * spec.HEAD_VOTE_COMMITTEE_SIZE
    unresolved = spec.ForkChoiceNode(root=nodes["B"].root, payload_status=spec.PAYLOAD_STATUS_FULL)
    for index in range(limit):
        vote(spec, store, nodes["A"], index, seat_count=0)
    vote(spec, store, unresolved, limit, seat_count=5)
    vote(spec, store, nodes["B1"], limit, seat_count=5)
    vote(spec, store, nodes["B1"], limit + 1, seat_count=3)

    head, declarations, bits = spec.get_ac_proposal(store)

    assert head == nodes["B1"]
    assert len(declarations) == len(bits) == limit
    assert [item.validator_index for item in declarations] == [
        limit,
        limit,
        limit + 1,
        *range(limit - 3),
    ]
    assert [item.beacon_block_root for item in declarations[:2]] == [unresolved.root, head.root]
    assert not bits[0]
    assert all(bits[1:])


def receive_dynasty_block(spec, store, nodes, late):
    """
    Put every state at dynasty 1, except the state of A1 at dynasty 2, which has
    started. The store receives A1 at the view freeze of slot 10 if ``late``,
    and just before it otherwise.
    """
    for state in store.block_states.values():
        state.dynasty = spec.Dynasty(1)
    store.block_states[nodes["A1"].root].dynasty = spec.Dynasty(2)
    view_freeze_ms = at_slot(spec, 10) + spec.get_view_freeze_ms()
    store.block_receipt_times[nodes["A1"].root] = view_freeze_ms if late else view_freeze_ms - 1


@pytest.mark.parametrize(
    ("seated_dynasty", "late", "reaches_proposal"),
    [
        # The blocks held now give slot 10 dynasty 2
        (2, True, True),
        # The second walk reads the blocks received before the view freeze of
        # slot 10, which give it dynasty 1
        (1, True, True),
        # A block received before that freeze was also held by the proposer, so
        # there is no second walk
        (1, False, False),
        (0, True, False),
    ],
)
def test_voter_tries_blocks_held_at_view_freeze_for_proposal(
    spec, tree, monkeypatch, seated_dynasty, late, reaches_proposal
):
    store, nodes = tree
    receive_dynasty_block(spec, store, nodes, late)
    assert spec.get_ac_snapshots_and_dynasty(store, spec.Slot(10))[1] == 2
    earlier_store = replace(store, dynasty_cutoff_ms=at_slot(spec, 10) + spec.get_view_freeze_ms())
    earlier_dynasty = spec.get_ac_snapshots_and_dynasty(earlier_store, spec.Slot(10))[1]
    assert earlier_dynasty == (1 if late else 2)

    def seat_count(snapshots, dynasty, slot, validator_index, secret):
        return spec.Uint64(1 if dynasty == seated_dynasty else 0)

    monkeypatch.setattr(spec, "compute_ac_seat_count", seat_count)
    propose_votes(spec, store, nodes, [(nodes["B"], [0], True)])
    store.time_ms = at_slot(spec, 11)
    expected = replace(nodes["B1"], payload_status=spec.PAYLOAD_STATUS_PENDING)
    assert spec.get_ac_vote_head(store) == (expected if reaches_proposal else None)
    # The store itself keeps reading every block it holds
    assert store.dynasty_cutoff_ms is None


@pytest.mark.parametrize("seated_dynasty", [1, 2])
def test_voter_keeps_locks_of_walk_it_votes_with(spec, tree, monkeypatch, seated_dynasty):
    store, nodes = tree
    receive_dynasty_block(spec, store, nodes, late=True)

    def seat_count(snapshots, dynasty, slot, validator_index, secret):
        return spec.Uint64(1 if dynasty == seated_dynasty else 0)

    monkeypatch.setattr(spec, "compute_ac_seat_count", seat_count)
    voters = list(range(spec.HEAD_VOTE_UNLOCK_THRESHOLD))
    if seated_dynasty == 1:
        # Only the walk under the blocks held at the view freeze unlocks A and
        # reaches the proposal B1
        original = lock(spec, nodes["A"])
        store.locks = {original}
        propose_votes(spec, store, nodes, [(nodes["B"], voters, True)])
        store.time_ms = at_slot(spec, 11)
        assert spec.get_ac_vote_head(store) == replace(
            nodes["B1"], payload_status=spec.PAYLOAD_STATUS_PENDING
        )
        assert store.locks == {replace(original, node=nodes["P"])}
    else:
        # Both walks miss the proposal B1, so the deadline vote uses the blocks held now
        propose_votes(spec, store, nodes, [(nodes["A"], voters, True)])
        store.time_ms = at_slot(spec, 11)
        assert spec.get_ac_vote_head(store) is None
        store.time_ms += spec.get_head_vote_due_ms()
        assert spec.get_ac_vote_head(store) == nodes["A"]


def test_walk_off_proposal_waits_without_unlocking(spec, tree):
    store, nodes = tree
    original = lock(spec, nodes["A"])
    store.locks = {original}
    # The only proposal builds on A, but the votes support B
    store.blocks[nodes["A1"].root].slot = spec.Slot(11)
    for index in range(spec.HEAD_VOTE_UNLOCK_THRESHOLD):
        vote(spec, store, nodes["B"], index)
    store.time_ms = at_slot(spec, 11)
    assert spec.get_ac_vote_head(store) is None
    assert store.locks == {original}
    store.time_ms += spec.get_head_vote_due_ms()
    assert spec.get_ac_vote_head(store) == nodes["B"]
    assert store.locks == {replace(original, node=nodes["P"])}


@pytest.mark.parametrize("at_deadline", [False, True])
def test_voter_unlock_uses_proposer_support_once(spec, tree, at_deadline):
    store, nodes = tree
    original = lock(spec, nodes["A"])
    store.locks = {original}
    proposal = store.blocks[nodes["B1"].root]
    proposal.slot = spec.Slot(11)
    indices = list(range(spec.HEAD_VOTE_UNLOCK_THRESHOLD))
    propose_votes(spec, store, nodes, [(nodes["B"], indices, True)])
    store.time_ms = at_slot(spec, 11)
    if at_deadline:
        # The last seat holds only B. Counting its unheld declaration for A
        # would mark it as equivocating; dropping the whole proposal would
        # also lose the support needed to reach the unlock threshold.
        proposal.body.head_vote_declarations.append(
            spec.HeadVoteDeclaration(
                validator_index=indices[-1],
                beacon_block_root=nodes["A"].root,
                payload_status=nodes["A"].payload_status,
            )
        )
        proposal.body.head_vote_support_bits.append(True)
        store.time_ms += spec.get_head_vote_due_ms()
        cast, support = spec.get_merged_head_votes(
            store, finalized_subtree(spec, store), spec.Slot(11)
        )
        assert cast == support
        assert {v.supported_node for v in cast} == {nodes["B"]}
    head = spec.get_ac_vote_head(store)
    assert head == replace(nodes["B1"], payload_status=spec.PAYLOAD_STATUS_PENDING)
    assert store.locks == {replace(original, node=nodes["P"])}
    # Subsequent evidence cannot change this slot's prepared vote or unlock again.
    proposal.body.head_vote_declarations[0].beacon_block_root = nodes["A"].root
    assert spec.get_ac_vote_head(store) == head
    assert store.locks == {replace(original, node=nodes["P"])}


def propose_votes(spec, store, nodes, votes):
    proposal = store.blocks[nodes["B1"].root]
    proposal.slot = spec.Slot(11)
    for node, voters, supported in votes:
        for voter in voters:
            proposal.body.head_vote_declarations.append(
                spec.HeadVoteDeclaration(
                    validator_index=voter,
                    beacon_block_root=node.root,
                    payload_status=node.payload_status,
                )
            )
            proposal.body.head_vote_support_bits.append(supported)
            vote(spec, store, node, voter, received=at_slot(spec, 11))


def merged_voters(spec, view):
    votes, support = view
    return {int.from_bytes(v.pubkey, "little") for v in votes}, {
        int.from_bytes(v.pubkey, "little") for v in support
    }


def test_proposer_support_needs_known_verified_head(spec, tree):
    store, nodes = tree
    unknown = spec.ForkChoiceNode(
        root=spec.Root(b"\x99" * 32), payload_status=spec.PAYLOAD_STATUS_EMPTY
    )
    full = replace(nodes["A"], payload_status=spec.PAYLOAD_STATUS_FULL)
    propose_votes(
        spec,
        store,
        nodes,
        [(unknown, [0, 1], True), (full, [2, 3], True), (nodes["B"], [4, 5], True)],
    )
    view = spec.get_merged_head_votes(store, finalized_subtree(spec, store), spec.Slot(11))
    assert merged_voters(spec, view) == ({0, 1, 2, 3, 4, 5}, {4, 5})
    # Verifying the payload lets the proposer's support count for the full vote
    store.payloads[nodes["A"].root] = spec.ExecutionPayloadEnvelope()
    view = spec.get_merged_head_votes(store, finalized_subtree(spec, store), spec.Slot(11))
    assert merged_voters(spec, view) == ({0, 1, 2, 3, 4, 5}, {2, 3, 4, 5})


def test_declarations_keep_individual_support_bits(spec, tree):
    store, nodes = tree
    propose_votes(
        spec, store, nodes, [(nodes["B"], [0, 1, 2], True), (nodes["B"], [3, 4, 5], False)]
    )
    view = spec.get_merged_head_votes(store, finalized_subtree(spec, store), spec.Slot(11))
    assert merged_voters(spec, view) == ({0, 1, 2, 3, 4, 5}, {0, 1, 2})


def test_declaration_from_equivocation_matches_proposer_support(spec, tree):
    store, nodes = tree
    store.time_ms = at_slot(spec, 11)
    propose_votes(spec, store, nodes, [(nodes["B"], [0], True)])
    subtree = finalized_subtree(spec, store)
    proposer_view = spec.get_merged_head_votes(store, subtree, spec.Slot(11))
    store.head_votes.clear()
    store.head_vote_receipt_times.clear()
    freeze = at_slot(spec, 10) + spec.get_view_freeze_ms()
    vote(spec, store, nodes["P"], 0, received=freeze)
    assert spec.get_ac_vote_head(store) is None
    vote(spec, store, nodes["A"], 0, received=freeze)
    held = {slot: list(votes) for slot, votes in store.head_votes.items()}
    receipts = dict(store.head_vote_receipt_times)
    assert spec.get_ac_vote_head(store) is not None
    merged, support = spec.get_merged_head_votes(store, subtree, spec.Slot(11))
    assert (merged, support) == proposer_view
    assert not spec.get_equivocating_pubkeys(merged)
    assert {v.supported_node for v in support} == {nodes["B"]}
    assert spec.compute_head_walk_score(store, merged, support, spec.Slot(10), nodes["B"]) == 1
    assert spec.compute_head_walk_score(store, merged, support, spec.Slot(10), nodes["A"]) == 0
    assert store.head_votes == held
    assert store.head_vote_receipt_times == receipts
    assert not store.pending_head_votes
    _, declarations, bits = spec.get_ac_proposal(store)
    assert [d.beacon_block_root for d in declarations] == [nodes["P"].root, nodes["A"].root]
    assert [bool(bit) for bit in bits] == [True, True]


def test_support_from_equivocation_waits_for_payload(spec, tree):
    store, nodes = tree
    store.time_ms = at_slot(spec, 11)
    full = replace(nodes["B"], payload_status=spec.PAYLOAD_STATUS_FULL)
    propose_votes(spec, store, nodes, [(full, [0], True)])
    store.head_votes.clear()
    store.head_vote_receipt_times.clear()
    # Received after the view freeze, so only the declaration adds a vote
    vote(spec, store, nodes["P"], 0, received=at_slot(spec, 11))
    vote(spec, store, nodes["A"], 0, received=at_slot(spec, 11))
    subtree = finalized_subtree(spec, store)
    votes, support = spec.get_merged_head_votes(store, subtree, spec.Slot(11))
    assert {v.supported_node for v in votes} == {full}
    assert not support
    assert spec.get_ac_vote_head(store) is None

    store.payloads[full.root] = spec.ExecutionPayloadEnvelope()
    store.payload_receipt_times[full.root] = store.time_ms
    subtree = finalized_subtree(spec, store)
    _, support = spec.get_merged_head_votes(store, subtree, spec.Slot(11))
    assert {v.supported_node for v in support} == {full}


@pytest.mark.parametrize("support_bit", [False, True])
def test_equivocator_declaration_for_unknown_head_is_a_vote(spec, tree, support_bit):
    store, nodes = tree
    store.time_ms = at_slot(spec, 11)
    unknown = spec.ForkChoiceNode(
        root=spec.Root(b"\x99" * 32), payload_status=spec.PAYLOAD_STATUS_EMPTY
    )
    proposal = store.blocks[nodes["B1"].root]
    proposal.slot = spec.Slot(11)
    proposal.body.head_vote_declarations.append(
        spec.HeadVoteDeclaration(
            validator_index=0, beacon_block_root=unknown.root, payload_status=unknown.payload_status
        )
    )
    proposal.body.head_vote_support_bits.append(support_bit)
    # Received after the view freeze, so only the declaration adds a vote
    vote(spec, store, nodes["P"], 0, received=at_slot(spec, 11))
    vote(spec, store, nodes["A"], 0, received=at_slot(spec, 11))

    subtree = finalized_subtree(spec, store)
    votes, support = spec.get_merged_head_votes(store, subtree, spec.Slot(11))
    # The equivocation proves the validator voted; no state of the head is needed
    assert {(v.validator_index, v.supported_node) for v in votes} == {(0, unknown)}
    assert not support
    # The unknown head reaches the unlock and head walk without being looked up
    store.time_ms = at_slot(spec, 11) + spec.get_head_vote_due_ms()
    assert spec.get_ac_vote_head(store) in subtree


@pytest.mark.parametrize("head_slot", [10, 12])
def test_support_from_equivocation_checks_declared_head_slot(spec, tree, head_slot):
    store, nodes = tree
    head = nodes["A1"]
    store.blocks[head.root].slot = spec.Slot(head_slot)
    proposal = store.blocks[nodes["B1"].root]
    proposal.slot = spec.Slot(11)
    proposal.body.head_vote_declarations.append(
        spec.HeadVoteDeclaration(
            validator_index=0, beacon_block_root=head.root, payload_status=head.payload_status
        )
    )
    proposal.body.head_vote_support_bits.append(True)
    # Received after the view freeze, so only the declaration adds a vote
    vote(spec, store, nodes["P"], 0, received=at_slot(spec, 11))
    vote(spec, store, nodes["A"], 0, received=at_slot(spec, 11))

    subtree = finalized_subtree(spec, store)
    assert head in subtree
    votes, support = spec.get_merged_head_votes(store, subtree, spec.Slot(11))
    assert {v.supported_node for v in votes} == {head}
    assert not support


def test_proposer_support_follows_bits_when_both_resolve_locally(spec, tree):
    store, nodes = tree
    propose_votes(spec, store, nodes, [(nodes["A"], [0, 1], False), (nodes["B"], [2, 3], True)])
    proposer_view = spec.get_merged_head_votes(store, finalized_subtree(spec, store), spec.Slot(11))
    assert merged_voters(spec, proposer_view) == ({0, 1, 2, 3}, {2, 3})
    infinite = spec.INFINITE_TIME_MS
    local_view = spec.get_head_votes_by_cutoff(store, spec.Slot(10), infinite, infinite)
    assert merged_voters(spec, local_view) == ({0, 1, 2, 3}, {0, 1, 2, 3})


def test_receipt_cutoff_filters_votes_and_support(spec, tree):
    store, nodes = tree
    cutoff = at_slot(spec, 11)
    vote(spec, store, nodes["A"], 0, received=cutoff)
    vote(spec, store, nodes["B"], 1, received=cutoff - 1)
    votes, support = spec.get_head_votes_by_cutoff(store, spec.Slot(10), cutoff, cutoff)
    assert {v.validator_index for v in votes} == {1}
    assert support == votes


def test_merged_view_skips_unheld_declaration(spec, tree):
    store, nodes = tree
    store.time_ms = at_slot(spec, 11)
    propose_votes(spec, store, nodes, [(nodes["B"], [0], True)])
    proposal = store.blocks[nodes["B1"].root]
    proposal.body.head_vote_declarations.append(
        spec.HeadVoteDeclaration(
            validator_index=spec.HEAD_VOTE_COMMITTEE_SIZE, beacon_block_root=spec.Root(b"\x99" * 32)
        )
    )
    proposal.body.head_vote_support_bits.append(True)
    subtree = finalized_subtree(spec, store)
    view = spec.get_merged_head_votes(store, subtree, spec.Slot(11))
    assert merged_voters(spec, view) == ({0}, {0})


def test_equivocating_proposer_binds_nothing(spec, tree):
    store, nodes = tree
    store.time_ms = at_slot(spec, 11)
    # B1 builds on B's payload and declares a vote received after the freeze
    propose_votes(spec, store, nodes, [(nodes["B"], [0], True)])
    proposal = store.blocks[nodes["B1"].root]
    proposal.body.signed_execution_payload_bid.message.parent_block_hash = nodes["B"].root
    store.payloads[nodes["B"].root] = spec.ExecutionPayloadEnvelope()
    store.payload_receipt_times[nodes["B"].root] = spec.Uint64(0)
    subtree = finalized_subtree(spec, store)
    assert spec.get_full_bound_root(store, subtree, spec.Slot(11)) == nodes["B"].root
    assert merged_voters(spec, spec.get_merged_head_votes(store, subtree, spec.Slot(11))) == (
        {0},
        {0},
    )
    # A second proposal of the slot is an equivocation: nothing is bound or merged
    store.blocks[nodes["A1"].root].slot = spec.Slot(11)
    subtree = finalized_subtree(spec, store)
    assert spec.get_full_bound_root(store, subtree, spec.Slot(11)) is None
    view = spec.get_merged_head_votes(store, subtree, spec.Slot(11))
    assert merged_voters(spec, view) == (set(), set())


@pytest.mark.parametrize(
    ("age", "fast", "expiry", "expected"),
    [
        (2, True, 13, "A"),
        (3, True, 40, None),
        (1, False, 40, None),
        (1, True, 10, None),
    ],
)
def test_fg_source_requires_recent_live_fast_lock(spec, tree, age, fast, expiry, expected):
    store, nodes = tree
    store.locks = {lock(spec, nodes["A"], slot=11 - age, fast=fast, expiry=expiry)}
    spec.update_confirmation(store, spec.Slot(10))
    assert spec.get_ac_frame(store) == (nodes[expected] if expected else None)


def test_fg_source_uses_viable_lock_ancestor(spec, tree):
    store, nodes = tree
    store.locks = {lock(spec, nodes["A1"], slot=10)}
    store.max_height = spec.Height(2)
    store.block_states[nodes["B1"].root].target_checkpoint.height = spec.Height(2)
    assert spec.get_ac_frame(store) == nodes["P"]


def test_deep_fg_source_ages_from_local_acceptance(spec, tree):
    store, nodes = tree
    slot = spec.DEEP_FG_SOURCE_SLOTS + 8
    store.locks = {lock(spec, nodes["A"], slot=slot - 1, fast=False, expiry=slot + 2)}
    store.block_receipt_times[nodes["P"].root] = at_slot(spec, 8)
    store.block_receipt_times[nodes["A"].root] = at_slot(spec, 8) + 1
    for offset, expected in [(-1, None), (0, nodes["P"]), (1, nodes["A"])]:
        store.time_ms = at_slot(spec, int(slot) + offset) + spec.get_support_cutoff_ms()
        assert spec.get_ac_frame(store) == expected
    store.deep_since_ms = store.time_ms  # A restart invalidates both old receipts.
    assert spec.get_ac_frame(store) is None


def test_deep_fg_source_without_live_lock_is_finalized_node(spec, tree):
    store, nodes = tree
    store.finalized_checkpoint = spec.HeightCheckpoint(height=0, root=nodes["P"].root)
    store.justified_checkpoint = store.finalized_checkpoint.copy()
    slot = spec.DEEP_FG_SOURCE_SLOTS + 8
    store.time_ms = at_slot(spec, slot) + spec.get_support_cutoff_ms()
    frame = spec.get_fg_frame(store)
    assert len(spec.get_live_locks(store, frame)) == 0
    # The non-genesis finalized node, accepted long ago, is the deep source
    assert spec.get_ac_frame(store) == frame.finalized_node
    # Not until the deep window has passed since the latest restart
    store.deep_since_ms = store.time_ms
    assert spec.get_ac_frame(store) is None


def test_duplicate_envelope_preserves_deep_full_source(spec, tree, monkeypatch):
    store, nodes = tree
    full = replace(nodes["A"], payload_status=spec.PAYLOAD_STATUS_FULL)
    pending = replace(full, payload_status=spec.PAYLOAD_STATUS_PENDING)
    envelope = spec.SignedExecutionPayloadEnvelope(
        message=spec.ExecutionPayloadEnvelope(beacon_block_root=full.root)
    )
    monkeypatch.setattr(spec, "is_data_available", lambda root: True)
    monkeypatch.setattr(spec, "verify_execution_payload_envelope", lambda *args: None)
    store.time_ms = at_slot(spec, 8) + spec.get_support_cutoff_ms()
    spec.on_execution_payload_envelope(store, envelope)

    slot = spec.DEEP_FG_SOURCE_SLOTS + 8
    store.locks = {lock(spec, full, slot=slot - 1, fast=False, expiry=slot + 1)}
    store.time_ms = at_slot(spec, slot) + spec.get_support_cutoff_ms()
    assert spec.get_ac_frame(store) == pending
    store.time_ms += spec.config.SLOT_DURATION_MS
    assert spec.get_ac_frame(store) == full
    spec.on_execution_payload_envelope(store, envelope)
    assert spec.get_ac_frame(store) == full


def test_fg_source_fast_precedes_old_prefix_then_falls_back(spec, tree):
    store, nodes = tree
    slot = spec.DEEP_FG_SOURCE_SLOTS + 8
    store.time_ms = at_slot(spec, slot) + spec.get_support_cutoff_ms()
    assert spec.get_ac_frame(store) is None
    store.locks = {
        lock(spec, nodes["P"], slot=slot - 2, expiry=slot + 1),
        lock(spec, nodes["A"], slot=slot - 1, fast=False, expiry=slot + 1),
    }
    assert spec.get_ac_frame(store) == nodes["P"]
    store.time_ms += spec.config.SLOT_DURATION_MS
    assert spec.get_ac_frame(store) == nodes["A"]
    store.time_ms += spec.config.SLOT_DURATION_MS
    assert spec.get_ac_frame(store) is None


@pytest.mark.parametrize("vote_slot", [10, 11])
def test_head_vote_admission_and_gossip_cap(spec, tree, monkeypatch, vote_slot):
    store, nodes = tree
    monkeypatch.setattr(spec, "config", spec.config._replace(EIP8453_FORK_EPOCH=0))
    for state in store.block_states.values():
        state.slot = spec.Slot(11)
        state.finalized_checkpoint = store.finalized_checkpoint.copy()
        add_elected_validator(spec, state)
    seen = SimpleNamespace(head_vote_validator_slots={})
    state = store.block_states[nodes["F"].root]
    messages = []
    for name in ["A", "B", "P"]:
        data = spec.HeadVoteData(
            slot=vote_slot,
            beacon_block_root=nodes[name].root,
            payload_status=spec.PAYLOAD_STATUS_EMPTY,
        )
        messages.append(
            spec.HeadVoteMessage(
                validator_index=0,
                data=data,
                signature=spec.get_head_vote_signature(state, data, 1),
                proof=spec.VRFProof(data=get_vrf_proof(0, data.slot)),
            )
        )
    invalid = messages[0].copy()
    invalid.signature = spec.XMSSSignature()
    with pytest.raises(spec.GossipReject):
        spec.validate_head_vote_gossip(seen, store, invalid, store.time_ms)
    with pytest.raises(AssertionError):
        spec.on_head_vote_message(store, invalid)
    assert not seen.head_vote_validator_slots
    assert not store.head_votes
    if vote_slot == 11:
        store.time_ms = at_slot(spec, 11) - spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY - 1
        with pytest.raises(spec.GossipIgnore):
            spec.validate_head_vote_gossip(seen, store, messages[0], store.time_ms)
        spec.on_head_vote_message(store, messages[0])
        assert not store.pending_head_votes
        store.time_ms += 1
        spec.validate_head_vote_gossip(seen, store, messages[0], store.time_ms)
        spec.on_head_vote_message(store, messages[0])
        assert store.pending_head_votes == held_votes(spec, store, messages[:1])
        assert not store.head_votes
        # A changed head-state validation context cannot abort queued admission.
        for block_state in store.block_states.values():
            block_state.validators[0].pubkey = spec.xmss.SkToPk(2)
        spec.on_tick(store, at_slot(spec, 11))
        for block_state in store.block_states.values():
            block_state.validators[0].pubkey = spec.xmss.SkToPk(1)
        assert not store.pending_head_votes
        assert list(store.head_votes[11]) == held_votes(spec, store, messages[:1])
        seen.head_vote_validator_slots = {}
    for message in messages[:2]:
        spec.validate_head_vote_gossip(seen, store, message, store.time_ms)
        spec.on_head_vote_message(store, message)
    receipt_times = dict(store.head_vote_receipt_times)
    for message in [messages[0], messages[2]]:
        with pytest.raises(spec.GossipIgnore):
            spec.validate_head_vote_gossip(seen, store, message, store.time_ms)
        spec.on_head_vote_message(store, message)
    assert list(store.head_votes[vote_slot]) == held_votes(spec, store, messages[:2])
    assert store.head_vote_receipt_times == receipt_times
    spec.on_tick(store, at_slot(spec, vote_slot + 2) + spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY)
    assert not store.head_votes
    assert not store.head_vote_receipt_times
    with pytest.raises(spec.GossipIgnore):
        spec.validate_head_vote_gossip(seen, store, messages[0], store.time_ms)
    assert not seen.head_vote_validator_slots


@pytest.mark.parametrize("payload_available", [False, True])
def test_responsive_vote_waits_for_support_payload(spec, tree, payload_available):
    store, nodes = tree
    store.time_ms = at_slot(spec, 11)
    proposal = store.blocks[nodes["B1"].root]
    proposal.slot = spec.Slot(11)
    propose_votes(
        spec,
        store,
        nodes,
        [(replace(nodes["A"], payload_status=spec.PAYLOAD_STATUS_FULL), [0], True)],
    )
    if payload_available:
        store.payloads[nodes["A"].root] = spec.ExecutionPayloadEnvelope()
        store.payload_receipt_times[nodes["A"].root] = store.time_ms
    # Either way the walk ends off the proposal B1, so the voter waits
    assert spec.get_ac_vote_head(store) is None
    assert store.prepared_head_vote is None
    spec.on_tick(store, at_slot(spec, 11) + spec.get_head_vote_due_ms())
    # The support counts only once the payload is verified. It then carries
    # the walk to A, whose payload arrived after the view freeze.
    expected = nodes["A"] if payload_available else nodes["F"]
    assert spec.get_ac_vote_head(store) == expected


@pytest.mark.parametrize(
    ("supported", "held"),
    [(False, False), (False, True), (True, False), (True, True)],
)
def test_vote_readiness_waits_for_evidence_and_supported_heads(spec, tree, supported, held):
    store, nodes = tree
    store.time_ms = at_slot(spec, 11)
    unknown = spec.ForkChoiceNode(
        root=spec.Root(b"\x99" * 32), payload_status=spec.PAYLOAD_STATUS_EMPTY
    )
    propose_votes(spec, store, nodes, [(unknown, [0], supported)])
    if not held:
        store.head_votes.clear()
        store.head_vote_receipt_times.clear()
    propose_votes(spec, store, nodes, [(nodes["B"], [1], True)])
    # A held vote for the unknown head is a participating seat, so the single
    # seat supporting B is no majority and the walk stops before the proposal.
    # The support bit on the unknown head does not matter.
    early = spec.get_ac_vote_head(store)
    if held:
        assert early is None
    else:
        assert early == replace(nodes["B1"], payload_status=spec.PAYLOAD_STATUS_PENDING)


def test_responsive_vote_deadline_and_duplicate_preparation(spec, tree):
    store, nodes = tree
    store.time_ms = at_slot(spec, 11)
    assert spec.get_ac_vote_head(store) is None
    store.blocks[nodes["B1"].root].slot = spec.Slot(11)
    vote(spec, store, nodes["B"], 0)
    expected = replace(nodes["B1"], payload_status=spec.PAYLOAD_STATUS_PENDING)
    assert spec.get_ac_vote_head(store) == expected
    store.time_ms += spec.get_head_vote_due_ms() + 1
    assert spec.get_ac_vote_head(store) == expected
    store.time_ms = at_slot(spec, 12) + spec.get_head_vote_due_ms() + 1
    assert spec.get_ac_vote_head(store) is None


@pytest.mark.parametrize(("seat_offset", "fast_lock"), [(-1, False), (0, True)])
def test_scheduled_fast_lock_at_threshold(spec, tree, seat_offset, fast_lock):
    store, nodes = tree
    store.time_ms = at_slot(spec, 11)
    cutoff = store.time_ms + spec.get_support_cutoff_ms()
    seats = spec.HEAD_VOTE_FAST_LOCK_THRESHOLD + seat_offset
    vote(spec, store, nodes["A"], 0, slot=10, seat_count=seats)
    spec.on_tick(store, cutoff - 1)
    assert not store.locks
    assert 10 not in store.saved_confirmations
    spec.on_tick(store, cutoff)
    assert store.latest_confirmed == nodes["A"]
    assert store.saved_confirmations[10] == nodes["A"]
    assert store.locks == ({lock(spec, nodes["A"], slot=10, expiry=12)} if fast_lock else set())
    assert spec.get_ac_frame(store) == (nodes["A"] if fast_lock else None)


def test_queued_vote_preserves_authenticated_opening(spec, tree):
    store, nodes = tree
    message = spec.HeadVoteMessage(
        validator_index=0,
        data=spec.HeadVoteData(
            slot=12, beacon_block_root=nodes["A"].root, payload_status=spec.PAYLOAD_STATUS_EMPTY
        ),
    )
    state = store.block_states[nodes["A"].root]
    add_elected_validator(spec, state)
    message.proof = spec.VRFProof(data=get_vrf_proof(0, message.data.slot))
    admitted = spec.get_ac_vote_from_message(state, message)
    store.pending_head_votes = [admitted]
    spec.on_tick(store, at_slot(spec, 12) + spec.get_head_vote_due_ms())
    assert not store.pending_head_votes
    assert store.prepared_head_vote[0] == 12
    (held,) = store.head_votes[12]
    assert held == admitted
    assert (held.validator_index, held.secret) == (admitted.validator_index, admitted.secret)


def name_slot_11_proposers(spec, store, nodes):
    """
    Make the two branches name different proposers for slot 11, as chains that
    forked before the proposer lookahead was filled can: validator 1 on the
    branch of A, validator 2 on the branch of B.
    """
    lookahead_index = 11 % spec.SLOTS_PER_EPOCH
    for name in ("A", "A1"):
        store.block_states[nodes[name].root].proposer_lookahead[lookahead_index] = 1
    for name in ("B", "B1"):
        store.block_states[nodes[name].root].proposer_lookahead[lookahead_index] = 2


@pytest.mark.parametrize("proposer_index", [0, 1])
def test_responsive_vote_accepts_only_elected_proposer(spec, tree, proposer_index):
    store, nodes = tree
    store.time_ms = at_slot(spec, 11)
    # The node's head chain names validator 1 for slot 11, so the node elects validator 1
    for state in store.block_states.values():
        state.proposer_lookahead[11 % spec.SLOTS_PER_EPOCH] = 1
    proposal = store.blocks[nodes["B1"].root]
    proposal.slot = spec.Slot(11)
    proposal.proposer_index = proposer_index
    vote(spec, store, nodes["B"], 0)
    if proposer_index == 1:
        assert spec.get_ac_vote_head(store) == replace(
            nodes["B1"], payload_status=spec.PAYLOAD_STATUS_PENDING
        )
    else:
        # Not a proposal for this voter: the walk stops at B and the voter waits
        assert spec.get_ac_vote_head(store) is None


@pytest.mark.parametrize("finalized", ["F", "P"])
@pytest.mark.parametrize(("voted", "elected"), [("A", 1), ("B", 2)])
def test_elected_proposer_is_the_one_the_proposal_head_names(spec, tree, voted, elected, finalized):
    store, nodes = tree
    store.time_ms = at_slot(spec, 11)
    # The election does not depend on which common ancestor the store has finalized
    store.finalized_checkpoint = spec.HeightCheckpoint(
        height=0 if finalized == "F" else 1, root=nodes[finalized].root
    )
    store.justified_checkpoint = store.finalized_checkpoint
    name_slot_11_proposers(spec, store, nodes)
    # B1 is a block of slot 11, signed by the proposer that its own chain names
    proposal = store.blocks[nodes["B1"].root]
    proposal.slot = spec.Slot(11)
    proposal.proposer_index = 2
    vote(spec, store, nodes[voted], 0)
    assert spec.get_proposal_head(store, spec.Slot(11)).root == nodes[voted].root
    assert spec.get_elected_proposer_index(store, spec.Slot(11)) == elected
    # A voter whose proposal head is on the other branch does not count B1 as a proposal
    frame = spec.get_fg_frame(store)
    elected_tree = spec.get_elected_tree(store, frame.tree, spec.Slot(11))
    b1_pending = replace(nodes["B1"], payload_status=spec.PAYLOAD_STATUS_PENDING)
    assert (b1_pending in elected_tree) == (voted == "B")

    # A late vote of the previous slot that moves the proposal head moves the
    # election with it, and the proposal is built on the head that elects
    other = "B" if voted == "A" else "A"
    for validator in (1, 2):
        vote(spec, store, nodes[other], validator, seat_count=3)
    assert spec.get_elected_proposer_index(store, spec.Slot(11)) == 3 - elected
    head, _, _ = spec.get_ac_proposal(store)
    assert head.root == nodes[other].root
    lookahead_index = 11 % spec.SLOTS_PER_EPOCH
    assert store.block_states[head.root].proposer_lookahead[lookahead_index] == 3 - elected


def test_proposal_head_is_never_a_block_of_the_slot(spec, tree):
    store, nodes = tree
    store.time_ms = at_slot(spec, 11)
    name_slot_11_proposers(spec, store, nodes)
    for validator in range(3):
        vote(spec, store, nodes["B1"], validator, seat_count=3)
    assert spec.get_proposal_head(store, spec.Slot(11)).root == nodes["B1"].root
    # B1 becomes a block of slot 11, which votes of slot 10 name. A proposer of
    # slot 11 cannot build on it, and its own proposer does not enter the election.
    store.blocks[nodes["B1"].root].slot = spec.Slot(11)
    store.blocks[nodes["B1"].root].proposer_index = 7
    proposal_head = spec.get_proposal_head(store, spec.Slot(11))
    assert store.blocks[proposal_head.root].slot < 11
    head, _, _ = spec.get_ac_proposal(store)
    assert head.root == proposal_head.root
    lookahead_index = 11 % spec.SLOTS_PER_EPOCH
    elected = store.block_states[head.root].proposer_lookahead[lookahead_index]
    assert spec.get_elected_proposer_index(store, spec.Slot(11)) == elected != 7


def test_election_follows_finality_onto_the_other_branch(spec, tree):
    store, nodes = tree
    store.time_ms = at_slot(spec, 11)
    name_slot_11_proposers(spec, store, nodes)
    proposal = store.blocks[nodes["B1"].root]
    proposal.slot = spec.Slot(11)
    proposal.proposer_index = 2
    vote(spec, store, nodes["A"], 0)
    assert spec.get_elected_proposer_index(store, spec.Slot(11)) == 1
    frame = spec.get_fg_frame(store)
    b1_pending = replace(nodes["B1"], payload_status=spec.PAYLOAD_STATUS_PENDING)
    assert b1_pending not in spec.get_elected_tree(store, frame.tree, spec.Slot(11))
    # During the slot, finality moves onto the other branch. Its proposal counts
    # from then on.
    store.finalized_checkpoint = spec.HeightCheckpoint(height=1, root=nodes["B"].root)
    store.justified_checkpoint = store.finalized_checkpoint
    assert spec.get_elected_proposer_index(store, spec.Slot(11)) == 2
    frame = spec.get_fg_frame(store)
    assert b1_pending in spec.get_elected_tree(store, frame.tree, spec.Slot(11))


def test_ignored_block_keeps_its_branch_viable(spec, tree):
    store, nodes = tree
    store.time_ms = at_slot(spec, 11) + spec.get_head_vote_due_ms()
    name_slot_11_proposers(spec, store, nodes)
    # B1, a block of slot 11, is the only viable head on the branch of B
    proposal = store.blocks[nodes["B1"].root]
    proposal.slot = spec.Slot(11)
    proposal.proposer_index = 2
    for name, height in (("A", 1), ("A1", 3), ("B", 1), ("B1", 2)):
        store.block_states[nodes[name].root].target_checkpoint = spec.HeightCheckpoint(
            height=height, root=nodes[name].root
        )
    store.max_height = spec.Height(3)
    store.locks = {lock(spec, nodes["B"])}
    vote(spec, store, nodes["B"], 0)
    # A heavy vote for the other branch arrives after the view freeze of slot
    # 10. It moves the proposal head, so the node elects the proposer of the
    # other branch and B1 is not a proposal, but the voter's frozen view lacks it.
    after_freeze = at_slot(spec, 10) + spec.get_view_freeze_ms() + 1
    vote(spec, store, nodes["A1"], 3, received=after_freeze, seat_count=300)
    assert spec.get_elected_proposer_index(store, spec.Slot(11)) == 1
    # The lock and the vote stay on the branch of B
    assert spec.get_ac_vote_head(store).root == nodes["B"].root
    assert {held.node.root for held in store.locks} == {nodes["B"].root}


def test_importing_the_only_viable_head_of_a_branch_keeps_the_election(spec, tree, monkeypatch):
    store, nodes = tree
    name_slot_11_proposers(spec, store, nodes)
    store.time_ms = at_slot(spec, 11)
    # Slot 10 votes put the proposal head on the branch of B, whose chain
    # names validator 2 for slot 11
    vote(spec, store, nodes["A"], 0)
    vote(spec, store, nodes["B"], 1, seat_count=3)
    proposal = store.blocks.pop(nodes["B1"].root)
    proposal.slot = spec.Slot(11)
    proposal.proposer_index = 2
    viable = set(store.blocks)
    monkeypatch.setattr(spec, "is_fg_viable_block", lambda store, root: root in viable)
    before = spec.get_elected_proposer_index(store, spec.Slot(11))
    assert before == 2
    # B1 arrives and is now the only viable head on its branch
    store.blocks[nodes["B1"].root] = proposal
    viable = {root for root in store.blocks if root != nodes["B"].root}
    assert spec.get_elected_proposer_index(store, spec.Slot(11)) == before


def test_election_at_slot_start_reads_every_queued_vote(spec, tree):
    store, nodes = tree
    name_slot_11_proposers(spec, store, nodes)
    # The node got no tick in slot 10, so its votes of slot 10 are still queued
    # at the start of slot 11. The first of them alone puts the head on A.
    store.time_ms = at_slot(spec, 9)
    vote(spec, store, nodes["A"], 0, slot=10)
    for validator in (1, 2):
        vote(spec, store, nodes["B"], validator, slot=10, seat_count=3)
    store.pending_head_votes = list(store.head_votes.pop(10))
    spec.on_tick(store, at_slot(spec, 11))
    assert not store.pending_head_votes
    assert spec.get_elected_proposer_index(store, spec.Slot(11)) == 2


def test_election_past_the_lookahead_is_the_draw_under_the_head_state(spec, tree):
    store, _ = tree
    slot = spec.Slot(5 * spec.SLOTS_PER_EPOCH + 3)
    store.time_ms = at_slot(spec, slot)
    head = spec.get_proposal_head(store, slot)
    state = store.block_states[head.root]
    # The head's state is at slot 11, and its lookahead ends before the slot
    assert slot >= state.slot + len(state.proposer_lookahead)
    weights = [0] * 8
    weights[5] = 1
    state.ac_snapshots[0] = spec.ACSnapshot(weights=spec.ACWeights(data=weights))
    assert spec.get_elected_proposer_index(store, slot) == 5
    # Empty slots up to the slot give the same proposer
    advanced = state.copy()
    advanced.slot = spec.compute_start_slot_at_epoch(spec.compute_epoch_at_slot(slot))
    assert spec.get_beacon_proposer_indices(advanced, spec.get_current_epoch(advanced))[3] == 5


def test_proposal_is_built_on_the_head_that_elects(spec, tree):
    store, nodes = tree
    store.time_ms = at_slot(spec, 11)
    vote(spec, store, nodes["B"], 0)
    # A lock that only the proposal's unlocked view moves
    store.locks = {lock(spec, nodes["A1"], slot=9, expiry=13)}
    for validator in range(1, 1 + int(spec.HEAD_VOTE_UNLOCK_THRESHOLD)):
        vote(spec, store, nodes["B1"], validator)
    head, _, _ = spec.get_ac_proposal(store)
    assert head.root == spec.get_proposal_head(store, spec.Slot(11)).root == nodes["B1"].root
    lookahead_index = 11 % spec.SLOTS_PER_EPOCH
    store.block_states[nodes["B1"].root].proposer_lookahead[lookahead_index] = 2
    assert spec.get_elected_proposer_index(store, spec.Slot(11)) == 2


def test_unknown_head_vote_counts_as_participation_until_its_block_arrives(spec, tree):
    store, nodes = tree
    for block_state in store.block_states.values():
        add_elected_validator(spec, block_state)
    finalized_state = store.block_states[nodes["F"].root]
    slot = spec.Slot(10)
    # Validator 0 holds every seat of the snapshot. Another voter supports B with
    # half as many seats.
    seat_count = int(
        spec.compute_ac_seat_count(
            finalized_state.ac_snapshots,
            spec.Dynasty(0),
            slot,
            spec.ValidatorIndex(0),
            get_vrf_proof(0, slot)[0],
        )
    )
    assert seat_count >= 2
    b_seats = seat_count // 2
    vote(spec, store, nodes["B"], 1, slot=slot, seat_count=b_seats)

    def walk():
        store.time_ms = at_slot(spec, 11)
        fg_frame = spec.get_fg_frame(store)
        votes, support = spec.get_merged_head_votes(store, fg_frame.tree, spec.Slot(11))
        head, _ = spec.prepare_head_vote(store, fg_frame, votes, support, spec.Slot(11))
        return head, spec.count_head_vote_seats(store, votes, slot)

    head, participation = walk()
    assert head.root == nodes["B"].root
    assert participation == b_seats

    # A vote for a block C that this node has not received yet
    c_root = spec.Root(b"\xcc" * 32)
    data = spec.HeadVoteData(
        slot=slot, beacon_block_root=c_root, payload_status=spec.PAYLOAD_STATUS_EMPTY
    )
    message = spec.HeadVoteMessage(
        validator_index=0,
        data=data,
        signature=spec.get_head_vote_signature(finalized_state, data, 1),
        proof=spec.VRFProof(data=get_vrf_proof(0, slot)),
    )
    store.time_ms = at_slot(spec, slot) + 1
    spec.on_head_vote_message(store, message)
    # It joins the denominator without supporting anything, so B's support is
    # no longer a majority and the walk stops before P
    head, participation = walk()
    assert head.root == nodes["F"].root
    assert participation == b_seats + seat_count

    # Once C arrives on B before the view freeze, the vote supports it, and with
    # B's voter carries the walk through B to C
    block = spec.BeaconBlock(slot=6, parent_root=nodes["B"].root)
    block.body.signed_execution_payload_bid.message.block_hash = c_root
    store.blocks[c_root] = block
    store.block_states[c_root] = store.block_states[nodes["B"].root].copy()
    store.block_receipt_times[c_root] = at_slot(spec, slot) + 2
    head, participation = walk()
    assert head == spec.ForkChoiceNode(root=c_root, payload_status=spec.PAYLOAD_STATUS_EMPTY)
    assert participation == b_seats + seat_count


def test_head_vote_resolution_respects_current_finalized_subtree(spec, tree):
    store, nodes = tree
    # Every state of one dynasty carries the same snapshots
    for block_state in store.block_states.values():
        add_elected_validator(spec, block_state)
    state = store.block_states[nodes["A"].root]

    def message(status):
        data = spec.HeadVoteData(slot=11, beacon_block_root=nodes["A"].root, payload_status=status)
        return spec.HeadVoteMessage(
            validator_index=0,
            data=data,
            signature=spec.get_head_vote_signature(state, data, 1),
            proof=spec.VRFProof(data=get_vrf_proof(0, data.slot)),
        )

    messages = [message(spec.PAYLOAD_STATUS_EMPTY)]
    spec.on_head_vote_message(store, messages[0])
    infinite = spec.INFINITE_TIME_MS
    _, support = spec.get_head_votes_by_cutoff(store, spec.Slot(11), infinite, infinite)
    assert support == set(held_votes(spec, store, messages))
    # Once A leaves the finalized subtree, votes for it are held but unresolved
    store.finalized_checkpoint = spec.HeightCheckpoint(height=1, root=nodes["B"].root)
    messages.append(message(spec.PAYLOAD_STATUS_FULL))
    spec.on_head_vote_message(store, messages[1])
    assert list(store.head_votes[11]) == held_votes(spec, store, messages)
    votes, support = spec.get_head_votes_by_cutoff(store, spec.Slot(11), infinite, infinite)
    assert len(votes) == 2
    assert not support


@pytest.mark.parametrize("in_frame", [False, True])
def test_matched_proposer_support_requires_frame_membership(spec, tree, in_frame):
    store, nodes = tree
    store.time_ms = at_slot(spec, 11)
    store.blocks[nodes["A"].root].slot = spec.Slot(10)
    store.blocks[nodes["A1"].root].slot = spec.Slot(12)
    head = replace(nodes["A"], payload_status=spec.PAYLOAD_STATUS_PENDING)
    propose_votes(spec, store, nodes, [(head, [0], True)])
    if not in_frame:
        store.finalized_checkpoint = spec.HeightCheckpoint(height=0, root=nodes["B"].root)
        store.justified_checkpoint = store.finalized_checkpoint.copy()
    subtree = finalized_subtree(spec, store)
    votes, support = spec.get_merged_head_votes(store, subtree, spec.Slot(11))
    assert {v.supported_node for v in votes} == {head}
    assert {v.supported_node for v in support} == ({head} if in_frame else set())


def test_genesis_deadline_vote(spec, tree):
    store, nodes = tree
    store.blocks = {nodes["F"].root: store.blocks[nodes["F"].root]}
    store.time_ms = spec.get_head_vote_due_ms() - 1
    assert spec.get_ac_vote_head(store) is None
    spec.on_tick(store, spec.get_head_vote_due_ms())
    expected = replace(nodes["F"], payload_status=spec.PAYLOAD_STATUS_PENDING)
    assert store.prepared_head_vote == (spec.GENESIS_SLOT, expected)
    assert spec.get_ac_vote_head(store) == expected
    store.time_ms += 1
    assert spec.get_ac_vote_head(store) == expected


def test_head_vote_gossip_uses_stale_voted_head(spec, tree):
    store, nodes = tree
    state = spec.BeaconState(slot=spec.Slot(5))
    add_elected_validator(spec, state)
    state.finalized_checkpoint = store.finalized_checkpoint.copy()
    root = nodes["B1"].root
    store.block_states[root] = state
    add_elected_validator(spec, store.block_states[nodes["F"].root])
    slot = spec.Slot(2 * spec.SLOTS_PER_EPOCH + 1)
    store.time_ms = at_slot(spec, slot)
    data = spec.HeadVoteData(
        slot=slot, beacon_block_root=root, payload_status=spec.PAYLOAD_STATUS_EMPTY
    )
    message = spec.HeadVoteMessage(
        validator_index=0,
        data=data,
        signature=spec.get_head_vote_signature(state, data, 1),
        proof=spec.VRFProof(data=get_vrf_proof(0, data.slot)),
    )
    seen = SimpleNamespace(head_vote_validator_slots={})
    spec.validate_head_vote_gossip(seen, store, message, store.time_ms)
    assert seen.head_vote_validator_slots[(slot, state.validators[0].pubkey)] == {
        spec.hash_tree_root(data)
    }
    spec.on_head_vote_message(store, message)
    assert list(store.head_votes[slot]) == held_votes(spec, store, [message])
    assert store.block_states[root].slot == 5


@pytest.mark.parametrize("gap", [1, 2, 3])
def test_head_vote_admission_across_snapshot_rollover(spec, tree, gap):
    store, nodes = tree
    head = store.block_states[nodes["B"].root]
    add_elected_validator(spec, head)
    # The validator's registration is finalized
    add_elected_validator(spec, store.block_states[nodes["F"].root])
    slot = spec.Slot(10)
    proof = spec.VRFProof(data=get_vrf_proof(0, slot))
    head.dynasty = spec.Dynasty(spec.AC_SNAPSHOT_CYCLE_LENGTH - 1)

    def head_dynasty_seat_count():
        # Seats under the head's own dynasty, not the dynasty before it
        return spec.compute_ac_seat_count(
            head.ac_snapshots, head.dynasty, slot, spec.ValidatorIndex(0), proof[0]
        )

    for seed in range(32):
        head.ac_snapshots[0].seed = spec.Bytes32(seed.to_bytes(32, "little"))
        if head_dynasty_seat_count() > 0:
            break
    assert head_dynasty_seat_count() > 0
    tally = head.copy()
    # The higher dynasty makes this the store's AC snapshots
    tally.dynasty += gap
    store.block_states[nodes["A"].root] = tally
    data = spec.HeadVoteData(
        slot=slot, beacon_block_root=nodes["B"].root, payload_status=spec.PAYLOAD_STATUS_EMPTY
    )
    message = spec.HeadVoteMessage(
        validator_index=0,
        data=data,
        signature=spec.get_head_vote_signature(head, data, 1),
        proof=proof,
    )
    proposal = store.blocks[nodes["B1"].root]
    proposal.slot = slot + 1
    proposal.body.head_vote_declarations.append(
        spec.HeadVoteDeclaration(
            validator_index=0,
            beacon_block_root=data.beacon_block_root,
            payload_status=data.payload_status,
        )
    )
    proposal.body.head_vote_support_bits.append(False)
    store.time_ms = at_slot(spec, slot + 1) + spec.get_head_vote_due_ms() - 1
    seen = SimpleNamespace(head_vote_validator_slots={})
    # Votes seated two dynasties below the highest are admitted, three are not
    if gap == 3:
        # A valid opening but invalid signature is ignored before XMSS.
        invalid = message.copy()
        invalid.signature = spec.XMSSSignature()
        with pytest.raises(spec.GossipIgnore, match="no head vote seat"):
            spec.validate_head_vote_gossip(seen, store, invalid, store.time_ms)
        spec.on_head_vote_message(store, invalid)
        # An honestly signed declaration still gives this receiver no seat, so it
        # waits for the deadline.
        spec.on_head_vote_message(store, message)
        assert not seen.head_vote_validator_slots
        assert not store.head_votes
        assert spec.get_ac_vote_head(store) is None
        store.time_ms += 1
        assert spec.get_ac_vote_head(store) is not None
        return

    spec.validate_head_vote_gossip(seen, store, message, store.time_ms)
    spec.on_head_vote_message(store, message)
    assert list(store.head_votes[slot]) == held_votes(spec, store, [message])
    assert spec.count_head_vote_seats(store, set(store.head_votes[slot]), slot) == 0
    # Without seats, the walk does not reach the proposal before the deadline
    assert spec.get_ac_vote_head(store) is None
    store.time_ms += 1
    assert spec.get_ac_vote_head(store) is not None


@pytest.mark.parametrize(
    ("dynasty", "seated_dynasty", "admitted"),
    [
        (5, 2, False),
        (5, 3, False),
        (5, 4, True),
        (5, 5, True),
        (5, 6, True),
        (5, 7, False),
        # The first dynasty has none before it
        (0, 0, True),
        (0, 1, True),
        (0, 2, False),
    ],
)
def test_admission_takes_the_highest_dynasty_and_its_neighbours(
    spec, monkeypatch, dynasty, seated_dynasty, admitted
):
    def seat_count(snapshots, seat_dynasty, slot, validator_index, secret):
        return spec.Uint64(1 if seat_dynasty == seated_dynasty else 0)

    monkeypatch.setattr(spec, "compute_ac_seat_count", seat_count)
    monkeypatch.setattr(spec, "compute_ptc_seat_count", seat_count)
    snapshots = spec.ACSnapshots()
    head_vote = spec.ACVote(
        slot=spec.Slot(10),
        pubkey=spec.XMSSPubkey(),
        supported_node=spec.ForkChoiceNode(
            root=spec.Root(), payload_status=spec.PAYLOAD_STATUS_EMPTY
        ),
        validator_index=spec.ValidatorIndex(0),
        secret=spec.Bytes32(),
    )
    ptc_vote = spec.PTCVote(
        slot=spec.Slot(10),
        validator_index=spec.ValidatorIndex(0),
        beacon_block_root=spec.Root(),
        payload_present=spec.Boolean(value=True),
        blob_data_available=spec.Boolean(value=True),
        secret=spec.Bytes32(),
    )
    # Head votes are also admitted two dynasties below, for the count of a slot
    # under the neighbours of the dynasty before the highest
    two_below = dynasty >= 2 and seated_dynasty == dynasty - 2
    assert spec.has_ac_seat(snapshots, spec.Dynasty(dynasty), head_vote) == (admitted or two_below)
    assert spec.has_ptc_seat(snapshots, spec.Dynasty(dynasty), ptc_vote) == admitted


@pytest.mark.parametrize("rollover", [False, True])
def test_vote_of_the_next_dynasty_is_held_until_its_block_arrives(
    spec, tree, monkeypatch, rollover
):
    # Four dynasties per cycle. The node's highest dynasty is the first of a
    # cycle, or the last one, whose successor reads only the newer snapshot.
    size = spec.HEAD_VOTE_COMMITTEE_SIZE
    monkeypatch.setattr(spec, "HEAD_VOTE_SEATS_PER_DYNASTY", size // 4)
    monkeypatch.setattr(spec, "AC_SNAPSHOT_CYCLE_LENGTH", spec.Uint64(4))
    store, nodes = tree
    store.time_ms = at_slot(spec, 11) + spec.get_head_vote_due_ms() + 1
    slot = spec.Slot(10)
    dynasty = spec.Dynasty(3 if rollover else 0)
    voter = spec.ValidatorIndex(0)
    proof = spec.VRFProof(data=get_vrf_proof(0, slot))

    def seat_counts(snapshots):
        return [
            spec.compute_ac_seat_count(snapshots, spec.Dynasty(d), slot, voter, proof[0])
            for d in range(max(dynasty, 1) - 1, dynasty + 2)
        ]

    # The voter holds one ticket of the newer snapshot and none of the older.
    # Search for a seed that puts the ticket on a seat index that only the next
    # dynasty reads from the newer snapshot.
    snapshots = spec.ACSnapshots()
    snapshots[0] = spec.ACSnapshot(weights=spec.ACWeights(data=[0, 1]))
    for seed in range(64):
        snapshots[1] = spec.ACSnapshot(
            weights=spec.ACWeights(data=[1, int(size) - 1]),
            seed=spec.Bytes32(seed.to_bytes(32, "little")),
        )
        counts = seat_counts(snapshots)
        if counts[-1] > 0 and sum(counts) == counts[-1]:
            break
    assert counts[-1] == 1
    assert sum(counts) == 1
    for state in store.block_states.values():
        add_elected_validator(spec, state)
        state.ac_snapshots = snapshots
        state.dynasty = dynasty

    data = spec.HeadVoteData(
        slot=slot, beacon_block_root=nodes["B"].root, payload_status=spec.PAYLOAD_STATUS_EMPTY
    )
    finalized_state = store.block_states[nodes["F"].root]
    message = spec.HeadVoteMessage(
        validator_index=voter,
        data=data,
        proof=proof,
        signature=spec.get_head_vote_signature(finalized_state, data, 1),
    )
    # The node admits and keeps the vote, which has no seats under its dynasty
    seen = SimpleNamespace(head_vote_validator_slots={})
    spec.validate_head_vote_gossip(seen, store, message, store.time_ms)
    spec.on_head_vote_message(store, message)
    votes = set(store.head_votes[slot])
    assert len(votes) == 1
    assert spec.get_ac_snapshots_and_dynasty(store, slot)[1] == dynasty
    assert spec.count_head_vote_seats(store, votes, slot) == 0

    def transition(post, signed, validate_result):
        post.dynasty = spec.Dynasty(dynasty + 1)
        post.dynasty_start_slot = signed.message.slot

    monkeypatch.setattr(spec, "state_transition", transition)
    # A block of the next dynasty, which has started by the vote's slot, arrives
    block = spec.BeaconBlock(slot=slot, parent_root=nodes["A"].root)
    spec.on_block(store, spec.SignedBeaconBlock(message=block))
    assert spec.get_ac_snapshots_and_dynasty(store, slot)[1] == dynasty + 1
    assert spec.count_head_vote_seats(store, votes, slot) == 1


def test_admitted_vote_is_reweighed_when_dynasty_of_its_slot_advances(spec, tree, monkeypatch):
    store, nodes = tree
    store.time_ms = at_slot(spec, 11) + spec.get_head_vote_due_ms() + 1
    slot = spec.Slot(10)
    state = store.block_states[nodes["F"].root]
    add_elected_validator(spec, state)
    # The voted branch has the same snapshots but no duty for the slot, so its
    # duty lookup gives no seats while the store's snapshots do
    voted_state = state.copy()
    voted_state.previous_dynasty_start_slot = slot + 1
    voted_state.dynasty_start_slot = slot + 1
    store.block_states[nodes["B"].root] = voted_state
    data = spec.HeadVoteData(
        slot=slot, beacon_block_root=nodes["B"].root, payload_status=spec.PAYLOAD_STATUS_EMPTY
    )
    proof = spec.VRFProof(data=get_vrf_proof(0, slot))
    message = spec.HeadVoteMessage(
        validator_index=0,
        data=data,
        proof=proof,
        signature=spec.get_head_vote_signature(voted_state, data, 1),
    )
    assert spec.get_head_vote_seat_count(voted_state, slot, spec.ValidatorIndex(0), proof) == 0
    spec.on_head_vote_message(store, message)
    votes = set(store.head_votes[slot])
    assert len(votes) == 1
    assert spec.count_head_vote_seats(store, votes, slot) == spec.HEAD_VOTE_COMMITTEE_SIZE

    # A higher dynasty on the imported branch decides the tally, not the vote's
    # signed branch, once that dynasty has started by the vote's slot.
    parent = store.block_states[nodes["A"].root] = state.copy()
    parent.ac_snapshots[0] = spec.ACSnapshot()
    for seed in range(32):
        parent.ac_snapshots[1] = spec.ACSnapshot(
            weights=spec.ACWeights(data=[1]), seed=spec.Bytes32(seed.to_bytes(32, "little"))
        )
        draws = spec.compute_ac_snapshot_seat_indices(
            parent.ac_snapshots[1],
            spec.Uint64(1),
            slot,
            message.validator_index,
            proof[0],
            spec.DOMAIN_HEAD_VOTE_COMMITTEE,
            spec.HEAD_VOTE_COMMITTEE_SIZE,
        )
        if 0 in draws:
            break
    assert 0 in draws

    def transition(post, signed, validate_result):
        post.dynasty = spec.Dynasty(1)
        post.dynasty_start_slot = signed.message.slot

    monkeypatch.setattr(spec, "state_transition", transition)
    # On this chain dynasty 1 starts after the vote's slot, which keeps dynasty 0
    block = spec.BeaconBlock(slot=11, parent_root=nodes["A"].root)
    spec.on_block(store, spec.SignedBeaconBlock(message=block))
    assert spec.get_ac_dynasty_state(store).dynasty == 1
    assert spec.get_ac_snapshots_and_dynasty(store, slot)[1] == 0
    assert spec.get_ac_snapshots_and_dynasty(store, spec.Slot(11))[1] == 1
    # On a sibling chain it starts at the vote's slot. The earliest start applies.
    block = spec.BeaconBlock(slot=10, parent_root=nodes["A"].root)
    spec.on_block(store, spec.SignedBeaconBlock(message=block))
    assert spec.get_ac_snapshots_and_dynasty(store, slot)[1] == 1
    # Dynasty 1 draws the seat indices below its boundary from the newer snapshot
    switched = [draw for draw in draws if draw < spec.HEAD_VOTE_SEATS_PER_DYNASTY]
    assert spec.count_head_vote_seats(store, votes, slot) == len(switched)


@pytest.mark.parametrize("larger_first", [False, True])
def test_ac_snapshots_come_from_the_highest_dynasty_and_earliest_start(
    spec, tree, monkeypatch, larger_first
):
    store, nodes = tree
    parent = store.block_states[nodes["A"].root]
    parent.ac_snapshots[0] = spec.ACSnapshot(weights=spec.ACWeights(data=[1]))

    def transition(post, signed, validate_result):
        # Blocks of one dynasty differ in fields the seats do not read
        if signed.message.slot != 9:
            post.dynasty = spec.Dynasty(1)
        post.dynasty_start_slot = signed.message.slot

    monkeypatch.setattr(spec, "state_transition", transition)
    blocks = [spec.BeaconBlock(slot=slot, parent_root=nodes["A"].root) for slot in (10, 11)]
    blocks.sort(key=spec.hash_tree_root, reverse=larger_first)
    # A later block of a lower dynasty does not take over
    blocks.append(spec.BeaconBlock(slot=9, parent_root=nodes["A"].root))
    for block in blocks:
        spec.on_block(store, spec.SignedBeaconBlock(message=block))

    # Dynasty 1 starts at the earliest start slot among its states
    assert spec.get_ac_dynasty_state(store).dynasty_start_slot == 10
    assert spec.get_ac_snapshots_and_dynasty(store, spec.Slot(9)) == (parent.ac_snapshots, 0)
    assert spec.get_ac_snapshots_and_dynasty(store, spec.Slot(10)) == (parent.ac_snapshots, 1)


def test_cross_branch_head_vote_identity(spec, tree):
    store, nodes = tree
    slot = spec.Slot(10)
    store.time_ms = at_slot(spec, slot)
    seen = SimpleNamespace(head_vote_validator_slots={})
    tally = store.block_states[nodes["F"].root]
    for key in (1, 2):
        tally.validators.append(
            spec.Validator(pubkey=spec.xmss.SkToPk(key), vrf_root=get_vrf_root(key - 1))
        )
    tally.ac_snapshots[0] = spec.ACSnapshot(weights=spec.ACWeights(data=[1, 1]))
    for name, index in [("A", 1), ("B", 1), ("A1", 1), ("P", 0)]:
        node = nodes[name]
        store.blocks[node.root].parent_root = nodes["F"].root
        state = tally.copy()
        state.slot = store.blocks[node.root].slot
        store.block_states[node.root] = state
        data = spec.HeadVoteData(
            slot=slot, beacon_block_root=node.root, payload_status=node.payload_status
        )
        message = spec.HeadVoteMessage(
            validator_index=index,
            data=data,
            proof=spec.VRFProof(data=get_vrf_proof(index, data.slot)),
            signature=spec.get_head_vote_signature(state, data, index + 1),
        )
        if name == "A1":
            with pytest.raises(spec.GossipIgnore):
                spec.validate_head_vote_gossip(seen, store, message, store.time_ms)
        else:
            spec.validate_head_vote_gossip(seen, store, message, store.time_ms)
        spec.on_head_vote_message(store, message)
    infinite = spec.INFINITE_TIME_MS
    votes, _ = spec.get_head_votes_by_cutoff(store, slot, infinite, infinite)
    assert {vote.supported_node for vote in votes} == {nodes["P"], nodes["A"], nodes["B"]}
    equivocator = spec.XMSSPubkey(spec.xmss.SkToPk(2))
    assert spec.get_equivocating_pubkeys(votes) == {equivocator}
    # Votes are weighed with the store's current snapshots at use, not at receipt
    for block_state in store.block_states.values():
        block_state.ac_snapshots[0].weights = spec.ACWeights(data=[0, 1])
    assert (
        spec.count_head_vote_seats(store, {v for v in votes if v.pubkey != equivocator}, slot) == 0
    )
    assert spec.count_head_vote_seats(store, votes, slot) == spec.HEAD_VOTE_COMMITTEE_SIZE


@pytest.mark.parametrize(
    ("block_slot", "status"), [(11, 0), (11, 1), (11, 2), (4, 2), (4, 0), (12, 2), (12, 0)]
)
def test_resolution_enforces_vote_slot_payload_status(spec, tree, monkeypatch, block_slot, status):
    store, nodes = tree
    monkeypatch.setattr(spec, "config", spec.config._replace(EIP8453_FORK_EPOCH=0))
    store.time_ms = at_slot(spec, 11) + 1
    store.blocks[nodes["A1"].root].slot = spec.Slot(block_slot)
    for state in store.block_states.values():
        add_elected_validator(spec, state)
    data = spec.HeadVoteData(slot=11, beacon_block_root=nodes["A1"].root, payload_status=status)
    state = store.block_states[nodes["F"].root]
    message = spec.HeadVoteMessage(
        validator_index=0,
        data=data,
        signature=spec.get_head_vote_signature(state, data, 1),
        proof=spec.VRFProof(data=get_vrf_proof(0, data.slot)),
    )
    # Any head is admitted. It resolves only if it is no later than the vote and
    # its payload status fits its slot; a later head stays unresolved.
    spec.on_head_vote_message(store, message)
    held = held_votes(spec, store, [message])
    assert list(store.head_votes[11]) == held
    valid = block_slot <= 11 and (block_slot == 11) == (status == spec.PAYLOAD_STATUS_PENDING)
    infinite = spec.INFINITE_TIME_MS
    _, support = spec.get_head_votes_by_cutoff(store, spec.Slot(11), infinite, infinite)
    assert support == (set(held) if valid else set())
    assert store.latest_confirmed == spec.get_fg_frame(store).finalized_node
    assert not store.locks


@pytest.mark.parametrize("block_slot", [10, 11])
@pytest.mark.parametrize("status", [0, 1, 2])
@pytest.mark.parametrize("block_first", [False, True])
def test_vote_resolution_enforces_status_in_both_arrival_orders(
    spec, tree, block_slot, status, block_first
):
    store, nodes = tree
    store.time_ms = at_slot(spec, 11) + 1
    root = nodes["A1"].root
    store.blocks[root].slot = spec.Slot(block_slot)
    store.payloads[root] = spec.ExecutionPayloadEnvelope()
    store.payload_receipt_times[root] = store.time_ms
    for state in store.block_states.values():
        add_elected_validator(spec, state)
    data = spec.HeadVoteData(slot=11, beacon_block_root=root, payload_status=status)
    state = store.block_states[nodes["F"].root]
    message = spec.HeadVoteMessage(
        validator_index=0,
        data=data,
        signature=spec.get_head_vote_signature(state, data, 1),
        proof=spec.VRFProof(data=get_vrf_proof(0, data.slot)),
    )
    valid = (block_slot == 11) == (status == spec.PAYLOAD_STATUS_PENDING)
    if not block_first:
        block = store.blocks.pop(root)
        post_state = store.block_states.pop(root)
        spec.on_head_vote_message(store, message)
        infinite = spec.INFINITE_TIME_MS
        assert not spec.get_head_votes_by_cutoff(store, spec.Slot(11), infinite, infinite)[1]
        store.blocks[root] = block
        store.block_states[root] = post_state
        store.block_receipt_times[root] = store.time_ms + 1
    spec.on_head_vote_message(store, message)
    held = set(held_votes(spec, store, [message]))
    expected = held if valid else set()
    infinite = spec.INFINITE_TIME_MS
    assert spec.get_head_votes_by_cutoff(store, spec.Slot(11), infinite, infinite)[1] == expected
    proposal = store.blocks[nodes["B1"].root]
    proposal.slot = spec.Slot(12)
    proposal.body.head_vote_declarations.append(
        spec.HeadVoteDeclaration(
            validator_index=message.validator_index, beacon_block_root=root, payload_status=status
        )
    )
    proposal.body.head_vote_support_bits.append(True)
    subtree = finalized_subtree(spec, store)
    votes, support = spec.get_merged_head_votes(store, subtree, spec.Slot(12))
    assert votes == held
    assert support == expected


def test_slow_lock_does_not_require_fast_threshold(spec, tree):
    store, nodes = tree
    store.saved_confirmations = dict.fromkeys(range(10, 41), nodes["A"])
    store.time_ms = at_slot(spec, 42) + spec.get_support_cutoff_ms()
    vote(spec, store, nodes["A"], 0, slot=41)
    spec.update_confirmation(store, spec.Slot(41))
    assert store.locks == {lock(spec, nodes["A"], slot=41, fast=False, expiry=73)}
