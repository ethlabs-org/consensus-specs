"""Proposers drawn from the two active AC snapshots."""

from collections import Counter
from importlib import import_module

import pytest

from eth_consensus_specs.test import context
from eth_consensus_specs.test.helpers.block import build_empty_block
from eth_consensus_specs.test.helpers.genesis import create_genesis_state

from .test_height_events import full_attestation


@pytest.fixture
def spec(preset, monkeypatch):
    spec = import_module(f"eth_consensus_specs.eip8453.{context.DEFAULT_TEST_PRESET}")
    monkeypatch.setattr(spec, "config", spec.config._replace(EIP8453_FORK_EPOCH=spec.Epoch(0)))
    return spec


@pytest.fixture
def state(spec):
    """A state after the upgrade at genesis, with 64 validators."""
    pq = import_module(f"eth_consensus_specs.pq.{context.DEFAULT_TEST_PRESET}")
    pre = create_genesis_state(pq, [pq.MAX_EFFECTIVE_BALANCE] * 64, pq.MAX_EFFECTIVE_BALANCE)
    return spec.upgrade_to_eip8453(pre)


def snapshot(spec, weights, seed_epoch):
    return spec.ACSnapshot(
        weights=spec.ACWeights(data=weights),
        seed=spec.Bytes32(bytes([seed_epoch]) * 32),
        seed_epoch=seed_epoch,
    )


def ring_state(spec, dynasty):
    """
    A state at ``dynasty``, in cycle 4 or 5. Snapshot 4 draws validator 0,
    snapshot 5 validator 1 and snapshot 6 validator 2. Cycle 4 holds snapshots 4
    and 5, and in its last dynasty the captured snapshot 6. Cycle 5 holds
    snapshots 5 and 6.
    """
    cycle = dynasty // int(spec.AC_SNAPSHOT_CYCLE_LENGTH)
    assert cycle in (4, 5)
    state = spec.BeaconState()
    state.dynasty = dynasty
    state.ac_snapshots[5 % 3] = snapshot(spec, [0, 1, 0], 30)
    if cycle == 5 or spec.is_last_ac_snapshot_dynasty(state.dynasty):
        state.ac_snapshots[6 % 3] = snapshot(spec, [0, 0, 1], 50)
    if cycle == 4:
        state.ac_snapshots[4 % 3] = snapshot(spec, [1, 0, 0], 10)
    return state


