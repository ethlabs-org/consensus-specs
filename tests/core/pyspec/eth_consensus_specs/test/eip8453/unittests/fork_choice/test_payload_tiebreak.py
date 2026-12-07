"""The PTC decides the previous slot's payload, for the proposer and the voters."""

from dataclasses import replace
from importlib import import_module

import pytest

from eth_consensus_specs.test import context
from eth_consensus_specs.test.eip8453.unittests.fork_choice.test_locks import (
    at_slot,
    patch_synthetic_seats,
    vote,
)

pytestmark = pytest.mark.usefixtures("fake_xmss")

X_SLOT = 10
SLOT = 11


@pytest.fixture
def spec(preset, monkeypatch):
    spec = import_module(f"eth_consensus_specs.eip8453.{context.DEFAULT_TEST_PRESET}")
    monkeypatch.setattr(spec, "config", spec.config._replace(EIP8453_FORK_EPOCH=0))
    patch_synthetic_seats(spec, monkeypatch)
    return spec


def add_block(spec, store, name, parent, slot, parent_full=False):
    root = spec.Root(bytes([len(store.blocks) + 1]) * 32)
    block = spec.BeaconBlock(slot=slot, parent_root=parent or spec.Root())
    bid = block.body.signed_execution_payload_bid.message
    bid.block_hash = root
    if parent_full:
        bid.parent_block_hash = store.blocks[
            parent
        ].body.signed_execution_payload_bid.message.block_hash
    store.blocks[root] = block
    store.block_states[root] = spec.BeaconState(slot=SLOT)
    store.block_receipt_times[root] = store.time_ms
    return root


def make_store(spec):
    store = spec.Store(
        time_ms=spec.Uint64(0),
        genesis_time_ms=spec.Uint64(0),
        justified_checkpoint=spec.HeightCheckpoint(),
        finalized_checkpoint=spec.HeightCheckpoint(),
        blocks={},
        block_states={},
        payloads={},
        max_height=spec.Height(0),
        deep_since_ms=spec.Uint64(0),
        block_receipt_times={},
        payload_receipt_times={},
        latest_confirmed=spec.ForkChoiceNode(
            root=spec.Root(), payload_status=spec.PAYLOAD_STATUS_PENDING
        ),
        saved_confirmations={},
        locks=set(),
        head_votes={},
        head_vote_receipt_times={},
    )
    f_root = add_block(spec, store, "F", None, 0)
    store.finalized_checkpoint = store.justified_checkpoint = spec.HeightCheckpoint(root=f_root)
    # Validator 0, the proposer of every synthetic block, is every slot's elected proposer
    store.block_states[f_root].ac_snapshots[0] = spec.ACSnapshot(weights=spec.ACWeights(data=[1]))
    store.latest_confirmed = spec.ForkChoiceNode(
        root=f_root, payload_status=spec.PAYLOAD_STATUS_PENDING
    )
    # Block X with a verified payload
    x_root = add_block(spec, store, "X", f_root, X_SLOT)
    store.payloads[x_root] = spec.ExecutionPayloadEnvelope(beacon_block_root=x_root)
    store.payload_receipt_times[x_root] = spec.Uint64(0)
    # One head vote for X in its own slot makes it the head
    vote(
        spec,
        store,
        spec.ForkChoiceNode(root=x_root, payload_status=spec.PAYLOAD_STATUS_PENDING),
        0,
        slot=X_SLOT,
    )
    return store, x_root


def ptc_message(spec, root, validator, timely, seat_count=1):
    # Synthetic PTC secrets encode their seat count in the low eight bytes
    proof = spec.VRFProof()
    proof[0] = spec.Bytes32(seat_count.to_bytes(32, "little"))
    return spec.PayloadAttestationMessage(
        validator_index=validator,
        data=spec.PayloadAttestationData(
            beacon_block_root=root,
            slot=X_SLOT,
            payload_present=timely,
            blob_data_available=timely,
        ),
        proof=proof,
    )


def ptc_vote(spec, store, root, validator, timely, late=False, seat_count=1):
    freeze = at_slot(spec, X_SLOT) + spec.get_view_freeze_ms()
    store.time_ms = freeze if late else at_slot(spec, X_SLOT) + 1
    spec.record_ptc_message(store, ptc_message(spec, root, validator, timely, seat_count))


