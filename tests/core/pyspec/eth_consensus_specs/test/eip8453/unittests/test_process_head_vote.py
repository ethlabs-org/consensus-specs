"""Signed payment votes and unsigned head vote declarations."""

from importlib import import_module
from itertools import islice

import pytest

from eth_consensus_specs.test import context
from eth_consensus_specs.test.helpers.block import build_empty_block
from eth_consensus_specs.test.helpers.genesis import create_genesis_state
from eth_consensus_specs.test.helpers.keys import get_vrf_proof, privkeys

pytestmark = pytest.mark.usefixtures("fake_xmss")


@pytest.fixture
def spec(preset, monkeypatch):
    spec = import_module(f"eth_consensus_specs.eip8453.{context.DEFAULT_TEST_PRESET}")
    config = {**spec.config._asdict(), "EIP8453_FORK_EPOCH": spec.Epoch(0)}
    monkeypatch.setattr(spec, "config", spec.config.__class__(**config))
    return spec


@pytest.fixture
def state(spec):
    pq = import_module(f"eth_consensus_specs.pq.{context.DEFAULT_TEST_PRESET}")
    balances = [pq.MAX_EFFECTIVE_BALANCE] * (2 * spec.HEAD_VOTE_PAYMENT_TARGET)
    pre = create_genesis_state(pq, balances, pq.MAX_EFFECTIVE_BALANCE)
    state = spec.upgrade_to_eip8453(pre)
    spec.process_slots(state, spec.Slot(3))
    return state


def elected_messages(spec, state, data):
    for raw_index in range(len(state.validators)):
        index = spec.ValidatorIndex(raw_index)
        proof = spec.VRFProof(data=get_vrf_proof(index, data.slot))
        if spec.get_head_vote_seat_count(state, data.slot, index, proof) > 0:
            yield spec.HeadVoteMessage(
                validator_index=index,
                data=data,
                signature=spec.get_head_vote_signature(state, data, privkeys[index]),
                proof=proof,
            )


def signed_vote(spec, state, slot, payload_status=None, count=2):
    data = spec.HeadVoteData(
        slot=slot,
        beacon_block_root=spec.get_block_root_at_slot(state, spec.Slot(slot)),
        payload_status=spec.PAYLOAD_STATUS_EMPTY if payload_status is None else payload_status,
    )
    messages = list(islice(elected_messages(spec, state, data), count))
    return spec.get_aggregate_head_vote(state, messages)


def prove_head_votes(spec, state, votes):
    # The block's proof of the signatures of its head votes, in order
    statements = [spec.get_head_vote_statement(state, vote) for vote in votes]
    signatures = [
        [
            spec.get_head_vote_signature(state, vote.data, privkeys[credential.validator_index])
            for credential in vote.credentials
        ]
        for vote in votes
    ]
    return spec.stark_prove_aggregates(statements, signatures)


def test_ac_snapshot_cycle_preset_bounds(spec):
    size = spec.HEAD_VOTE_COMMITTEE_SIZE
    rate = spec.HEAD_VOTE_SEATS_PER_DYNASTY
    assert 1 <= rate <= size // 2
    assert size % rate == 0
    assert spec.AC_SNAPSHOT_CYCLE_LENGTH == size // rate >= 2


@pytest.mark.parametrize("cycle_position", ["first_switch", "last", "rollover", "after_rollover"])
def test_quarantine_counts_the_same_seats_under_adjacent_dynasties(spec, cycle_position):
    cycle_length = int(spec.AC_SNAPSHOT_CYCLE_LENGTH)
    dynasty = spec.Dynasty(
        {
            "first_switch": 1,
            "last": cycle_length - 1,
            "rollover": cycle_length,
            "after_rollover": cycle_length + 1,
        }[cycle_position]
    )
    rate = int(spec.HEAD_VOTE_SEATS_PER_DYNASTY)
    size = spec.HEAD_VOTE_COMMITTEE_SIZE
    slot = spec.Slot(7)
    # Three different snapshots, one per ring entry
    snapshots = spec.ACSnapshots()
    for entry, weights in enumerate([[3, 1, 0], [0, 2, 2], [1, 0, 3]]):
        snapshots[entry] = spec.ACSnapshot(
            weights=spec.ACWeights(data=weights), seed=spec.Bytes32(bytes([entry + 1]) * 32)
        )
    # The snapshot that holds the switched seat indices under ``dynasty``
    holder_number = dynasty // cycle_length + (1 if dynasty % cycle_length != 0 else 0)
    first_switched = ((dynasty - 1) % cycle_length) * rate
    switched = range(first_switched, first_switched + rate)

    differs = False
    for validator in range(3):
        index = spec.ValidatorIndex(validator)
        secret = spec.Bytes32(spec.sha256(bytes([validator])))
        current = spec.compute_ac_seat_count(snapshots, dynasty, slot, index, secret)
        previous = spec.compute_ac_seat_count(snapshots, dynasty - 1, slot, index, secret)
        differs = differs or current != previous
        quarantined = spec.compute_ac_seat_count(snapshots, dynasty, slot, index, secret, dynasty)
        # Outside the switched seat indices both dynasties draw from one snapshot
        assert quarantined == spec.compute_ac_seat_count(
            snapshots, dynasty - 1, slot, index, secret, dynasty
        )
        holder_draws = spec.compute_ac_snapshot_seat_indices(
            snapshots[holder_number % 3],
            spec.Uint64(holder_number),
            slot,
            index,
            secret,
            spec.DOMAIN_HEAD_VOTE_COMMITTEE,
            size,
        )
        assert current - quarantined == len([i for i in holder_draws if i in switched])
        assert spec.compute_ptc_seat_count(
            snapshots, dynasty, slot, index, secret, dynasty
        ) == spec.compute_ptc_seat_count(snapshots, dynasty - 1, slot, index, secret, dynasty)
    # Without the quarantine the switched seat indices have two holders
    assert differs


