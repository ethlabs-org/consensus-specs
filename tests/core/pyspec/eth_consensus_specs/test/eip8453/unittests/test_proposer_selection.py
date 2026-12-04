"""Proposers drawn from the sealed AC snapshots."""

from collections import Counter
from importlib import import_module

import pytest

from eth_consensus_specs.test import context

FAR = "far"


@pytest.fixture
def spec(preset):
    return import_module(f"eth_consensus_specs.eip8453.{context.DEFAULT_TEST_PRESET}")


def snapshot(spec, weights, seed_epoch, capture_dynasty=0):
    return spec.ACSnapshot(
        weights=spec.ACWeights(data=weights),
        seed=spec.Bytes32(bytes([seed_epoch]) * 32),
        seed_epoch=seed_epoch,
        capture_dynasty=capture_dynasty,
    )


def ring_state(spec, last_dynasty, newest_seed_epoch=50):
    """
    A state in cycle 4 whose ring holds snapshot 4 (seed epoch 10, validator 0),
    snapshot 5 (seed epoch 30, validator 1) and, in the last dynasty of the
    cycle, snapshot 6 (seed epoch ``newest_seed_epoch``, validator 2), captured
    in the middle of cycle 4.
    """
    cycle_length = int(spec.AC_SNAPSHOT_CYCLE_LENGTH)
    state = spec.BeaconState()
    state.dynasty = 5 * cycle_length - 1 if last_dynasty else 4 * cycle_length
    state.ac_snapshots[4 % 3] = snapshot(spec, [1, 0, 0], 10)
    state.ac_snapshots[5 % 3] = snapshot(spec, [0, 1, 0], 30)
    if last_dynasty:
        capture_dynasty = 4 * cycle_length + spec.AC_CAPTURE_DYNASTY - 1
        state.ac_snapshots[6 % 3] = snapshot(spec, [0, 0, 1], newest_seed_epoch, capture_dynasty)
    return state


@pytest.mark.parametrize(
    ("last_dynasty", "epoch", "finalized_epoch", "expected"),
    [
        # Snapshot 5 starts at its seed epoch plus the delay, once its seal is final
        (False, 37, 100, 4),
        (False, 38, 100, 5),
        (False, 38, 30, 4),
        (False, 38, 31, 5),
        (False, 38, FAR, 5),
        # In the last dynasty, the captured snapshot 6 is tried first
        (True, 57, 100, 5),
        (True, 58, 100, 6),
        (True, 58, 50, 5),
        (True, 58, FAR, 6),
    ],
)
def test_proposer_snapshot_number(spec, last_dynasty, epoch, finalized_epoch, expected):
    state = ring_state(spec, last_dynasty)
    if finalized_epoch == FAR:
        finalized_epoch = spec.FAR_FUTURE_EPOCH
    number = spec.get_proposer_snapshot_number(
        state, spec.Epoch(epoch), spec.Epoch(finalized_epoch)
    )
    assert number == expected


def test_draw_follows_weights_and_skips_zero_weight(spec):
    weights = snapshot(spec, [1, 0, 3], 10)
    draws = Counter(
        int(spec.compute_snapshot_proposer_index(weights, spec.Slot(slot))) for slot in range(4000)
    )
    assert set(draws) == {0, 2}
    assert 0.2 < draws[0] / 4000 < 0.3


def test_valid_proposer_is_clock_due_or_finalized(spec):
    state = ring_state(spec, last_dynasty=False)
    state.slot = spec.compute_start_slot_at_epoch(spec.Epoch(38))
    # The chain has not finalized snapshot 5's seal, but it is due by the clock
    state.finalized_slot = spec.compute_start_slot_at_epoch(spec.Epoch(20))
    state.proposer_lookahead = spec.ProposerLookahead(
        data=list(spec.get_beacon_proposer_indices(state, spec.Epoch(38)))
        + list(spec.get_beacon_proposer_indices(state, spec.Epoch(39)))
    )
    assert state.proposer_lookahead[0] == 1
    assert spec.is_valid_proposer_index(state, spec.ValidatorIndex(1))
    assert spec.is_valid_proposer_index(state, spec.ValidatorIndex(0))
    assert not spec.is_valid_proposer_index(state, spec.ValidatorIndex(2))


def test_rollover_waits_until_newer_snapshot_selects_proposers(spec):
    # A fast cycle: snapshot 6 is sealed and final before snapshot 5 selects proposers
    finalized = ring_state(spec, last_dynasty=True, newest_seed_epoch=33)
    finalized.finalized_checkpoint.height = 1
    finalized.finalized_slot = spec.compute_start_slot_at_epoch(spec.Epoch(35))
    finalized.slot = spec.compute_start_slot_at_epoch(spec.Epoch(36))
    assert not spec.is_dynasty_ready_to_advance(finalized)

    # Snapshot 5 selects from epoch 38, so the chain may roll over into cycle 5
    parent = finalized.copy()
    parent.slot = spec.compute_start_slot_at_epoch(spec.Epoch(38))
    assert spec.is_dynasty_ready_to_advance(parent)
    spec.advance_dynasty(parent)
    parent.proposer_lookahead = spec.ProposerLookahead(
        data=list(spec.get_beacon_proposer_indices(parent, spec.Epoch(38)))
        + list(spec.get_beacon_proposer_indices(parent, spec.Epoch(39)))
    )

    # A node whose finalized block has not rolled over elects a valid proposer
    elected = spec.get_snapshot_proposer_index(finalized, parent.slot, spec.Epoch(35))
    assert elected == 1
    assert spec.is_valid_proposer_index(parent, elected)