# (validator, timely, late) votes of the PTC for X
CASES = {
    # A majority of 3 of 5 participants, one of them received after the view
    # freeze. It counts for the voters because the proposal binds the payload.
    "a_ptc_positive": [
        (0, True, False),
        (1, True, False),
        (2, True, True),
        (3, False, False),
        (4, False, False),
    ],
    # Validator 3 equivocates: without a FULL binding its pair counts against
    # the payload, so 2 timely of 4 participants is a tie
    "b_ptc_negative_with_proposal": [
        (0, True, False),
        (1, True, False),
        (2, False, False),
        (3, True, False),
        (3, False, False),
    ],
    "c_ptc_negative_no_proposal": [(0, True, False), (1, False, False), (2, False, False)],
}


@pytest.mark.parametrize("case", list(CASES))
def test_previous_slot_payload_follows_ptc_majority(spec, case):
    store, x_root = make_store(spec)
    for validator, timely, late in CASES[case]:
        ptc_vote(spec, store, x_root, validator, timely, late)
    full = spec.ForkChoiceNode(root=x_root, payload_status=spec.PAYLOAD_STATUS_FULL)
    empty = spec.ForkChoiceNode(root=x_root, payload_status=spec.PAYLOAD_STATUS_EMPTY)
    expected = full if case == "a_ptc_positive" else empty

    # The proposer of the next slot binds the payload status on every PTC vote
    # it holds
    store.time_ms = at_slot(spec, SLOT)
    head, _, _ = spec.get_ac_proposal(store)
    assert head == expected

    if case == "c_ptc_negative_no_proposal":
        # Without a proposal voters are not ready early, and vote EMPTY at the deadline
        store.time_ms = at_slot(spec, SLOT) + 1
        assert spec.get_ac_vote_head(store) is None
        store.time_ms = at_slot(spec, SLOT) + spec.get_head_vote_due_ms()
        assert spec.get_ac_vote_head(store) == empty
        return

    # The proposal builds on the bound status
    store.time_ms = at_slot(spec, SLOT) + 1
    y_root = add_block(spec, store, "Y", x_root, SLOT, parent_full=head == full)
    y = spec.ForkChoiceNode(root=y_root, payload_status=spec.PAYLOAD_STATUS_PENDING)

    # Voters count their own PTC votes against the proposal's binding, agree
    # with the proposer and vote for its block before the deadline
    assert spec.get_ac_vote_head(store) == y
    assert spec.get_head(store).root == y_root


def build_vrf_proof(spec, secret, leaf_index):
    # A VRF tree that commits to ``secret`` at ``leaf_index``, with arbitrary
    # siblings. Returns the proof and the tree's root.
    branch = [spec.Bytes32(spec.sha256(b"sibling" + bytes([height]))) for height in range(31)]
    value = spec.compute_vrf_leaf(secret, spec.Uint64(leaf_index))
    for height, sibling in enumerate(branch):
        if leaf_index // 2**height % 2:
            value = spec.keccak256(sibling + value)
        else:
            value = spec.keccak256(value + sibling)
    return spec.VRFProof(data=[secret, *branch]), spec.Root(value)


def test_ptc_opening_uses_its_own_leaf(spec):
    state = spec.BeaconState()
    secret = spec.Bytes32(b"\x07" * 32)
    ptc_proof, ptc_root = build_vrf_proof(spec, secret, spec.compute_ptc_vrf_leaf_index(X_SLOT))
    head_proof, head_root = build_vrf_proof(spec, secret, X_SLOT)
    state.validators.append(spec.Validator(vrf_root=ptc_root))
    state.validators.append(spec.Validator(vrf_root=head_root))
    ptc_index, head_index = spec.ValidatorIndex(0), spec.ValidatorIndex(1)
    assert spec.is_valid_ptc_vrf_proof(state, ptc_index, X_SLOT, ptc_proof)
    # The head vote and RANDAO opening of the slot opens a different leaf
    assert not spec.is_valid_vrf_proof(state, ptc_index, X_SLOT, ptc_proof)
    assert spec.is_valid_vrf_proof(state, head_index, X_SLOT, head_proof)
    assert not spec.is_valid_ptc_vrf_proof(state, head_index, X_SLOT, head_proof)
    # Head votes and RANDAO cannot open the upper half, even at the PTC leaf's index
    upper_slot = spec.Slot(spec.compute_ptc_vrf_leaf_index(X_SLOT))
    assert not spec.is_valid_vrf_proof(state, ptc_index, upper_slot, ptc_proof)