def test_stalled_dynasty_uses_frozen_stake_and_slot_opening(spec, state):
    slot = state.slot
    proof = spec.VRFProof(data=get_vrf_proof(0, slot))
    state.ac_snapshots[0] = spec.ACSnapshot(weights=spec.ACWeights(data=[1]))
    index = spec.ValidatorIndex(0)
    assert spec.get_head_vote_seat_count(state, slot, index, proof) == spec.HEAD_VOTE_COMMITTEE_SIZE
    state.validators[0].slashed = True
    state.validators[0].exit_epoch = spec.Epoch(0)
    assert spec.get_head_vote_seat_count(state, slot, index, proof) == spec.HEAD_VOTE_COMMITTEE_SIZE
    assert spec.get_head_vote_seat_count(state, slot + 1, index, proof) == 0
    next_proof = spec.VRFProof(data=get_vrf_proof(0, slot + 1))
    assert spec.get_head_vote_seat_count(state, slot + 1, index, next_proof) == (
        spec.HEAD_VOTE_COMMITTEE_SIZE
    )
    new_validator_proof = spec.VRFProof(data=get_vrf_proof(1, slot))
    assert spec.is_valid_vrf_proof(state, 1, slot, new_validator_proof)
    assert (
        spec.get_head_vote_seat_count(state, slot, spec.ValidatorIndex(1), new_validator_proof) == 0
    )


