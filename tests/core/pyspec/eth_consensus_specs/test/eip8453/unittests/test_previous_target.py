"""Inclusion of attestations for the previous target."""

from importlib import import_module

import pytest

from eth_consensus_specs.test import context
from eth_consensus_specs.test.helpers.genesis import create_genesis_state

from .test_height_events import full_attestation

pytestmark = pytest.mark.usefixtures("fake_xmss")


@pytest.fixture
def spec(preset, monkeypatch):
    spec = import_module(f"eth_consensus_specs.eip8453.{context.DEFAULT_TEST_PRESET}")
    monkeypatch.setattr(spec, "config", spec.config._replace(EIP8453_FORK_EPOCH=spec.Epoch(0)))
    monkeypatch.setattr(spec.stark, "VerifyAggregates", lambda statements, proof: True)
    return spec


def checkpoint(spec, height, root_byte):
    return spec.HeightCheckpoint(height=height, root=spec.Root(bytes([root_byte]) * 32))


@pytest.fixture
def state(spec):
    """
    A state at height 3 whose previous target is height 2, in the epoch after
    it, with height 1 justified and pending.
    """
    pq = import_module(f"eth_consensus_specs.pq.{context.DEFAULT_TEST_PRESET}")
    pre = create_genesis_state(pq, [pq.MAX_EFFECTIVE_BALANCE] * 64, pq.MAX_EFFECTIVE_BALANCE)
    state = spec.upgrade_to_eip8453(pre)
    spec.process_slots(state, spec.Slot(spec.SLOTS_PER_EPOCH + 1))
    count = len(state.validators)
    no = spec.Boolean(value=False)
    state.previous_target_checkpoint = checkpoint(spec, 2, 2)
    state.previous_target_slot = spec.Slot(1)
    state.target_checkpoint = checkpoint(spec, 3, 3)
    state.target_slot = spec.Slot(spec.SLOTS_PER_EPOCH)
    state.justified_checkpoint = checkpoint(spec, 1, 1)
    state.pending_finality = spec.PendingFinality(
        checkpoint=checkpoint(spec, 1, 1),
        participation=spec.HeightParticipation(data=[no] * count),
    )
    return state


def test_upgrade_has_no_previous_target(spec):
    pq = import_module(f"eth_consensus_specs.pq.{context.DEFAULT_TEST_PRESET}")
    pre = create_genesis_state(pq, [pq.MAX_EFFECTIVE_BALANCE] * 64, pq.MAX_EFFECTIVE_BALANCE)
    pq.process_slots(pre, pq.Slot(2 * pq.SLOTS_PER_EPOCH))
    pre.randao_mixes[1] = pq.Bytes32(b"\x11" * 32)
    state = spec.upgrade_to_eip8453(pre)
    assert (
        state.justified_checkpoint
        == state.finalized_checkpoint
        == spec.HeightCheckpoint(height=0, root=pre.finalized_checkpoint.root)
    )
    assert state.target_checkpoint == spec.HeightCheckpoint(
        height=1, root=pre.latest_block_header.hash_tree_root()
    )
    assert not spec.has_pending_finality(state)
    assert state.dynasty == 0
    assert state.dynasty_start_slot == state.previous_dynasty_start_slot == pre.slot
    assert state.ac_snapshots[0] == state.ac_snapshots[1]
    assert state.ac_snapshots[0].seed_epoch == 1
    assert state.ac_snapshots[0].seed == pre.randao_mixes[1]
    assert state.ac_snapshots[2] == spec.ACSnapshot.empty()
    assert state.previous_target_checkpoint == spec.HeightCheckpoint()
    # A row naming the empty previous target is not includable
    data = spec.AttestationData(target=spec.HeightCheckpoint())
    assert not spec.is_previous_target_attestation_data(state, data)


def test_advance_height_keeps_the_previous_target(spec, state):
    target, target_slot = state.target_checkpoint.copy(), state.target_slot
    spec.advance_height(state)
    assert state.previous_target_checkpoint == target
    assert state.previous_target_slot == target_slot
    assert state.target_checkpoint.height == 4


def test_previous_target_counts_only_for_pending_finality(spec, state):
    data = spec.AttestationData(
        target=state.previous_target_checkpoint, timeout=False, finality=checkpoint(spec, 1, 1)
    )
    before = state.copy()
    spec.process_attestation(state, full_attestation(spec, state, data))
    signers = spec.get_attesting_indices(state, full_attestation(spec, state, data))
    assert len(signers) > 0
    assert all(state.pending_finality.participation[i] for i in signers)
    # No progress, target, flag or balance change
    assert state.progress_participation == before.progress_participation
    assert state.target_participation == before.target_participation
    assert state.rewarded_flags == before.rewarded_flags
    assert state.balances == before.balances