def test_ptc_seats_are_drawn_apart_from_head_vote_seats(spec):
    # A weight share of 1/3 gives a fractional expected seat count, so the seat
    # count depends on each lottery's own draw
    snapshots = spec.ACSnapshots()
    snapshots[0] = snapshots[1] = spec.ACSnapshot(weights=spec.ACWeights(data=[1, 2]))
    index = spec.ValidatorIndex(0)
    counts = []
    for seed in range(16):
        # Secrets with nonzero high bytes are real draws, not synthetic seats
        secret = spec.Bytes32(spec.sha256(bytes([seed])))
        slot = spec.Slot(X_SLOT)
        head = spec.compute_ac_seat_count(snapshots, spec.Dynasty(0), slot, index, secret)
        ptc = spec.compute_ptc_seat_count(snapshots, spec.Dynasty(0), slot, index, secret)
        counts.append((int(head), int(ptc)))
    floor = int(spec.PTC_SIZE) // 3
    assert all(ptc in (floor, floor + 1) for _, ptc in counts)
    # The same secret wins different seat counts in the two lotteries
    assert any(head != ptc for head, ptc in counts)


def test_payload_decision_counts_ptc_seats(spec):
    store, x_root = make_store(spec)
    # One timely member with three seats outweighs two late members with one
    # seat each. The equivocator's two seats count only against the payload.
    ptc_vote(spec, store, x_root, 0, timely=True, seat_count=3)
    ptc_vote(spec, store, x_root, 1, timely=False)
    ptc_vote(spec, store, x_root, 2, timely=False)
    store.time_ms = at_slot(spec, SLOT)
    assert spec.should_extend_payload(
        store, x_root, is_full_bound=False, cutoff_ms=spec.INFINITE_TIME_MS
    )
    ptc_vote(spec, store, x_root, 3, timely=True, seat_count=2)
    ptc_vote(spec, store, x_root, 3, timely=False, seat_count=2)
    store.time_ms = at_slot(spec, SLOT)
    assert not spec.should_extend_payload(
        store, x_root, is_full_bound=False, cutoff_ms=spec.INFINITE_TIME_MS
    )


@pytest.mark.parametrize("earlier", [False, True])
def test_voter_weighs_ptc_seats_in_the_dynasty_of_its_walk(spec, monkeypatch, earlier):
    store, x_root = make_store(spec)
    # Every state is at dynasty 1, except that of a sibling of X at dynasty 2,
    # which has started. That block arrives at the view freeze of X's slot.
    view_freeze_ms = at_slot(spec, X_SLOT) + spec.get_view_freeze_ms()
    late_root = add_block(spec, store, "L", store.finalized_checkpoint.root, X_SLOT - 1)
    for state in store.block_states.values():
        state.dynasty = spec.Dynasty(1)
    store.block_states[late_root].dynasty = spec.Dynasty(2)
    store.block_receipt_times[late_root] = view_freeze_ms

    # Validator 0 is seated only in dynasty 1, validator 1 only in dynasty 2
    def ptc_seat_count(snapshots, seat_dynasty, slot, validator_index, secret):
        return spec.Uint64(1 if seat_dynasty == 1 + int(validator_index) else 0)

    monkeypatch.setattr(spec, "compute_ptc_seat_count", ptc_seat_count)
    ptc_vote(spec, store, x_root, 0, timely=True)
    ptc_vote(spec, store, x_root, 1, timely=False)
    store.time_ms = at_slot(spec, SLOT)
    fg_frame = spec.get_fg_frame(store)
    votes, support = spec.get_merged_head_votes(store, fg_frame.tree, spec.Slot(SLOT))
    if earlier:
        store = replace(store, dynasty_cutoff_ms=view_freeze_ms)
    head, _ = spec.prepare_head_vote(store, fg_frame, votes, support, spec.Slot(SLOT))
    # Only the walk under the blocks received before the freeze, which give X's
    # slot dynasty 1, extends the payload
    status = spec.PAYLOAD_STATUS_FULL if earlier else spec.PAYLOAD_STATUS_EMPTY
    assert head == spec.ForkChoiceNode(root=x_root, payload_status=status)


