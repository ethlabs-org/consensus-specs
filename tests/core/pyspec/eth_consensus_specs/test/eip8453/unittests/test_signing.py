"""Persistent FG signing records and repeated attestation selection."""

import copy
from importlib import import_module

import pytest

from eth_consensus_specs.test import context


@pytest.fixture
def spec(preset):
    return import_module(f"eth_consensus_specs.eip8453.{context.DEFAULT_TEST_PRESET}")


@pytest.fixture
def record(spec):
    return spec.FinalitySigningRecord(targets={}, timeouts={}, finality_locks={}, rounds=set())


def checkpoint(spec, height, root_byte):
    return spec.HeightCheckpoint(height=height, root=spec.Root(bytes([root_byte]) * 32))


def entry_state(spec, height, justified=None, pending=None):
    """The state in which a chain entered ``height``."""
    return spec.BeaconState(
        target_checkpoint=spec.HeightCheckpoint(height=height),
        justified_checkpoint=justified or spec.HeightCheckpoint(),
        pending_finality=spec.PendingFinality(checkpoint=pending or spec.HeightCheckpoint()),
    )


def test_repeated_target_suppresses_duplicate(spec, record):
    target = checkpoint(spec, 1, 1)
    empty = spec.HeightCheckpoint.empty()
    entry = entry_state(spec, 1)
    data = spec.get_finality_attestation_data(record, target, entry)
    assert data is not None
    assert data.target == target
    assert not data.timeout
    assert data.finality == empty
    spec.record_finality_attestation(record, data, spec.Round(len(record.rounds)))

    assert record.targets == {target.height: target.root}
    assert record.timeouts == {}
    assert record.finality_locks == {}
    assert spec.get_finality_attestation_data(record, target, entry) is None


def test_distinct_targets_timeout_and_suppress_finality(spec, record):
    first = checkpoint(spec, 1, 1)
    second = checkpoint(spec, 1, 2)
    third = checkpoint(spec, 1, 3)
    entry = entry_state(spec, 1)
    data = spec.get_finality_attestation_data(record, first, entry)
    assert data is not None
    spec.record_finality_attestation(record, data, spec.Round(len(record.rounds)))

    assert spec.is_finality_pair_permitted(record, first)
    assert not spec.is_finality_pair_permitted(record, second)
    data = spec.get_finality_attestation_data(record, second, entry)
    assert data is not None
    assert data.target == second
    assert data.timeout
    spec.record_finality_attestation(record, data, spec.Round(len(record.rounds)))

    assert record.targets == {first.height: first.root}
    assert record.timeouts == {first.height: {second.root}}
    assert not spec.is_finality_pair_permitted(record, first)
    assert not spec.is_finality_pair_permitted(record, second)
    for target in (first, second):
        assert spec.get_finality_attestation_data(record, target, entry) is None

    data = spec.get_finality_attestation_data(record, third, entry)
    assert data is not None
    assert data.target == third
    assert data.timeout
    spec.record_finality_attestation(record, data, spec.Round(len(record.rounds)))
    assert record.timeouts == {first.height: {second.root, third.root}}


def test_finality_lock_allows_same_root_and_rejects_distinct_root(spec, record):
    locked = checkpoint(spec, 1, 1)
    conflicting = checkpoint(spec, 1, 2)
    target = checkpoint(spec, 2, 3)
    empty = spec.HeightCheckpoint.empty()
    data = spec.get_finality_attestation_data(record, target, entry_state(spec, 2, locked))
    assert data is not None
    assert data.finality == locked
    spec.record_finality_attestation(record, data, spec.Round(len(record.rounds)))
    assert record.finality_locks == {locked.height: locked.root}

    next_target = checkpoint(spec, 3, 4)
    # A pending justification at the locked height is offered only for the
    # locked root
    data = spec.get_finality_attestation_data(
        record, next_target, entry_state(spec, 3, locked, pending=locked)
    )
    assert data is not None
    assert data.finality == locked
    data = spec.get_finality_attestation_data(
        record, next_target, entry_state(spec, 3, conflicting, pending=conflicting)
    )
    assert data is not None
    assert data.finality == empty

    entry = entry_state(spec, 1)
    assert spec.get_finality_attestation_data(record, conflicting, entry) is None
    data = spec.get_finality_attestation_data(record, locked, entry)
    assert data is not None
    assert data.target == locked
    assert not data.timeout


def test_finality_pair_comes_from_entry_state(spec, record):
    older = checkpoint(spec, 1, 1)
    newer = checkpoint(spec, 2, 2)
    blocked = checkpoint(spec, 3, 3)
    empty = spec.HeightCheckpoint.empty()
    record.targets[blocked.height] = blocked.root
    record.timeouts[blocked.height] = {checkpoint(spec, 3, 9).root}

    # The previous height is justified: the predecessor is offered, also when
    # its pending entry has gone because a later state finalized it
    entry = entry_state(spec, 4, blocked)
    assert spec.get_finality_vote(record, entry) == empty
    entry = entry_state(spec, 3, newer)
    assert spec.get_finality_vote(record, entry) == newer

    # Otherwise the pending justification is offered when the record permits it
    entry = entry_state(spec, 5, blocked, pending=older)
    assert spec.get_finality_vote(record, entry) == older
    entry = entry_state(spec, 5, blocked, pending=newer)
    assert spec.get_finality_vote(record, entry) == newer
    entry = entry_state(spec, 5, blocked, pending=blocked)
    assert spec.get_finality_vote(record, entry) == empty
    assert spec.get_finality_vote(record, entry_state(spec, 1)) == empty