def test_previous_target_with_pending_pair_is_valid(spec, state):
    data = spec.AttestationData(
        target=state.previous_target_checkpoint, timeout=False, finality=checkpoint(spec, 1, 1)
    )
    assert spec.is_valid_attestation_data(state, data)


@pytest.mark.parametrize(
    "finality",
    [
        lambda spec: checkpoint(spec, 1, 9),  # the pending height with another root
        lambda spec: spec.HeightCheckpoint.empty(),  # no finality pair
    ],
)
def test_previous_target_without_pending_pair_is_invalid(spec, state, finality):
    data = spec.AttestationData(
        target=state.previous_target_checkpoint, timeout=False, finality=finality(spec)
    )
    assert spec.is_well_formed_attestation_data(data)
    assert not spec.is_valid_attestation_data(state, data)
    with pytest.raises(AssertionError):
        spec.process_attestation(state, full_attestation(spec, state, data))


def test_empty_finality_pair_without_pending_justification_is_invalid(spec, state):
    # With no pending justification, an empty finality pair must not match the
    # empty pending entry
    state.pending_finality = spec.PendingFinality.empty()
    data = spec.AttestationData(
        target=state.previous_target_checkpoint,
        timeout=False,
        finality=spec.HeightCheckpoint.empty(),
    )
    assert spec.is_well_formed_attestation_data(data)
    assert not spec.is_valid_attestation_data(state, data)
    with pytest.raises(AssertionError):
        spec.process_attestation(state, full_attestation(spec, state, data))


def test_current_target_without_pending_pair_is_valid(spec, state):
    data = spec.AttestationData(
        target=state.target_checkpoint, timeout=False, finality=checkpoint(spec, 1, 9)
    )
    assert spec.is_valid_attestation_data(state, data)
    before = state.copy()
    spec.process_attestation(state, full_attestation(spec, state, data))
    # Progress and target count; the pending justification does not
    assert state.progress_participation != before.progress_participation
    assert state.target_participation != before.target_participation
    assert state.pending_finality == before.pending_finality


@pytest.fixture
def state_with_reward_duty(spec, state):
    # Open a duty for committee zero with the fixture's target and pending pair.
    duty_slot = spec.compute_attestation_committee_slot(
        spec.get_current_round(state) + 1, spec.CommitteeIndex(0)
    )
    pair = state.justified_checkpoint.copy()
    state.justified_checkpoint = state.finalized_checkpoint.copy()
    spec.process_slots(state, duty_slot - 1)
    state.justified_checkpoint = pair
    spec.process_slots(state, duty_slot + 2)
    return state, duty_slot


def test_current_target_still_credits_flags(spec, state_with_reward_duty):
    state, _ = state_with_reward_duty
    data = spec.AttestationData(
        target=state.target_checkpoint, timeout=False, finality=checkpoint(spec, 1, 1)
    )
    before = state.copy()
    spec.process_attestation(state, full_attestation(spec, state, data))
    assert state.rewarded_flags != before.rewarded_flags
    assert state.target_participation != before.target_participation


def test_attestation_waits_for_its_committee_slot(spec, state):
    data = spec.AttestationData(
        target=state.target_checkpoint, timeout=False, finality=spec.HeightCheckpoint.empty()
    )
    epoch = spec.get_attestation_epoch(state, data)
    round = spec.get_current_round(state)
    # Of the committees with members, the earliest and the latest in this round
    first_index = None
    index = None
    for committee in range(spec.ATTESTATION_COMMITTEES_PER_ROUND):
        committee_index = spec.CommitteeIndex(committee)
        if len(spec.get_attestation_committee(state, epoch, committee_index)) == 0:
            continue
        committee_slot = spec.compute_attestation_committee_slot(round, committee_index)
        if first_index is None or committee_slot < spec.compute_attestation_committee_slot(
            round, first_index
        ):
            first_index = committee_index
        if index is None or committee_slot > spec.compute_attestation_committee_slot(round, index):
            index = committee_index
    committee_slot = spec.compute_attestation_committee_slot(round, index)
    assert committee_slot > state.slot + 1
    members = spec.get_attestation_committee(state, epoch, index)
    committee_bits = spec.AttestationCommitteeBits()
    committee_bits[index] = True
    attestation = spec.Attestation(
        aggregation_bits=spec.AggregationBits(data=[True] * len(members)),
        data=data,
        committee_bits=committee_bits,
        round=round,
        epoch=epoch,
    )

    aggregates = [(attestation, list(members))]
    # Together with a committee whose slot has passed, the latest committee
    # still holds an aggregate back. With few validators, every committee with
    # members can share one slot, as on mainnet here.
    if spec.compute_attestation_committee_slot(round, first_index) < committee_slot:
        first_members = spec.get_attestation_committee(state, epoch, first_index)
        both_bits = spec.AttestationCommitteeBits()
        both_bits[first_index] = True
        both_bits[index] = True
        both_size = len(first_members) + len(members)
        both = spec.Attestation(
            aggregation_bits=spec.AggregationBits(data=[True] * both_size),
            data=data,
            committee_bits=both_bits,
            round=round,
            epoch=epoch,
        )
        aggregates.append((both, list(first_members) + list(members)))

    # One slot before the latest committee's slot, the votes are refused
    spec.process_slots(state, committee_slot - 1)
    for aggregate, _ in aggregates:
        with pytest.raises(AssertionError):
            spec.process_attestation(state.copy(), aggregate)

    # In that committee's slot, they count
    spec.process_slots(state, committee_slot)
    for aggregate, voters in aggregates:
        post = state.copy()
        spec.process_attestation(post, aggregate)
        assert all(post.progress_participation[voter] for voter in voters)