def dynasty_positions(spec):
    """
    Positions of a dynasty in its cycle to check: the first two, the last one
    that still moves a slot, the first that moves none, the middle and the end.
    """
    cycle_length = int(spec.AC_SNAPSHOT_CYCLE_LENGTH)
    slots_per_epoch = int(spec.SLOTS_PER_EPOCH)
    assert slots_per_epoch <= cycle_length
    positions = {0, 1, slots_per_epoch - 1, slots_per_epoch, cycle_length // 2, cycle_length - 1}
    return sorted(position for position in positions if position < cycle_length)


def proposers(spec, state, first_epoch, epoch_count):
    return [
        int(index)
        for epoch in range(first_epoch, first_epoch + epoch_count)
        for index in spec.get_beacon_proposer_indices(state, spec.Epoch(epoch))
    ]


def test_slot_uses_newer_snapshot_once_the_dynasty_passed_its_position(spec):
    cycle_length = int(spec.AC_SNAPSHOT_CYCLE_LENGTH)
    slots_per_epoch = int(spec.SLOTS_PER_EPOCH)
    for position in dynasty_positions(spec):
        state = ring_state(spec, 4 * cycle_length + position)
        # Snapshot 5 draws validator 1, snapshot 4 validator 0
        for slot_position, proposer in enumerate(proposers(spec, state, 60, 1)):
            assert proposer == (1 if slot_position < position else 0)
        if position >= slots_per_epoch:
            assert set(proposers(spec, state, 60, 2)) == {1}


def test_captured_snapshot_draws_no_proposer_before_the_rollover(spec):
    cycle_length = int(spec.AC_SNAPSHOT_CYCLE_LENGTH)
    state = ring_state(spec, 5 * cycle_length - 1)
    # Long after the captured snapshot's seed epoch, and whatever the chain has finalized
    for finalized_epoch in (0, 1000):
        state.finalized_slot = spec.compute_start_slot_at_epoch(spec.Epoch(finalized_epoch))
        assert 2 not in proposers(spec, state, 2000, 2)


def test_dynasty_switch_moves_at_most_one_slot_of_an_epoch(spec):
    cycle_length = int(spec.AC_SNAPSHOT_CYCLE_LENGTH)
    slots_per_epoch = int(spec.SLOTS_PER_EPOCH)
    # Positions of cycle 4, the last of which rolls over into cycle 5
    for position in dynasty_positions(spec):
        before = ring_state(spec, 4 * cycle_length + position)
        after = before.copy()
        spec.advance_dynasty(after)
        assert after.dynasty == before.dynasty + 1
        moved_positions = {
            offset % slots_per_epoch
            for offset, (old, new) in enumerate(
                zip(proposers(spec, before, 60, 2), proposers(spec, after, 60, 2), strict=True)
            )
            if old != new
        }
        assert moved_positions == ({position} if position < slots_per_epoch else set())


def test_draw_follows_weights_and_skips_zero_weight(spec):
    weights = snapshot(spec, [1, 0, 3], 10)
    draws = Counter(
        int(spec.compute_snapshot_proposer_index(weights, spec.Slot(slot))) for slot in range(4000)
    )
    assert set(draws) == {0, 2}
    assert 0.2 < draws[0] / 4000 < 0.3


def test_rollover_needs_only_the_finalized_seal(spec):
    cycle_length = int(spec.AC_SNAPSHOT_CYCLE_LENGTH)
    state = ring_state(spec, 5 * cycle_length - 1)
    state.finalized_checkpoint.height = 1
    # The captured snapshot has seed epoch 50. No later epoch is waited for.
    state.slot = spec.compute_start_slot_at_epoch(spec.Epoch(52))
    state.finalized_slot = spec.compute_start_slot_at_epoch(spec.Epoch(50))
    assert not spec.is_dynasty_ready_to_advance(state)
    state.finalized_slot = spec.compute_start_slot_at_epoch(spec.Epoch(51))
    assert spec.is_dynasty_ready_to_advance(state)


def set_active_snapshots(spec, state):
    """Make the older active snapshot draw validator 0 and the newer one validator 1."""
    for number, validator in ((0, 0), (1, 1)):
        weights = [0] * len(state.validators)
        weights[validator] = 1
        state.ac_snapshots[number] = snapshot(spec, weights, 1 + number)
    epoch = spec.get_current_epoch(state)
    state.proposer_lookahead = spec.ProposerLookahead(data=proposers(spec, state, int(epoch), 2))


@pytest.mark.usefixtures("fake_xmss")
def test_dynasty_entered_after_the_fill_moves_later_epochs_only(spec, state):
    slots_per_epoch = int(spec.SLOTS_PER_EPOCH)
    set_active_snapshots(spec, state)
    assert set(state.proposer_lookahead) == {0}

    # The chain enters dynasty 1 in the first epoch. The two epochs that the
    # lookahead already holds keep their proposers.
    state.dynasty = spec.Dynasty(1)
    spec.process_slots(state, spec.Slot(slots_per_epoch + 1))
    assert set(state.proposer_lookahead[:slots_per_epoch]) == {0}

    # The epoch filled under dynasty 1 draws its first slot from the newer snapshot
    assert list(state.proposer_lookahead[slots_per_epoch:]) == [1] + [0] * (slots_per_epoch - 1)


@pytest.mark.usefixtures("fake_xmss")
def test_block_is_valid_for_the_lookahead_proposer_only(spec, state):
    # Under dynasty 2, the first two slots of an epoch draw from the newer snapshot
    state.dynasty = spec.Dynasty(2)
    set_active_snapshots(spec, state)
    for slot, proposer in ((1, 1), (2, 0)):
        spec.process_slots(state, spec.Slot(slot))
        assert spec.get_beacon_proposer_index(state) == proposer
        block = build_empty_block(spec, state, spec.Slot(slot))
        assert block.proposer_index == proposer
        for index in range(len(state.validators)):
            block.proposer_index = spec.ValidatorIndex(index)
            if index == proposer:
                spec.process_block_header(state.copy(), block)
            else:
                with pytest.raises(AssertionError):
                    spec.process_block_header(state.copy(), block)


def test_first_cycle_draws_from_the_bootstrap_snapshot(spec, state):
    cycle_length = int(spec.AC_SNAPSHOT_CYCLE_LENGTH)
    bootstrap = state.ac_snapshots[0]
    assert state.ac_snapshots[1] == bootstrap
    epoch = int(spec.get_current_epoch(state)) + 2
    start_slot = int(spec.compute_start_slot_at_epoch(spec.Epoch(epoch)))
    bootstrap_proposers = [
        int(spec.compute_snapshot_proposer_index(bootstrap, spec.Slot(start_slot + offset)))
        for offset in range(2 * int(spec.SLOTS_PER_EPOCH))
    ]
    assert len(set(bootstrap_proposers)) > 1
    # Through the first cycle, both active snapshots are the bootstrap snapshot
    for position in dynasty_positions(spec):
        state.dynasty = spec.Dynasty(position)
        assert proposers(spec, state, epoch, 2) == bootstrap_proposers
    # The first captured snapshot draws from the first rollover on
    state.ac_snapshots[2] = snapshot(spec, [0, 1] + [0] * (len(state.validators) - 2), 9)
    state.dynasty = spec.Dynasty(cycle_length - 1)
    assert proposers(spec, state, epoch, 2) == bootstrap_proposers
    state.dynasty = spec.Dynasty(cycle_length + 1)
    assert proposers(spec, state, epoch, 1)[0] == 1


def lookahead_proposer(spec, dynasty, snapshots, slot):
    """
    The rule written out: the proposer of ``slot`` drawn under ``dynasty`` from
    the ring ``snapshots``.
    """
    cycle, dynasty_position = divmod(int(dynasty), int(spec.AC_SNAPSHOT_CYCLE_LENGTH))
    slot_position = int(slot) % int(spec.SLOTS_PER_EPOCH)
    snapshot_number = cycle + 1 if slot_position < dynasty_position else cycle
    proposer = spec.compute_snapshot_proposer_index(snapshots[snapshot_number % 3], spec.Slot(slot))
    return snapshot_number, proposer


def test_chain_of_blocks_follows_the_snapshots_through_two_rollovers(spec, state, monkeypatch):
    """
    Real blocks with every validator's FG vote, from the upgrade through two
    rollovers. Every block is signed by the lookahead proposer and by no other
    validator, and each lookahead entry is the draw under the dynasty and the
    snapshots that the chain had when the entry was filled. Two chains that
    then run one dynasty apart name different proposers in one slot of an epoch.
    """
    if spec.AC_SNAPSHOT_CYCLE_LENGTH > 16:
        pytest.skip("two cycles of the mainnet preset take over a thousand blocks")
    monkeypatch.setattr(spec.stark, "VerifyAggregates", lambda statements, proof: True)
    record = spec.FinalitySigningRecord(targets={}, timeouts={}, finality_locks={}, rounds=set())
    cycle_length = int(spec.AC_SNAPSHOT_CYCLE_LENGTH)
    slots_per_epoch = int(spec.SLOTS_PER_EPOCH)
    validator_count = len(state.validators)
    # Every committee of round 0, whose leaf the votes use, has reached its slot
    first_voting_slot = int(spec.SLOTS_PER_ROUND) - 1

    # The proposers of the first two epochs were announced before the upgrade
    announced = [int(index) for index in state.proposer_lookahead]
    # For each later epoch, the dynasty and the snapshots when its proposers were drawn
    fills = {}
    drawn_snapshot_numbers = set()
    fork_state = None
    slot = 0
    while fork_state is None or 3 not in drawn_snapshot_numbers:
        slot += 1
        assert slot < 40 * cycle_length
        entry_state = state.copy()
        spec.process_slots(state, spec.Slot(slot))
        epoch = slot // slots_per_epoch
        if slot % slots_per_epoch == 0:
            # Epoch processing just drew the proposers of the next epoch
            fills[epoch + 1] = (
                int(state.dynasty),
                [snapshot.copy() for snapshot in state.ac_snapshots],
            )
        # The closed form reads the same proposer from the parent's state
        expected = spec.get_proposer_index_at_slot(entry_state, spec.Slot(slot))
        if epoch < 2:
            proposer = announced[slot]
        else:
            snapshot_number, proposer = lookahead_proposer(spec, *fills[epoch], slot)
            drawn_snapshot_numbers.add(snapshot_number)
        assert expected == proposer
        assert spec.get_beacon_proposer_index(state) == proposer

        block = build_empty_block(spec, state, spec.Slot(slot))
        assert block.proposer_index == proposer
        other_block = block.copy()
        other_block.proposer_index = spec.ValidatorIndex((int(proposer) + 1) % validator_count)
        with pytest.raises(AssertionError):
            spec.process_block_header(state.copy(), other_block)
        if slot >= first_voting_slot:
            data = spec.get_finality_attestation_data(record, state.target_checkpoint, entry_state)
            block.body.attestations.append(full_attestation(spec, state, data))
        parent_state = state.copy()
        spec.process_block(state, block)
        # Keep a block of the third cycle that enters a dynasty which moves a slot
        dynasty_position = int(parent_state.dynasty) % cycle_length
        if (
            fork_state is None
            and parent_state.dynasty > 2 * cycle_length
            and dynasty_position < slots_per_epoch
            and state.dynasty > parent_state.dynasty
        ):
            fork_state, entering_block = parent_state, block.copy()

    # Cycle 0 drew from the bootstrap snapshot, cycle 1 from it and the first
    # captured snapshot, cycle 2 from the first two captured snapshots
    assert state.dynasty // cycle_length == 2
    assert drawn_snapshot_numbers == {0, 1, 2, 3}

    # Two chains from one state: one takes the block that enters the next
    # dynasty, the other only empty slots
    assert fork_state.dynasty // cycle_length == 2
    behind = fork_state.copy()
    ahead = fork_state.copy()
    spec.process_block(ahead, entering_block)
    dynasty_position = int(behind.dynasty) % cycle_length
    target_slot = (int(fork_state.slot) // slots_per_epoch + 3) * slots_per_epoch
    spec.process_slots(behind, spec.Slot(target_slot))
    spec.process_slots(ahead, spec.Slot(target_slot))
    assert ahead.dynasty == behind.dynasty + 1
    # Outside the one slot position that the dynasty moved, they name the same proposer
    for index in range(len(behind.proposer_lookahead)):
        if index % slots_per_epoch != dynasty_position:
            assert behind.proposer_lookahead[index] == ahead.proposer_lookahead[index]
    # At that position the two draws come from the two active snapshots
    moved_slot = spec.Slot(target_slot + dynasty_position)
    older, newer = behind.ac_snapshots[2 % 3], behind.ac_snapshots[3 % 3]
    assert behind.proposer_lookahead[dynasty_position] == spec.compute_snapshot_proposer_index(
        older, moved_slot
    )
    assert ahead.proposer_lookahead[dynasty_position] == spec.compute_snapshot_proposer_index(
        newer, moved_slot
    )
