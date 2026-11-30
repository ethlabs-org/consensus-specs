"""The PTC decides the previous slot's payload, for the proposer and the voters."""

from importlib import import_module

import pytest

from eth_consensus_specs.test import context
from eth_consensus_specs.test.eip8453.unittests.fork_choice.test_locks import at_slot, vote

pytestmark = pytest.mark.usefixtures("fake_xmss")

X_SLOT = 10
SLOT = 11


@pytest.fixture
def spec(preset, monkeypatch):
    spec = import_module(f"eth_consensus_specs.eip8453.{context.DEFAULT_TEST_PRESET}")
    monkeypatch.setattr(spec, "config", spec.config._replace(EIP8453_FORK_EPOCH=0))
    # Head votes carry their seat count in place of a VRF opening
    compute_seat_count = spec.compute_ac_vote_seat_count

    def vote_seat_count(state, vote):
        if vote.pubkey == spec.XMSSPubkey(int(vote.validator_index).to_bytes(32, "little")):
            return spec.bytes_to_uint64(vote.secret[:8])
        return compute_seat_count(state, vote)

    monkeypatch.setattr(spec, "compute_ac_vote_seat_count", vote_seat_count)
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
        proposer_boost_root=spec.Root(),
        blocks={},
        block_states={},
        payloads={},
        payload_timeliness_vote={},
        payload_data_availability_vote={},
        max_height=spec.Height(0),
        deep_since_ms=spec.Uint64(0),
        block_receipt_times={},
        payload_receipt_times={},
        latest_confirmed=spec.ForkChoiceNode(
            root=spec.Root(), payload_status=spec.PAYLOAD_STATUS_PENDING
        ),
        saved_confirmations={},
        locks=set(),
        head_vote_messages={},
        head_vote_message_receipt_times={},
        validated_head_votes={},
    )
    f_root = add_block(spec, store, "F", None, 0)
    store.finalized_checkpoint = store.justified_checkpoint = spec.HeightCheckpoint(root=f_root)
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


def ptc_vote(spec, store, root, validator, timely, late=False):
    freeze = at_slot(spec, X_SLOT) + spec.get_view_freeze_ms()
    store.time_ms = freeze if late else at_slot(spec, X_SLOT) + 1
    spec.record_ptc_message(
        store,
        spec.PayloadAttestationMessage(
            validator_index=validator,
            data=spec.PayloadAttestationData(
                beacon_block_root=root,
                slot=X_SLOT,
                payload_present=timely,
                blob_data_available=timely,
            ),
        ),
    )


# (validator, timely, late) ballots of the PTC for X
CASES = {
    # A timely majority of 3 of 5 participants, one of them received after the
    # view freeze, so voters need the proposer's declaration of it
    "a_ptc_positive": [
        (0, True, False),
        (1, True, False),
        (2, True, True),
        (3, False, False),
        (4, False, False),
    ],
    # Validator 3 equivocates: it counts as a participant and never as timely,
    # so 2 timely of 4 participants is a tie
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

    # The proposer of the next slot binds the payload status on its live view
    # and declares every PTC vote it holds
    store.time_ms = at_slot(spec, SLOT)
    head, _, _ = spec.get_ac_proposal(store)
    assert head == expected
    declarations = spec.get_ac_ptc_declarations(store)
    assert len(declarations) == len(CASES[case])

    if case == "c_ptc_negative_no_proposal":
        # Without a proposal voters are not ready early, and vote EMPTY at the deadline
        store.time_ms = at_slot(spec, SLOT) + 1
        assert spec.get_ac_vote_head(store) is None
        store.time_ms = at_slot(spec, SLOT) + spec.get_head_vote_due_ms()
        assert spec.get_ac_vote_head(store) == empty
        return

    # The proposal builds on the bound status and carries the declarations
    store.time_ms = at_slot(spec, SLOT) + 1
    y_root = add_block(spec, store, "Y", x_root, SLOT, parent_full=head == full)
    store.blocks[y_root].body.ptc_vote_declarations = declarations
    y = spec.ForkChoiceNode(root=y_root, payload_status=spec.PAYLOAD_STATUS_PENDING)

    # Voters merge the declarations with their frozen view, agree with the
    # proposer and vote for its block before the deadline
    assert spec.get_ac_vote_head(store) == y
    assert spec.get_head(store).root == y_root