def test_target_two_heights_back_is_not_included(spec, state):
    data = spec.AttestationData(target=checkpoint(spec, 1, 1), timeout=False)
    assert not spec.is_valid_attestation_data(state, data)
    with pytest.raises(AssertionError):
        spec.process_attestation(state, full_attestation(spec, state, data))


def test_previous_target_uses_its_epoch_committees(spec, state):
    # A validator that became eligible in the current epoch is in the
    # committees of the current target's epoch, not of the previous target's
    late = len(state.validators) - 1
    state.validators[late].activation_eligibility_epoch = spec.Epoch(1)
    previous = spec.AttestationData(target=state.previous_target_checkpoint)
    current = spec.AttestationData(target=state.target_checkpoint)
    assert spec.get_attestation_epoch(state, previous) == 0
    assert spec.get_attestation_epoch(state, current) == 1
    index = spec.CommitteeIndex(late % spec.ATTESTATION_COMMITTEES_PER_ROUND)
    assert late not in spec.get_attestation_committee(state, spec.Epoch(0), index)
    assert late in spec.get_attestation_committee(state, spec.Epoch(1), index)
    signers = spec.get_attesting_indices(state, full_attestation(spec, state, previous))
    assert late not in signers


def apply_rows(spec, state, first_duty_slot, previous_first):
    """
    Apply a previous-target row and a current-target row with the same pending
    pair in the given order. Return the proposer reward they paid.
    """
    pair = checkpoint(spec, 1, 1)
    previous = spec.AttestationData(
        target=state.previous_target_checkpoint, timeout=False, finality=pair
    )
    current = spec.AttestationData(target=state.target_checkpoint, timeout=False, finality=pair)
    rows = [previous, current] if previous_first else [current, previous]
    proposer = spec.get_beacon_proposer_index(state)
    before = state.balances[proposer]
    for data in rows:
        spec.process_attestation(state, full_attestation(spec, state, data))
    # Each completed duty since the pair became pending can earn a flag.
    eligible = {
        index
        for slot in range(first_duty_slot, state.slot)
        for index in spec.get_fg_duty_positions(state, spec.Slot(slot))
    }
    signers = spec.get_attesting_indices(state, full_attestation(spec, state, current))
    for index in signers:
        assert spec.has_flag(state.rewarded_flags[index], spec.FINALITY_FLAG_INDEX) == (
            index in eligible
        )
        assert state.pending_finality.participation[index]
    return state.balances[proposer] - before


def test_current_row_earns_finality_flag_in_either_order(spec, state_with_reward_duty):
    state, first_duty_slot = state_with_reward_duty
    first, second = state.copy(), state.copy()
    previous_first_reward = apply_rows(spec, first, first_duty_slot, previous_first=True)
    current_first_reward = apply_rows(spec, second, first_duty_slot, previous_first=False)
    assert previous_first_reward > 0
    assert previous_first_reward == current_first_reward
    # A repeated current row in the same round pays nothing more
    current = spec.AttestationData(
        target=second.target_checkpoint, timeout=False, finality=checkpoint(spec, 1, 1)
    )
    proposer = spec.get_beacon_proposer_index(second)
    before = second.balances[proposer]
    spec.process_attestation(second, full_attestation(spec, second, current))
    assert second.balances[proposer] == before