def test_payload_decision_weighs_ptc_seats_in_the_dynasty_of_the_payload_slot(spec, monkeypatch):
    store, x_root = make_store(spec)
    # Dynasty 2 starts in the slot after X's, so X's slot still has dynasty 1
    for state in store.block_states.values():
        state.dynasty = spec.Dynasty(2)
        state.dynasty_start_slot = spec.Slot(SLOT)
    assert spec.get_ac_snapshots_and_dynasty(store, spec.Slot(X_SLOT))[1] == 1
    assert spec.get_ac_snapshots_and_dynasty(store, spec.Slot(SLOT))[1] == 2

    # Validator 0 is seated only in dynasty 1, validator 1 only in dynasty 2
    def ptc_seat_count(snapshots, seat_dynasty, slot, validator_index, secret):
        return spec.Uint64(1 if seat_dynasty == 1 + int(validator_index) else 0)

    monkeypatch.setattr(spec, "compute_ptc_seat_count", ptc_seat_count)
    ptc_vote(spec, store, x_root, 0, timely=True)
    ptc_vote(spec, store, x_root, 1, timely=False)
    store.time_ms = at_slot(spec, SLOT)
    assert spec.should_extend_payload(
        store, x_root, is_full_bound=False, cutoff_ms=spec.INFINITE_TIME_MS
    )


@pytest.mark.parametrize("seat_count", [0, 1])
def test_ptc_vote_for_unknown_block_counts_against_payload(spec, seat_count):
    store, x_root = make_store(spec)
    ptc_vote(spec, store, x_root, 0, timely=True)
    unknown = spec.Root(b"\x99" * 32)
    message = ptc_message(spec, unknown, 1, timely=True, seat_count=seat_count)
    proof, vrf_root = build_vrf_proof(
        spec, message.proof[0], spec.compute_ptc_vrf_leaf_index(X_SLOT)
    )
    message.proof = proof
    finalized_state = store.block_states[store.finalized_checkpoint.root]
    finalized_state.validators.append(spec.Validator())
    finalized_state.validators.append(spec.Validator(pubkey=spec.xmss.SkToPk(1), vrf_root=vrf_root))
    message.signature = spec.get_payload_attestation_message_signature(finalized_state, message, 1)
    store.time_ms = at_slot(spec, X_SLOT) + 1
    spec.on_payload_attestation_message(store, message)

    held = {vote.beacon_block_root for vote in store.ptc_votes[X_SLOT]}
    # A seated vote is held although its block is unknown, and ties the payload
    assert (unknown in held) == (seat_count > 0)
    store.time_ms = at_slot(spec, SLOT)
    no_cutoff = spec.INFINITE_TIME_MS
    assert spec.should_extend_payload(store, x_root, is_full_bound=False, cutoff_ms=no_cutoff) == (
        seat_count == 0
    )


@pytest.mark.parametrize("is_full_bound", [False, True])
def test_ptc_count_follows_the_binding(spec, is_full_bound):
    store, x_root = make_store(spec)
    ptc_vote(spec, store, x_root, 0, timely=True)
    # A late single vote for the payload counts only on the bound side
    ptc_vote(spec, store, x_root, 1, timely=True, late=True)
    ptc_vote(spec, store, x_root, 2, timely=False)
    # A pair counts for the bound side
    ptc_vote(spec, store, x_root, 3, timely=True)
    ptc_vote(spec, store, x_root, 3, timely=False)
    # A late single vote against the payload counts only without a binding
    ptc_vote(spec, store, x_root, 4, timely=False, late=True)
    store.time_ms = at_slot(spec, SLOT)
    freeze = at_slot(spec, X_SLOT) + spec.get_view_freeze_ms()
    extends = spec.should_extend_payload(
        store, x_root, is_full_bound=is_full_bound, cutoff_ms=freeze
    )
    # Bound: 0, 1 and 3 for, 2 against. Unbound: 0 for, 2, 3 and 4 against.
    assert extends == is_full_bound
    # The proposer counts every vote it holds, with pairs against: 2 for, 3 against
    assert not spec.should_extend_payload(
        store, x_root, is_full_bound=False, cutoff_ms=spec.INFINITE_TIME_MS
    )