def test_snapshot_total_can_exceed_uint16(spec, state):
    slot = state.slot
    proof = spec.VRFProof(data=get_vrf_proof(0, slot))
    index = spec.ValidatorIndex(0)
    weight = int(spec.MAX_EFFECTIVE_BALANCE_ELECTRA // spec.EFFECTIVE_BALANCE_INCREMENT)
    assert spec.is_valid_vrf_proof(state, index, slot, proof)
    state.ac_snapshots[0] = spec.ACSnapshot(weights=spec.ACWeights(data=[weight] * 32))
    assert spec.get_head_vote_seat_count(state, slot, index, proof) in (
        int(spec.HEAD_VOTE_COMMITTEE_SIZE) // 32,
        (int(spec.HEAD_VOTE_COMMITTEE_SIZE) + 31) // 32,
    )


@pytest.mark.parametrize("extra_ticket", [False, True])
def test_snapshot_sampler_retries_and_checks_fractional_boundary(spec, monkeypatch, extra_ticket):
    snapshot = spec.ACSnapshot(weights=spec.ACWeights(data=[2, 1]))
    index = spec.ValidatorIndex(0)
    count, remainder = divmod(2 * int(spec.HEAD_VOTE_COMMITTEE_SIZE), 3)
    # For total 3, reject the maximum draw, then test the residue boundary.
    seed = spec.Bytes32()
    draw = 3 + remainder - int(extra_ticket)
    sha256 = spec.sha256

    def hash_with_controlled_draw(data):
        if len(data) == len(spec.DOMAIN_HEAD_VOTE_COMMITTEE) + 32 + 3 * 8 + 32:
            return seed
        if data == seed + b"\x00" + bytes(8):
            return spec.Bytes32(b"\xff" * 32)
        if data == seed + b"\x00" + b"\x01" + bytes(7):
            return spec.Bytes32(draw.to_bytes(8, "little") + b"\xff" * 24)
        return sha256(data)

    monkeypatch.setattr(spec, "sha256", hash_with_controlled_draw)
    seat_indices = spec.compute_ac_snapshot_seat_indices(
        snapshot,
        spec.Uint64(0),
        spec.Slot(1),
        index,
        spec.Bytes32(),
        spec.DOMAIN_HEAD_VOTE_COMMITTEE,
        spec.HEAD_VOTE_COMMITTEE_SIZE,
    )
    assert len(seat_indices) == count + int(extra_ticket)
    assert all(seat_index < spec.HEAD_VOTE_COMMITTEE_SIZE for seat_index in seat_indices)


def test_ac_snapshot_stall_at_bootstrap_leaves_third_entry_untouched(spec, state):
    assert state.dynasty == 0
    snapshots = state.ac_snapshots.copy()
    mix = spec.Bytes32(b"\x37" * 32)
    spec.process_slots(state, spec.compute_start_slot_at_epoch(spec.Epoch(1)))
    state.randao_mixes[1] = mix
    spec.process_slots(state, spec.compute_start_slot_at_epoch(spec.Epoch(2)))
    assert state.ac_snapshots == snapshots


@pytest.mark.parametrize("rate", [1, 2])
def test_ac_snapshot_rollover_retains_only_previous_dynasty(spec, state, monkeypatch, rate):
    monkeypatch.setattr(spec, "HEAD_VOTE_SEATS_PER_DYNASTY", spec.Uint64(rate))
    size = spec.HEAD_VOTE_COMMITTEE_SIZE
    cycle_length = size // rate
    monkeypatch.setattr(spec, "AC_SNAPSHOT_CYCLE_LENGTH", cycle_length)
    # Disjoint snapshots expose selection on the wrong side of the snapshot boundary.
    first = spec.ACSnapshot(weights=spec.ACWeights(data=[1, 0]))
    second = spec.ACSnapshot(weights=spec.ACWeights(data=[0, 1]))
    state.ac_snapshots[0] = first
    state.ac_snapshots[1] = second
    state.ac_snapshots[2] = first
    state.dynasty = spec.Dynasty(cycle_length - 2)
    state.dynasty_start_slot = spec.Slot(1)
    spec.advance_dynasty(state)
    assert state.dynasty == cycle_length - 1
    # Capture into the third entry, as the capture grid does in the second half
    # of the cycle
    spec.update_ac_snapshots(state)
    captured = state.ac_snapshots[2]
    assert captured.capture_dynasty == cycle_length - 2
    # The dynasty's committees start after the delay
    assert state.dynasty_start_slot == state.slot + spec.DYNASTY_START_DELAY
    spec.process_slots(state, state.dynasty_start_slot)
    slot = state.slot
    proof = spec.VRFProof(data=get_vrf_proof(1, slot))
    seat_indices = spec.compute_ac_snapshot_seat_indices(
        second,
        spec.Uint64(1),
        slot,
        spec.ValidatorIndex(1),
        proof[0],
        spec.DOMAIN_HEAD_VOTE_COMMITTEE,
        spec.HEAD_VOTE_COMMITTEE_SIZE,
    )
    assert len(seat_indices) == size
    boundary = size - rate
    # Only new draws below the boundary count, once per ticket, including repeats.
    new_seat_indices = [seat_index for seat_index in seat_indices if seat_index < boundary]
    assert len(set(new_seat_indices)) < len(new_seat_indices)
    expected = len(new_seat_indices)
    assert (
        spec.compute_ac_seat_count(
            state.ac_snapshots, state.dynasty, slot, spec.ValidatorIndex(1), proof[0]
        )
        == expected
    )
    assert spec.get_head_vote_seat_count(state, slot, spec.ValidatorIndex(1), proof) == expected

    # Only old draws at or above the boundary count, including repeats.
    old_index = spec.ValidatorIndex(0)
    for seed in range(64):
        old_secret = spec.Bytes32(seed.to_bytes(32, "little"))
        old_seat_indices = spec.compute_ac_snapshot_seat_indices(
            first,
            spec.Uint64(0),
            slot,
            old_index,
            old_secret,
            spec.DOMAIN_HEAD_VOTE_COMMITTEE,
            spec.HEAD_VOTE_COMMITTEE_SIZE,
        )
        old_seats = [seat_index for seat_index in old_seat_indices if seat_index >= boundary]
        has_repeat = len(set(old_seats)) < len(old_seats)
        # Some old draws fall below the boundary, so ignoring the boundary fails.
        drops_some = len(old_seats) < len(old_seat_indices)
        if has_repeat and drops_some:
            break
    assert has_repeat
    assert drops_some
    assert spec.compute_ac_seat_count(
        state.ac_snapshots, state.dynasty, slot, old_index, old_secret
    ) == len(old_seats)

    spec.process_slots(state, slot + 2)
    spec.advance_dynasty(state)
    assert state.dynasty == cycle_length
    # The pre-rollover duty still counts under the dynasty of its slot, the one
    # before the state's.
    assert spec.get_head_vote_seat_count(state, slot, spec.ValidatorIndex(1), proof) == expected

    # The pre-rollover duty remains eligible immediately after rollover.
    data = spec.HeadVoteData(
        slot=slot,
        beacon_block_root=spec.get_block_root_at_slot(state, slot),
        payload_status=spec.PAYLOAD_STATUS_EMPTY,
    )
    message = spec.HeadVoteMessage(
        validator_index=1,
        data=data,
        proof=proof,
        signature=spec.get_head_vote_signature(state, data, privkeys[1]),
    )
    aggregate = spec.get_aggregate_head_vote(state, [message])
    spec.process_head_vote(state, aggregate)

    # Until the new dynasty starts, the one before it keeps its boundary.
    waiting_proof = spec.VRFProof(data=get_vrf_proof(1, state.slot))
    assert spec.get_head_vote_seat_count(
        state, state.slot, spec.ValidatorIndex(1), waiting_proof
    ) == spec.compute_ac_seat_count(
        state.ac_snapshots,
        spec.Dynasty(cycle_length - 1),
        state.slot,
        spec.ValidatorIndex(1),
        waiting_proof[0],
    )
    # From its start slot on, the new dynasty draws every seat from the second
    # snapshot.
    start_slot = state.dynasty_start_slot
    new_proof = spec.VRFProof(data=get_vrf_proof(1, start_slot))
    assert (
        spec.get_head_vote_seat_count(state, start_slot, spec.ValidatorIndex(1), new_proof) == size
    )
    assert (
        spec.compute_ac_snapshot_seat_indices(
            second,
            spec.Uint64(1),
            start_slot,
            spec.ValidatorIndex(1),
            new_proof[0],
            spec.DOMAIN_HEAD_VOTE_COMMITTEE,
            spec.HEAD_VOTE_COMMITTEE_SIZE,
        )
        != seat_indices
    )

    # The entry block can include the outgoing duty before advancing the dynasty.
    # The next dynasty is entered only after this one has started.
    spec.process_slots(state, start_slot + 1)
    quorum = spec.HeightParticipation(data=[spec.Boolean(value=True)] * len(state.validators))
    checkpoint = spec.HeightCheckpoint(height=2, root=spec.Root(b"\x02" * 32))
    state.justified_checkpoint = checkpoint
    state.target_checkpoint = spec.HeightCheckpoint(height=3, root=spec.Root(b"\x03" * 32))
    state.target_participation = quorum
    state.pending_finality = spec.PendingFinality(
        checkpoint=checkpoint, slot=slot + 2, participation=quorum
    )
    block = build_empty_block(spec, state)
    block.body.head_votes.append(aggregate)
    block.body.proof = prove_head_votes(spec, state, block.body.head_votes)

    # Finalizing an older dynasty leaves the snapshot boundary unchanged.
    older_finality = state.copy()
    older_finality.pending_finality.slot = slot + 1
    spec.process_block(older_finality, block)
    assert older_finality.target_checkpoint.height == 4
    assert older_finality.dynasty == cycle_length
    assert older_finality.ac_snapshots[0] == first

    spec.process_block(state, block)
    assert state.dynasty == cycle_length + 1
    assert len(state.ac_snapshots) == 3
    assert state.ac_snapshots[0] == first
    assert state.ac_snapshots[1] == second
    assert state.ac_snapshots[2] == captured
    assert spec.get_head_vote_seat_count(state, slot, spec.ValidatorIndex(1), proof) == 0

    # Its child rejects the same duty although the payment epoch is still open.
    spec.process_slots(state, state.slot + 1)
    child = build_empty_block(spec, state)
    spec.process_block(state.copy(), child)
    child.body.head_votes.append(aggregate)
    child.body.proof = block.body.proof
    with pytest.raises(AssertionError):
        spec.process_block(state.copy(), child)

    # In the second half of the cycle, the end of the next epoch on the capture
    # grid captures into the retired entry
    state.dynasty = spec.Dynasty(2 * cycle_length - 2)
    assert not spec.is_next_ac_snapshot_captured(state)
    epoch = next_grid_epoch(spec, spec.get_current_epoch(state))
    spec.process_slots(state, state.dynasty_start_slot + 1)
    state.finalized_slot = state.dynasty_start_slot
    spec.advance_height(state)
    assert state.dynasty == 2 * cycle_length - 1
    if state.slot < spec.compute_start_slot_at_epoch(epoch + 1):
        spec.process_slots(state, spec.compute_start_slot_at_epoch(epoch + 1))
    assert spec.is_next_ac_snapshot_captured(state)
    assert state.ac_snapshots[0].seed_epoch == epoch + 1
    assert sum(int(weight) for weight in state.ac_snapshots[0].weights) > 1

    # Capture fixes the weights; only the next epoch's mix seals them.
    captured = state.ac_snapshots[0].weights.copy()
    state.validators[0].slashed = True
    assert state.ac_snapshots[0].seed == spec.Bytes32()
    mix = spec.Bytes32(b"\x37" * 32)
    state.randao_mixes[(epoch + 1) % spec.EPOCHS_PER_HISTORICAL_VECTOR] = mix
    seal_slot = spec.compute_start_slot_at_epoch(epoch + 2)
    spec.process_slots(state, seal_slot + 1)
    assert state.ac_snapshots[0].seed == mix
    assert state.ac_snapshots[0].weights == captured

    state.finalized_slot = seal_slot - 1
    spec.advance_height(state)
    assert state.dynasty == 2 * cycle_length - 1
    state.finalized_slot = seal_slot
    pass_proposer_snapshot_delay(spec, state)
    spec.advance_height(state)
    assert state.dynasty == 2 * cycle_length
    assert state.ac_snapshots[0].seed == mix


def next_grid_epoch(spec, epoch):
    """
    Return the first epoch from ``epoch`` on whose end is on the capture grid.
    """
    while (epoch + 1) % spec.AC_CAPTURE_EPOCH_INTERVAL != 0:
        epoch += 1
    return epoch


def pass_proposer_snapshot_delay(spec, state):
    """
    Move ``state`` to the epoch at which the newer snapshot of its cycle selects
    proposers, which rollover waits for.
    """
    newer_snapshot_number = state.dynasty // spec.AC_SNAPSHOT_CYCLE_LENGTH + 1
    newer_snapshot = state.ac_snapshots[newer_snapshot_number % len(state.ac_snapshots)]
    slot = spec.compute_start_slot_at_epoch(
        newer_snapshot.seed_epoch + spec.PROPOSER_SNAPSHOT_DELAY
    )
    if state.slot < slot:
        spec.process_slots(state, slot)


def test_ac_two_dynasty_cycle_waits_for_its_sealed_capture(spec, state, monkeypatch):
    monkeypatch.setattr(spec, "HEAD_VOTE_SEATS_PER_DYNASTY", spec.HEAD_VOTE_COMMITTEE_SIZE // 2)
    monkeypatch.setattr(spec, "AC_SNAPSHOT_CYCLE_LENGTH", spec.Uint64(2))
    monkeypatch.setattr(spec, "AC_CAPTURE_DYNASTY", spec.Uint64(1))
    bootstrap = state.ac_snapshots.copy()
    state.finalized_checkpoint.height = spec.Height(1)
    state.finalized_slot = state.slot - 1
    spec.advance_height(state)
    assert state.dynasty == 1
    assert state.ac_snapshots[0] == bootstrap[0]
    assert state.ac_snapshots[1] == bootstrap[1]

    # Fast pacing: the last dynasty starts before the capture grid point. It
    # waits, and its proposers stay on the newer active snapshot.
    assert not spec.is_next_ac_snapshot_captured(state)
    capture_epoch = next_grid_epoch(spec, spec.get_current_epoch(state))
    spec.process_slots(state, state.dynasty_start_slot + 1)
    state.finalized_slot = state.slot
    target_height = state.target_checkpoint.height
    spec.advance_height(state)
    assert state.dynasty == 1
    assert state.target_checkpoint.height == target_height + 1
    # The third entry is empty, so proposers stay on the active snapshots
    epoch = spec.get_current_epoch(state)
    assert spec.get_proposer_snapshot_number(state, epoch, spec.FAR_FUTURE_EPOCH) < 2

    spec.process_slots(state, spec.compute_start_slot_at_epoch(capture_epoch + 1))
    assert spec.is_next_ac_snapshot_captured(state)
    snapshot = state.ac_snapshots[2]
    seed_epoch = capture_epoch + 1
    assert snapshot.seed_epoch == seed_epoch
    assert seed_epoch % spec.AC_CAPTURE_EPOCH_INTERVAL == 0
    assert snapshot.seed == spec.Bytes32()
    mix = spec.Bytes32(b"\x37" * 32)
    state.randao_mixes[seed_epoch % spec.EPOCHS_PER_HISTORICAL_VECTOR] = mix
    seal_slot = spec.compute_start_slot_at_epoch(seed_epoch + 1)
    spec.process_slots(state, seal_slot + 1)
    assert state.ac_snapshots[2].seed == mix
    state.finalized_slot = seal_slot - 1
    spec.advance_height(state)
    assert state.dynasty == 1

    state.finalized_slot = seal_slot
    pass_proposer_snapshot_delay(spec, state)
    spec.advance_height(state)
    assert state.dynasty == 2
    assert state.ac_snapshots[0] == bootstrap[0]
    assert state.ac_snapshots[1] == bootstrap[1]
    assert state.ac_snapshots[2].seed == mix


def test_rollover_does_not_take_the_retired_snapshot(spec, state):
    # The last dynasty of the second cycle. Its next ring entry still holds
    # bootstrap snapshot 0, whose seed epoch is long final.
    cycle_length = spec.AC_SNAPSHOT_CYCLE_LENGTH
    state.dynasty = spec.Dynasty(2 * cycle_length - 1)
    index = spec.compute_next_ac_snapshot_index(state.dynasty)
    assert index == 0
    # Snapshot 2, captured in the first cycle
    state.ac_snapshots[2] = state.ac_snapshots[1].copy()
    state.ac_snapshots[2].capture_dynasty = spec.AC_CAPTURE_DYNASTY - 1
    # Past the proposer delay of snapshot 2, without crossing the capture grid
    epoch = state.ac_snapshots[2].seed_epoch + spec.PROPOSER_SNAPSHOT_DELAY
    state.slot = spec.compute_start_slot_at_epoch(epoch)
    state.dynasty_start_slot = state.slot - 1
    state.finalized_checkpoint.height = spec.Height(1)
    state.finalized_slot = state.slot - 1
    assert spec.compute_epoch_at_slot(state.finalized_slot) > state.ac_snapshots[0].seed_epoch
    assert not spec.is_next_ac_snapshot_captured(state)
    assert not spec.is_dynasty_ready_to_advance(state)
    # Nor does it select the last dynasty's proposers or count as selecting
    epoch = spec.get_current_epoch(state)
    assert spec.get_proposer_snapshot_number(state, epoch, spec.FAR_FUTURE_EPOCH) == 2
    assert list(spec.get_selecting_ac_snapshot_numbers(state)) == [1, 2]

    # This cycle's capture counts once a finalized block follows its seed epoch
    spec.update_ac_snapshots(state)
    assert spec.is_next_ac_snapshot_captured(state)
    assert list(spec.get_selecting_ac_snapshot_numbers(state)) == [1, 2, 3]
    assert not spec.is_dynasty_ready_to_advance(state)
    seed_epoch = state.ac_snapshots[0].seed_epoch
    spec.process_slots(state, spec.compute_start_slot_at_epoch(seed_epoch + 1))
    state.finalized_slot = state.slot
    assert spec.is_dynasty_ready_to_advance(state)


@pytest.mark.parametrize("reached_in_grid_epoch", [False, True])
def test_capture_waits_for_the_first_grid_epoch_after_mid_cycle(spec, state, reached_in_grid_epoch):
    interval = spec.AC_CAPTURE_EPOCH_INTERVAL
    # The cycle is one dynasty short of mid-cycle at the end of a grid epoch
    state.dynasty = spec.Dynasty(spec.AC_CAPTURE_DYNASTY - 1)
    grid_epoch = next_grid_epoch(spec, spec.get_current_epoch(state))
    spec.process_slots(state, spec.compute_start_slot_at_epoch(grid_epoch + 1))
    assert not spec.is_next_ac_snapshot_captured(state)
    # Mid-cycle is reached in the next grid epoch, or in the epoch after it
    reach_epoch = grid_epoch + interval if reached_in_grid_epoch else grid_epoch + 1
    if reach_epoch > grid_epoch + 1:
        spec.process_slots(state, spec.compute_start_slot_at_epoch(reach_epoch))
    assert not spec.is_next_ac_snapshot_captured(state)
    state.dynasty = spec.Dynasty(spec.AC_CAPTURE_DYNASTY)
    capture_epoch = next_grid_epoch(spec, reach_epoch)
    assert capture_epoch == grid_epoch + interval
    if capture_epoch > reach_epoch:
        spec.process_slots(state, spec.compute_start_slot_at_epoch(capture_epoch))
        assert not spec.is_next_ac_snapshot_captured(state)
    spec.process_slots(state, spec.compute_start_slot_at_epoch(capture_epoch + 1))
    assert spec.is_next_ac_snapshot_captured(state)
    snapshot = state.ac_snapshots[spec.compute_next_ac_snapshot_index(state.dynasty)]
    assert snapshot.seed_epoch == capture_epoch + 1
    assert snapshot.capture_dynasty == spec.AC_CAPTURE_DYNASTY - 1

    # Slow pacing: the seal comes before the last dynasty, so it does not wait
    # for the last dynasty either
    mix = spec.Bytes32(b"\x37" * 32)
    state.randao_mixes[snapshot.seed_epoch % spec.EPOCHS_PER_HISTORICAL_VECTOR] = mix
    seal_slot = spec.compute_start_slot_at_epoch(snapshot.seed_epoch + 1)
    spec.process_slots(state, seal_slot + 1)
    snapshot = state.ac_snapshots[spec.compute_next_ac_snapshot_index(state.dynasty)]
    assert snapshot.seed == mix
    # A later grid epoch in the same cycle captures nothing more
    later_epoch = next_grid_epoch(spec, spec.get_current_epoch(state))
    spec.process_slots(state, spec.compute_start_slot_at_epoch(later_epoch + 1))
    assert state.ac_snapshots[spec.compute_next_ac_snapshot_index(state.dynasty)] == snapshot

    state.dynasty = spec.Dynasty(spec.AC_SNAPSHOT_CYCLE_LENGTH - 1)
    state.dynasty_start_slot = state.slot - 1
    state.finalized_checkpoint.height = spec.Height(1)
    state.finalized_slot = state.slot - 1
    pass_proposer_snapshot_delay(spec, state)
    assert spec.is_dynasty_ready_to_advance(state)


def test_slashed_validator_waits_for_the_captured_snapshot(spec, state, monkeypatch):
    # Sixteen dynasties per cycle, so a validator slashed just after the capture
    # leaves the dynasty weights well before the last dynasty
    monkeypatch.setattr(spec, "HEAD_VOTE_SEATS_PER_DYNASTY", spec.HEAD_VOTE_COMMITTEE_SIZE // 16)
    monkeypatch.setattr(spec, "AC_SNAPSHOT_CYCLE_LENGTH", spec.Uint64(16))
    monkeypatch.setattr(spec, "AC_CAPTURE_DYNASTY", spec.Uint64(8))
    index = spec.ValidatorIndex(3)
    # Only the captured snapshot holds the validator
    for entry in (0, 1):
        state.ac_snapshots[entry].weights[index] = 0
    state.dynasty = spec.Dynasty(8)
    spec.update_ac_snapshots(state)
    assert state.ac_snapshots[2].weights[index] > 0
    spec.slash_validator(state, index)
    for _ in range(3):
        state.slot += 1
        spec.advance_dynasty(state)
    assert not spec.is_last_ac_snapshot_dynasty(state.dynasty)
    for weights in (
        state.previous_dynasty_weights,
        state.dynasty_weights,
        state.next_dynasty_weights,
    ):
        assert weights[index] == 0
    spec.process_registry_updates(state)
    assert state.validators[index].exit_epoch == spec.EXIT_QUEUED_EPOCH


def test_seats_count_under_the_dynasty_of_the_slot(spec, state, monkeypatch):
    # Four dynasties per cycle. Dynasty C draws every seat from snapshot 1, while
    # dynasty C - 1 draws its top quarter of seat indices from snapshot 0.
    rate = spec.HEAD_VOTE_COMMITTEE_SIZE // 4
    monkeypatch.setattr(spec, "HEAD_VOTE_SEATS_PER_DYNASTY", rate)
    monkeypatch.setattr(spec, "AC_SNAPSHOT_CYCLE_LENGTH", spec.Uint64(4))
    state.ac_snapshots[0] = spec.ACSnapshot(weights=spec.ACWeights(data=[1, 0]))
    state.ac_snapshots[1] = spec.ACSnapshot(weights=spec.ACWeights(data=[0, 1]))
    state.ac_snapshots[2] = spec.ACSnapshot(weights=spec.ACWeights(data=[0, 1]))
    state.dynasty = spec.Dynasty(4)
    slot = state.slot - 1
    # Dynasty 4 has started by the vote's slot
    assert slot >= state.dynasty_start_slot
    assert spec.get_dynasty_at_slot(state, slot) == 4
    state.block_roots[slot] = spec.Root(b"\x22" * 32)
    data = spec.HeadVoteData(
        slot=slot,
        beacon_block_root=state.block_roots[slot],
        payload_status=spec.PAYLOAD_STATUS_PENDING,
    )

    def seat_counts(index):
        proof = spec.VRFProof(data=get_vrf_proof(index, slot))
        return [
            spec.compute_ac_seat_count(state.ac_snapshots, dynasty, slot, index, proof[0])
            for dynasty in (spec.Dynasty(4), spec.Dynasty(3))
        ]

    # Validator 0 has seats only under the previous dynasty. Validator 1 has seats
    # under both, more under the current one. Validator 2 has none.
    old_voter_counts = seat_counts(spec.ValidatorIndex(0))
    assert old_voter_counts[0] == 0 < old_voter_counts[1]
    new_voter_counts = seat_counts(spec.ValidatorIndex(1))
    assert new_voter_counts[0] > new_voter_counts[1] > 0
    assert seat_counts(spec.ValidatorIndex(2)) == [0, 0]

    def message(index):
        return spec.HeadVoteMessage(
            validator_index=index,
            data=data,
            proof=spec.VRFProof(data=get_vrf_proof(index, slot)),
            signature=spec.get_head_vote_signature(state, data, privkeys[index]),
        )

    def credentials(indices):
        return spec.HeadVoteCredentials(
            data=[
                spec.HeadVoteCredential(validator_index=index, proof=message(index).proof)
                for index in indices
            ]
        )

    def seat_count(chain, index):
        return spec.get_head_vote_seat_count(chain, slot, index, message(index).proof)

    # On a chain where dynasty 4 starts after the vote's slot, dynasty 3 still
    # serves that slot.
    waiting = state.copy()
    waiting.dynasty_start_slot = slot + 1
    waiting.previous_dynasty_start_slot = min(waiting.previous_dynasty_start_slot, slot)
    assert spec.get_dynasty_at_slot(waiting, slot) == 3
    # A duty from before the start of the previous dynasty has no seats.
    too_old = waiting.copy()
    too_old.previous_dynasty_start_slot = slot + 1

    # Each chain counts a voter's seats under the one dynasty of the slot.
    for index, counts in enumerate([old_voter_counts, new_voter_counts, [0, 0]]):
        assert seat_count(state, spec.ValidatorIndex(index)) == counts[0]
        assert seat_count(waiting, spec.ValidatorIndex(index)) == counts[1]
        assert seat_count(too_old, spec.ValidatorIndex(index)) == 0

    # Validator 0's vote is aggregated and included only where dynasty 3 serves.
    with pytest.raises(AssertionError):
        spec.get_aggregate_head_vote(state, [message(0)])
    assert spec.get_aggregate_head_vote(state, [message(1)]).credentials == credentials([1])
    assert spec.get_aggregate_head_vote(waiting, [message(0)]).credentials == credentials([0])
    both = spec.HeadVote(credentials=credentials([0, 1]), data=data)
    with pytest.raises(AssertionError):
        spec.process_head_vote(state.copy(), both)
    spec.process_head_vote(waiting.copy(), both)
    with pytest.raises(AssertionError):
        spec.process_head_vote(too_old.copy(), both)
    unseated = spec.HeadVote(credentials=credentials([2]), data=data)
    for chain in (state, waiting):
        with pytest.raises(AssertionError):
            spec.process_head_vote(chain.copy(), unseated)

    proposer = spec.get_beacon_proposer_index(state)
    increments = spec.get_total_active_balance(state) // spec.EFFECTIVE_BALANCE_INCREMENT
    per_seat = (
        spec.get_round_base_reward_per_increment(state)
        * increments
        * spec.HEAD_VOTE_WEIGHT
        // (spec.WEIGHT_DENOMINATOR * int(spec.SLOTS_PER_ROUND) * spec.HEAD_VOTE_COMMITTEE_SIZE)
    )
    assert per_seat > 0
    # Each voter earns for its seats under the dynasty of the slot, on each chain.
    for chain, vote, counts in [
        (state, spec.HeadVote(credentials=credentials([1]), data=data), [0, new_voter_counts[0]]),
        (waiting, both, [old_voter_counts[1], new_voter_counts[1]]),
    ]:
        expected = [per_seat * count for count in counts]
        expected_proposer = expected[0] + expected[1]
        if proposer < 2:
            expected[proposer] += expected_proposer
        body = spec.BeaconBlockBody(head_votes=spec.HeadVotes(data=[vote]))
        body.proof = prove_head_votes(spec, chain, body.head_votes)
        before = chain.balances.copy()
        spec.process_operations(chain, body, parent_slot=slot)
        assert [chain.balances[index] - before[index] for index in range(2)] == expected
        if proposer >= 2:
            assert chain.balances[proposer] - before[proposer] == expected_proposer


@pytest.mark.parametrize("age", [1, 2])
def test_head_vote_rewards_pay_once_per_timely_seat(spec, state, age):
    proposer = spec.get_beacon_proposer_index(state)
    voter = spec.ValidatorIndex(1 if proposer == 0 else 0)
    # One validator wins every seat. Two copies of its aggregate still pay once.
    state.ac_snapshots[0].weights = spec.ACWeights(data=[0] * voter + [1])
    slot = state.slot - age
    state.block_roots[slot] = spec.Root(b"\x22" * 32)
    vote = signed_vote(spec, state, slot, spec.PAYLOAD_STATUS_PENDING, count=1)
    body = spec.BeaconBlockBody(head_votes=spec.HeadVotes(data=[vote, vote]))
    body.proof = prove_head_votes(spec, state, body.head_votes)

    increments = spec.get_total_active_balance(state) // spec.EFFECTIVE_BALANCE_INCREMENT
    per_seat = (
        spec.get_round_base_reward_per_increment(state)
        * increments
        * spec.HEAD_VOTE_WEIGHT
        // (spec.WEIGHT_DENOMINATOR * int(spec.SLOTS_PER_ROUND) * spec.HEAD_VOTE_COMMITTEE_SIZE)
    )
    assert per_seat > 0
    expected = per_seat * spec.HEAD_VOTE_COMMITTEE_SIZE if age == 1 else 0
    before = state.balances.copy()
    spec.process_operations(state, body, parent_slot=slot)
    assert state.balances[voter] - before[voter] == expected
    assert state.balances[proposer] - before[proposer] == expected


def test_same_slot_vote_records_participation(spec, state):
    # Give slot 2 its own block so that its votes are for the block of their slot
    state.block_roots[2 % spec.SLOTS_PER_HISTORICAL_ROOT] = spec.Root(b"\x22" * 32)
    earlier = signed_vote(spec, state, 1)
    spec.process_head_vote(state, earlier)
    assert not any(any(bits) for bits in state.head_vote_participation)

    vote = signed_vote(spec, state, 2, spec.PAYLOAD_STATUS_PENDING)
    spec.process_head_vote(state, vote)
    expected = [credential.validator_index for credential in vote.credentials]
    for index, voters in enumerate(state.head_vote_participation):
        assert list(voters) == (expected if index == spec.SLOTS_PER_EPOCH + 2 else [])


@pytest.mark.parametrize(
    ("status", "valid"),
    [
        ("PAYLOAD_STATUS_EMPTY", False),
        ("PAYLOAD_STATUS_FULL", False),
        ("PAYLOAD_STATUS_PENDING", True),
    ],
)
def test_same_slot_vote_must_be_pending(spec, state, status, valid):
    # Give slot 2 its own block so that its votes are for the block of their slot
    state.block_roots[2 % spec.SLOTS_PER_HISTORICAL_ROOT] = spec.Root(b"\x22" * 32)
    vote = signed_vote(spec, state, 2, getattr(spec, status))
    if valid:
        spec.process_head_vote(state, vote)
    else:
        with pytest.raises(AssertionError):
            spec.process_head_vote(state, vote)


@pytest.mark.parametrize("root_kind", ["older", "same_slot", "sibling"])
@pytest.mark.parametrize("status", [0, 1, 2])
def test_head_vote_status_uses_canonical_slot_evidence(spec, state, root_kind, status):
    older = spec.get_block_root_at_slot(state, spec.Slot(0))
    state.block_roots[1 % spec.SLOTS_PER_HISTORICAL_ROOT] = spec.Root(b"\x11" * 32)
    same_slot = spec.Root(b"\x22" * 32)
    sibling = spec.Root(b"\x33" * 32)
    state.block_roots[2 % spec.SLOTS_PER_HISTORICAL_ROOT] = same_slot
    root = {"older": older, "same_slot": same_slot, "sibling": sibling}[root_kind]
    data = spec.HeadVoteData(slot=2, beacon_block_root=root, payload_status=status)
    opening = next(
        (index, proof)
        for index in range(len(state.validators))
        if spec.get_head_vote_seat_count(
            state,
            data.slot,
            spec.ValidatorIndex(index),
            proof := spec.VRFProof(data=get_vrf_proof(index, data.slot)),
        )
    )
    index, proof = opening
    message = spec.HeadVoteMessage(
        validator_index=index,
        data=data,
        signature=spec.get_head_vote_signature(state, data, privkeys[index]),
        proof=proof,
    )
    valid = root_kind == "sibling" or (root_kind == "same_slot") == (
        status == spec.PAYLOAD_STATUS_PENDING
    )
    # Fork choice admits any payload status; the chain checks it against its history
    assert spec.is_valid_head_vote_opening(state, message)
    assert spec.is_head_vote_payload_status_valid(state, data) == valid
    aggregate = spec.HeadVote(
        data=data,
        credentials=spec.HeadVoteCredentials(
            data=[spec.HeadVoteCredential(validator_index=index, proof=proof)]
        ),
    )
    if valid:
        spec.process_head_vote(state, aggregate)
    else:
        with pytest.raises(AssertionError):
            spec.process_head_vote(state, aggregate)


@pytest.mark.parametrize("canonical", [False, True])
@pytest.mark.parametrize("status", [0, 1, 2])
def test_genesis_vote_status_and_participation_require_canonical_root(
    spec, state, canonical, status
):
    root = spec.get_block_root_at_slot(state, spec.GENESIS_SLOT)
    if not canonical:
        root = spec.Root(b"\xff" * 32)
    data = spec.HeadVoteData(slot=0, beacon_block_root=root, payload_status=status)
    opening = next(
        (index, proof)
        for index in range(len(state.validators))
        if spec.get_head_vote_seat_count(
            state,
            data.slot,
            spec.ValidatorIndex(index),
            proof := spec.VRFProof(data=get_vrf_proof(index, data.slot)),
        )
    )
    index, proof = opening
    message = spec.HeadVoteMessage(
        validator_index=index,
        data=data,
        signature=spec.get_head_vote_signature(state, data, privkeys[index]),
        proof=proof,
    )
    valid = not canonical or status == spec.PAYLOAD_STATUS_PENDING
    # Fork choice admits any payload status; the chain checks it against its history
    assert spec.is_valid_head_vote_opening(state, message)
    assert spec.is_head_vote_payload_status_valid(state, data) == valid
    aggregate = spec.HeadVote(
        data=data,
        credentials=spec.HeadVoteCredentials(
            data=[spec.HeadVoteCredential(validator_index=index, proof=proof)]
        ),
    )
    if valid:
        spec.process_head_vote(state, aggregate)
    else:
        with pytest.raises(AssertionError):
            spec.process_head_vote(state, aggregate)
    for slot, voters in enumerate(state.head_vote_participation):
        expected = [index] if canonical and valid and slot == spec.SLOTS_PER_EPOCH else []
        assert list(voters) == expected


@pytest.mark.parametrize("expired", [False, True])
@pytest.mark.parametrize("status", [0, 1, 2])
def test_genesis_payload_status_at_history_expiry(spec, state, expired, status):
    root = spec.get_block_root_at_slot(state, spec.GENESIS_SLOT)
    state.slot = spec.Slot(spec.SLOTS_PER_HISTORICAL_ROOT + int(expired))
    if expired:
        state.block_roots[0] = spec.Root(b"\xff" * 32)
    data = spec.HeadVoteData(slot=0, beacon_block_root=root, payload_status=status)
    # Once genesis expires, this predicate has no canonical evidence for it.
    # Inclusion and receipt enforce vote freshness separately.
    expected = expired or status == spec.PAYLOAD_STATUS_PENDING
    assert spec.is_head_vote_payload_status_valid(state, data) == expected


@pytest.mark.parametrize(
    ("heads", "support", "valid"),
    [
        ([1, 2], [False, True], True),
        ([1, 1], [False, True], False),
        ([1, 2], [True], False),
        ([1, 2, 3], [False] * 3, True),
    ],
)
def test_operations_check_declarations(spec, state, heads, support, valid):
    body = spec.BeaconBlockBody()
    for head in heads:
        body.head_vote_declarations.append(
            spec.HeadVoteDeclaration(
                validator_index=1234, beacon_block_root=spec.Root(bytes([head]) * 32)
            )
        )
    body.head_vote_support_bits = spec.HeadVoteSupportBits(data=support)
    if valid:
        spec.process_operations(state, body, state.latest_block_header.slot)
        assert not any(any(bits) for bits in state.head_vote_participation)
    else:
        with pytest.raises(AssertionError):
            spec.process_operations(state, body, state.latest_block_header.slot)


@pytest.mark.parametrize("shortfall", [0, 1])
def test_last_eligible_block_credits_previous_epoch_once(spec, state, shortfall):
    state.block_roots[2] = spec.Root(b"\x22" * 32)
    withdrawal = spec.BuilderPendingWithdrawal(amount=1)
    state.builder_pending_payments[spec.SLOTS_PER_EPOCH + 2].withdrawal = withdrawal
    count = spec.HEAD_VOTE_PAYMENT_TARGET - shortfall
    # Give each eligible voter multiple tickets so seat counts cannot stand in for voter counts.
    state.ac_snapshots[0].weights = spec.ACWeights(data=[1] * spec.HEAD_VOTE_PAYMENT_TARGET)
    vote = signed_vote(spec, state, 2, spec.PAYLOAD_STATUS_PENDING, count)
    expected = [credential.validator_index for credential in vote.credentials]
    assert len(expected) == count
    assert (
        sum(
            spec.get_head_vote_seat_count(
                state, vote.data.slot, credential.validator_index, credential.proof
            )
            for credential in vote.credentials
        )
        >= spec.HEAD_VOTE_PAYMENT_TARGET
    )
    spec.process_slots(state, spec.Slot(2 * spec.SLOTS_PER_EPOCH - 1))
    assert not state.builder_pending_withdrawals
    spec.process_head_vote(state, vote)
    assert list(state.head_vote_participation[2]) == expected
    before = state.hash_tree_root()
    spec.process_head_vote(state, vote)
    assert state.hash_tree_root() == before
    spec.process_slots(state, spec.Slot(2 * spec.SLOTS_PER_EPOCH))
    assert list(state.builder_pending_withdrawals) == ([] if shortfall else [withdrawal])
    with pytest.raises(AssertionError):
        spec.process_head_vote(state, vote)


def test_declaration_slot_and_full_pool_bound(spec, state, monkeypatch):
    monkeypatch.setattr(spec, "config", spec.config._replace(EIP8453_FORK_EPOCH=1))
    state.slot = spec.Slot(spec.SLOTS_PER_EPOCH)
    body = spec.BeaconBlockBody()
    spec.process_operations(state, body, state.latest_block_header.slot)
    for index in range(2 * spec.HEAD_VOTE_COMMITTEE_SIZE):
        for status in (spec.PAYLOAD_STATUS_EMPTY, spec.PAYLOAD_STATUS_FULL):
            body.head_vote_declarations.append(
                spec.HeadVoteDeclaration(validator_index=index, payload_status=status)
            )
            body.head_vote_support_bits.append(False)
    with pytest.raises(AssertionError):
        spec.process_operations(state, body, state.latest_block_header.slot)
    state.slot += 1
    spec.process_operations(state, body, state.latest_block_header.slot)
    body.head_vote_declarations.append(spec.HeadVoteDeclaration(validator_index=index + 1))
    body.head_vote_support_bits.append(False)
    with pytest.raises(AssertionError):
        spec.process_operations(state, body, state.latest_block_header.slot)


def test_block_credential_limit_counts_across_aggregates(spec, state, monkeypatch):
    # The fixture prover serializes raw signatures and exceeds the proof size bound.
    monkeypatch.setattr(spec.stark, "VerifyAggregates", lambda statements, proof: True)
    count = spec.HEAD_VOTE_COMMITTEE_SIZE // 2
    state.ac_snapshots[0].weights = spec.ACWeights(data=[1] * count)
    vote = signed_vote(spec, state, 1, count=count)
    assert len(vote.credentials) == count
    body = spec.BeaconBlockBody()
    for _ in range(4):
        body.head_votes.append(vote)
    spec.verify_block_body_operation_limits(body)
    spec.process_operations(state.copy(), body, state.latest_block_header.slot)

    body.head_votes.append(signed_vote(spec, state, 1, count=1))
    with pytest.raises(spec.GossipReject, match="too many head vote credentials"):
        spec.verify_block_body_operation_limits(body)
    with pytest.raises(AssertionError):
        spec.process_operations(state.copy(), body, state.latest_block_header.slot)


def test_block_proof_covers_aggregates_not_declarations(spec, state):
    # A signed aggregate of an earlier slot counts for payments only through the
    # block's proof; the declarations of the previous slot carry no signature
    # and add no statement to it
    body = spec.BeaconBlockBody()
    vote = signed_vote(spec, state, 1, count=1)
    body.head_votes.append(vote)
    body.head_vote_declarations.append(
        spec.HeadVoteDeclaration(validator_index=1234, beacon_block_root=spec.Root(b"\x01" * 32))
    )
    body.head_vote_support_bits = spec.HeadVoteSupportBits(data=[True])
    body.proof = prove_head_votes(spec, state, body.head_votes)
    spec.process_operations(state.copy(), body, state.latest_block_header.slot)

    # Keep the nonempty proof but change the aggregate's signing identity.
    other = next(islice(elected_messages(spec, state, vote.data), 1, None))
    body.head_votes[0] = spec.get_aggregate_head_vote(state, [other])
    with pytest.raises(AssertionError):
        spec.process_operations(state.copy(), body, state.latest_block_header.slot)
    body.proof = prove_head_votes(spec, state, body.head_votes)
    spec.process_operations(state, body, state.latest_block_header.slot)