def test_second_attestation_in_a_round_is_refused(spec, record):
    # An attestation is signed at the XMSS leaf of its round
    data = spec.AttestationData(
        target=spec.HeightCheckpoint(height=1, root=spec.Root(b"\x01" * 32)),
        timeout=False,
        finality=spec.HeightCheckpoint(),
    )
    spec.record_finality_attestation(record, data, spec.Round(3))
    other = data.copy()
    other.target = spec.HeightCheckpoint(height=2, root=spec.Root(b"\x02" * 32))
    with pytest.raises(AssertionError):
        spec.record_finality_attestation(record, other, spec.Round(3))
    spec.record_finality_attestation(record, other, spec.Round(4))
    assert record.rounds == {spec.Round(3), spec.Round(4)}


def test_entry_state_must_be_at_target_height(spec, record):
    with pytest.raises(AssertionError):
        spec.get_finality_attestation_data(record, checkpoint(spec, 2, 1), entry_state(spec, 1))


def leaf_index(spec, data, round, overflow):
    return spec.compute_xmss_attestation_leaf_index(data, spec.Round(round), overflow)


def test_first_timeout_uses_a_height_leaf_and_later_timeouts_overflow(spec, record):
    entry = entry_state(spec, 5)
    target_base = spec.XMSS_RESERVED_LEAVES
    first_timeout_base = target_base + spec.XMSS_TARGET_LEAVES
    overflow_base = first_timeout_base + spec.XMSS_FIRST_TIMEOUT_LEAVES
    expected = [
        # target vote, first timeout, second timeout at height 5
        (False, target_base + 5),
        (False, first_timeout_base + 5),
        (True, overflow_base + 9),
    ]
    for root_byte, round, (overflow, leaf) in zip((1, 2, 3), (7, 8, 9), expected, strict=True):
        data = spec.get_finality_attestation_data(record, checkpoint(spec, 5, root_byte), entry)
        assert data is not None
        assert bool(spec.record_finality_attestation(record, data, spec.Round(round))) == overflow
        assert leaf_index(spec, data, round, overflow) == leaf

    # The first timeout at the next height uses that height's leaf again
    data = spec.AttestationData(target=checkpoint(spec, 6, 4), timeout=True)
    record.targets[6] = checkpoint(spec, 6, 5).root
    assert not spec.record_finality_attestation(record, data, spec.Round(10))
    assert leaf_index(spec, data, 10, overflow=False) == first_timeout_base + 6


def test_target_vote_has_no_fallback_after_an_interrupted_duty(spec, record):
    # The target leaf of height 1 is reserved, and the validator crashes
    # before signing
    target = checkpoint(spec, 1, 1)
    entry = entry_state(spec, 1)
    data = spec.get_finality_attestation_data(record, target, entry)
    assert not spec.record_finality_attestation(record, data, spec.Round(1))

    # After a restart the target vote is not signed again at another leaf
    assert spec.get_finality_attestation_data(record, target, entry) is None
    before = copy.deepcopy(record)
    with pytest.raises(AssertionError):
        spec.record_finality_attestation(record, data, spec.Round(2))
    assert record == before


def test_timeout_overflows_after_an_interrupted_first_timeout(spec, record):
    # The first timeout leaf of height 1 is reserved, and the validator
    # crashes before signing
    entry = entry_state(spec, 1)
    record.targets[1] = checkpoint(spec, 1, 1).root
    first = checkpoint(spec, 1, 2)
    data = spec.get_finality_attestation_data(record, first, entry)
    assert data.timeout
    assert not spec.record_finality_attestation(record, data, spec.Round(1))

    # The same timeout is not signed again, and another one uses the overflow
    # leaf of its round
    assert spec.get_finality_attestation_data(record, first, entry) is None
    data = spec.get_finality_attestation_data(record, checkpoint(spec, 1, 3), entry)
    assert spec.record_finality_attestation(record, data, spec.Round(2))


def test_height_past_its_leaf_range_is_refused(spec, record):
    data = spec.AttestationData(
        target=spec.HeightCheckpoint(height=spec.XMSS_TARGET_LEAVES, root=spec.Root(b"\x01" * 32)),
        timeout=False,
    )
    with pytest.raises(AssertionError):
        spec.record_finality_attestation(record, data, spec.Round(1))
    assert record == spec.FinalitySigningRecord(
        targets={}, timeouts={}, finality_locks={}, rounds=set()
    )