@pytest.mark.parametrize("bound", [False, True])
def test_fresh_full_after_the_freeze_needs_the_binding(spec, bound):
    store, x_root = make_store(spec)
    for validator in range(3):
        ptc_vote(spec, store, x_root, validator, timely=True)
    # The payload is verified only after the view freeze
    freeze = at_slot(spec, X_SLOT) + spec.get_view_freeze_ms()
    store.payload_receipt_times[x_root] = freeze
    full = spec.ForkChoiceNode(root=x_root, payload_status=spec.PAYLOAD_STATUS_FULL)
    full_bound_root = x_root if bound else None
    assert spec.is_fresh_full_ready(store, full, spec.Slot(SLOT), full_bound_root) == bound
    empty = spec.ForkChoiceNode(root=x_root, payload_status=spec.PAYLOAD_STATUS_EMPTY)
    assert spec.is_fresh_full_ready(store, empty, spec.Slot(SLOT), None)
    # Without a proposal the voter cannot walk into the late payload
    if not bound:
        store.time_ms = at_slot(spec, SLOT) + spec.get_head_vote_due_ms()
        assert spec.get_ac_vote_head(store) == empty


@pytest.mark.parametrize("is_full_bound", [False, True])
@pytest.mark.parametrize("late", [False, True])
def test_single_vote_against_the_binding_needs_to_be_timely(spec, is_full_bound, late):
    store, x_root = make_store(spec)
    freeze = at_slot(spec, X_SLOT) + spec.get_view_freeze_ms()
    # One timely vote on each side, and a third vote against the bound side
    ptc_vote(spec, store, x_root, 0, timely=True)
    ptc_vote(spec, store, x_root, 1, timely=False)
    ptc_vote(spec, store, x_root, 2, timely=not is_full_bound, late=late)
    store.time_ms = at_slot(spec, SLOT)
    extends = spec.should_extend_payload(
        store, x_root, is_full_bound=is_full_bound, cutoff_ms=freeze
    )
    # A late vote against the bound side is ignored, leaving the tie to the
    # bound side, which wins only for the payload
    if late:
        assert not extends
    else:
        assert extends == (not is_full_bound)


@pytest.mark.parametrize("fallback", [False, True])
def test_voter_does_not_walk_into_late_unbound_payload(spec, fallback):
    store, x_root = make_store(spec)
    for validator in range(3):
        ptc_vote(spec, store, x_root, validator, timely=True)
    freeze = at_slot(spec, X_SLOT) + spec.get_view_freeze_ms()
    # The payload is verified only after the view freeze
    store.payload_receipt_times[x_root] = freeze
    store.time_ms = at_slot(spec, SLOT) + 1
    if fallback:
        # Every block arrives after the freeze, so the voter walks the full FG
        # tree. A lock on X starts the walk at X's payload decision.
        for root in store.blocks:
            store.block_receipt_times[root] = freeze
        x = spec.ForkChoiceNode(root=x_root, payload_status=spec.PAYLOAD_STATUS_PENDING)
        store.locks = {
            spec.ACLock(
                node=x, vote_slot=spec.Slot(X_SLOT), fast=True, expiry_slot=spec.Slot(SLOT + 2)
            )
        }
    else:
        # Two proposals, one on each payload status, put X's full node in the
        # voter subtree but bind nothing
        add_block(spec, store, "Y", x_root, SLOT, parent_full=True)
        add_block(spec, store, "Z", x_root, SLOT)
    store.time_ms = at_slot(spec, SLOT) + spec.get_head_vote_due_ms()
    full = spec.ForkChoiceNode(root=x_root, payload_status=spec.PAYLOAD_STATUS_FULL)
    head = spec.get_ac_vote_head(store)
    # The PTC majority alone would choose the payload
    assert spec.should_extend_payload(store, x_root, is_full_bound=False, cutoff_ms=freeze)
    assert head != full
    assert not spec.is_ancestor(store, head, full)


@pytest.mark.parametrize(("seated_dynasty", "held"), [(1, True), (2, False)])
def test_ptc_vote_of_the_next_dynasty_is_held(spec, monkeypatch, seated_dynasty, held):
    store, x_root = make_store(spec)
    assert spec.get_ac_dynasty_state(store).dynasty == 0

    def ptc_seat_count(snapshots, seat_dynasty, slot, validator_index, secret):
        return spec.Uint64(1 if seat_dynasty == seated_dynasty else 0)

    monkeypatch.setattr(spec, "compute_ptc_seat_count", ptc_seat_count)
    message = ptc_message(spec, x_root, 1, timely=True)
    proof, vrf_root = build_vrf_proof(
        spec, message.proof[0], spec.compute_ptc_vrf_leaf_index(X_SLOT)
    )
    message.proof = proof
    finalized_state = store.block_states[store.finalized_checkpoint.root]
    finalized_state.validators.append(spec.Validator())
    finalized_state.validators.append(spec.Validator(pubkey=spec.xmss.SkToPk(1), vrf_root=vrf_root))
    message.signature = spec.get_payload_attestation_message_signature(finalized_state, message, 1)
    store.time_ms = at_slot(spec, X_SLOT) + 1
    spec.on_payload_attestation_message(store, message)

    # A vote seated only under the dynasty after the node's highest is kept
    # for when the block that raises the dynasty arrives
    assert (X_SLOT in store.ptc_votes) == held


def test_voter_takes_frozen_full_when_empty_is_not_viable(spec):
    store, x_root = make_store(spec)
    freeze = at_slot(spec, X_SLOT) + spec.get_view_freeze_ms()
    # The payload is verified only after the freeze, and no proposal binds it
    store.payload_receipt_times[x_root] = freeze
    store.time_ms = at_slot(spec, SLOT) + 1
    y_root = add_block(spec, store, "Y", x_root, SLOT, parent_full=True)
    z_root = add_block(spec, store, "Z", x_root, SLOT, parent_full=True)
    # Only the two proposals are viable, so X's empty node is not
    store.max_height = spec.Height(2)
    for root in [y_root, z_root]:
        store.block_states[root].target_checkpoint.height = spec.Height(2)
    store.time_ms = at_slot(spec, SLOT) + spec.get_head_vote_due_ms()
    frame = spec.get_fg_frame(store)
    viable = spec.get_viable_subtree(store, frame, frame.tree)
    full = spec.ForkChoiceNode(root=x_root, payload_status=spec.PAYLOAD_STATUS_FULL)
    empty = spec.ForkChoiceNode(root=x_root, payload_status=spec.PAYLOAD_STATUS_EMPTY)
    assert full in viable
    assert empty not in viable
    assert not spec.is_fresh_full_ready(store, full, spec.Slot(SLOT), None)
    # The full node is the only status, so the walk goes through it to a proposal
    head = spec.get_ac_vote_head(store)
    assert head.root in (y_root, z_root)


def test_frozen_full_exception_reads_the_voter_tree(spec):
    store, x_root = make_store(spec)
    freeze = at_slot(spec, X_SLOT) + spec.get_view_freeze_ms()
    # X and its payload arrive after the freeze. X's empty node is viable in the
    # full tree but outside the voter's tree, which keeps X only as an ancestor
    # of the two unbound proposals on its payload.
    store.block_receipt_times[x_root] = freeze
    store.payload_receipt_times[x_root] = freeze
    store.time_ms = at_slot(spec, SLOT) + 1
    y_root = add_block(spec, store, "Y", x_root, SLOT, parent_full=True)
    z_root = add_block(spec, store, "Z", x_root, SLOT, parent_full=True)
    # X and the proposals are viable heads and F is not, so the walk may enter X
    # without votes
    store.max_height = spec.Height(2)
    store.block_states[x_root].target_checkpoint.height = spec.Height(1)
    for root in [y_root, z_root]:
        store.block_states[root].target_checkpoint.height = spec.Height(2)
    store.time_ms = at_slot(spec, SLOT) + spec.get_head_vote_due_ms()
    frame = spec.get_fg_frame(store)
    empty = spec.ForkChoiceNode(root=x_root, payload_status=spec.PAYLOAD_STATUS_EMPTY)
    assert empty in spec.get_viable_subtree(store, frame, frame.tree)
    assert empty not in spec.get_voter_subtree(store, frame.tree, spec.Slot(SLOT))
    head = spec.get_ac_vote_head(store)
    assert head.root in (y_root, z_root)
