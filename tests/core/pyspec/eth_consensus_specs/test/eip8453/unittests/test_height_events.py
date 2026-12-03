"""Justification, finalization and pending finality retention in ``process_height_events``."""

from importlib import import_module

import pytest

from eth_consensus_specs.test import context
from eth_consensus_specs.test.helpers.block import build_empty_block
from eth_consensus_specs.test.helpers.genesis import create_genesis_state
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block

pytestmark = pytest.mark.usefixtures("fake_xmss")


@pytest.fixture
def spec(preset):
    return import_module(f"eth_consensus_specs.eip8453.{context.DEFAULT_TEST_PRESET}")


def checkpoint(spec, height, root_byte):
    return spec.HeightCheckpoint(height=height, root=spec.Root(bytes([root_byte]) * 32))


def state_at(spec, height, justified_height, finalized_height, slot_offset=0):
    """
    A state at ``height`` whose current target has a quorum of target votes.
    """
    pq = import_module(f"eth_consensus_specs.pq.{context.DEFAULT_TEST_PRESET}")
    pre = create_genesis_state(pq, [pq.MAX_EFFECTIVE_BALANCE] * 64, pq.MAX_EFFECTIVE_BALANCE)
    state = spec.upgrade_to_eip8453(pre)
    count = len(state.validators)
    no, yes = spec.Boolean(False), spec.Boolean(True)  # noqa: FBT003
    state.target_checkpoint = checkpoint(spec, height, height)
    state.target_slot = state.slot
    state.slot += slot_offset
    state.justified_checkpoint = checkpoint(spec, justified_height, justified_height)
    state.finalized_checkpoint = checkpoint(spec, finalized_height, finalized_height)
    if justified_height > finalized_height:
        state.pending_finality = spec.PendingFinality(
            checkpoint=checkpoint(spec, justified_height, justified_height),
            participation=spec.HeightParticipation(data=[no] * count),
        )
    state.target_participation = spec.HeightParticipation(data=[yes] * count)
    state.progress_participation = spec.HeightParticipation(data=[yes] * count)
    return state


@pytest.mark.parametrize(
    ("scores", "expected"),
    [
        ((4, 4, 4), True),
        ((8, 4, 4), False),
        ((4, 4, 8), True),
        ((65536,) * 3, False),
        ((2**64 - 1, 4, 4), False),
    ],
)
def test_weighted_quorum_at_exact_boundary(spec, scores, expected):
    state = spec.BeaconState()
    for score in scores:
        state.validators.append(
            spec.Validator(
                effective_balance=spec.MAX_EFFECTIVE_BALANCE_ELECTRA,
                exit_epoch=spec.FAR_FUTURE_EPOCH,
            )
        )
        state.inactivity_scores.append(score)
    weights = spec.DynastyWeights(data=[2048] * 3)
    state.previous_dynasty_weights = weights
    state.dynasty_weights = weights
    participation = spec.HeightParticipation(data=[spec.Boolean(value=i < 2) for i in range(3)])
    # Compare against the previous unbounded formula, including its zero guard.
    full = int(spec.EJECTION_INACTIVITY_SCORE) ** 2
    weights = [2048 * (full - min(score**2, full)) for score in scores]
    participating = sum(weights[:2])
    assert (participating > 0 and participating * 3 >= sum(weights) * 2) == expected
    assert spec.has_quorum(state, participation) == expected


@pytest.mark.parametrize(
    ("justified_height", "finalized_height", "justifies"),
    [
        # The previous height is justified and not finalized
        (2, 1, False),
        # The previous height is justified and finalized
        (2, 2, True),
        # The previous height is not justified
        (1, 1, True),
        (1, 0, True),
        # Height 0 does not count as a justified previous height
        (0, 0, True),
    ],
)
def test_target_quorum_waits_for_justified_predecessor(
    spec, justified_height, finalized_height, justifies
):
    state = state_at(spec, 3, justified_height, finalized_height)
    spec.process_height_events(state)
    if justifies:
        assert state.justified_checkpoint == checkpoint(spec, 3, 3)
        assert state.pending_finality.checkpoint == checkpoint(spec, 3, 3)
        assert state.target_checkpoint.height == 4
    else:
        # Before the timeout delay the height does not move
        assert state.justified_checkpoint == checkpoint(spec, 2, 2)
        assert state.target_checkpoint == checkpoint(spec, 3, 3)


@pytest.mark.parametrize("shortfall", [1, 0])
def test_blocked_quorum_falls_through_to_timeout(spec, shortfall):
    target_slot = spec.Slot(2)
    state = state_at(spec, 3, 2, 1, slot_offset=target_slot + spec.TIMEOUT_DELAY_SLOTS - shortfall)
    state.target_slot = target_slot
    # The current dynasty's block was finalized before the timeout opened a height.
    state.dynasty_start_slot = spec.Slot(1)
    state.finalized_slot = spec.Slot(1)
    spec.process_height_events(state)
    assert state.justified_checkpoint == checkpoint(spec, 2, 2)
    assert state.pending_finality.checkpoint == checkpoint(spec, 2, 2)
    if shortfall:
        assert state.target_checkpoint.height == 3
        assert state.dynasty == 0
        assert state.dynasty_start_slot == 1
    else:
        assert state.target_checkpoint.height == 4
        assert state.dynasty == 1
        # The dynasty's committees start after the delay
        assert state.dynasty_start_slot == state.slot + spec.DYNASTY_START_DELAY


@pytest.mark.parametrize("dynasty", [0, 1])
def test_dynasty_advances_after_its_start_and_a_finalized_block_since_its_entry(spec, dynasty):
    start_slot = spec.Slot(2 * spec.DYNASTY_START_DELAY)
    # The first dynasty was entered at the fork, where it also started. A later
    # one is entered ``DYNASTY_START_DELAY`` slots before it starts.
    entry_slot = start_slot if dynasty == 0 else start_slot - spec.DYNASTY_START_DELAY
    state = spec.BeaconState(
        slot=start_slot + 1,
        dynasty=dynasty,
        dynasty_start_slot=start_slot,
        previous_dynasty_start_slot=entry_slot,
    )
    state.finalized_checkpoint.height = spec.Height(1)

    # A block finalized before the entry slot belongs to the dynasty before
    state.finalized_slot = entry_slot - 1
    assert not spec.is_dynasty_ready_to_advance(state)
    state.finalized_slot = entry_slot
    assert spec.is_dynasty_ready_to_advance(state)
    # The next dynasty is not entered in the slot in which this one starts
    state.slot = start_slot
    assert not spec.is_dynasty_ready_to_advance(state)


def test_predecessor_finalized_in_the_same_event_opens_the_gate(spec):
    # Height 2 is justified and not finalized when the event starts; its
    # finality quorum, the target quorum of height 3 and the timeout all hold
    state = state_at(spec, 3, 2, 1, slot_offset=spec.TIMEOUT_DELAY_SLOTS)
    state.pending_finality.participation = spec.HeightParticipation(
        data=[spec.Boolean(value=True)] * len(state.validators)
    )
    spec.process_height_events(state)
    # Finalizing 2 first lets 3 justify; with the finality of the block entry
    # the quorum would be blocked and the height would only time out
    assert state.finalized_checkpoint == checkpoint(spec, 2, 2)
    assert state.justified_checkpoint == checkpoint(spec, 3, 3)
    assert state.pending_finality.checkpoint == checkpoint(spec, 3, 3)
    assert state.target_checkpoint.height == 4


def test_pending_finality_retains_newest_justification(spec):
    state = spec.BeaconState()
    state.validators.append(
        spec.Validator(
            effective_balance=spec.MAX_EFFECTIVE_BALANCE, exit_epoch=spec.FAR_FUTURE_EPOCH
        )
    )
    state.balances.append(spec.MAX_EFFECTIVE_BALANCE)
    state.inactivity_scores.append(0)
    state.previous_dynasty_weights = spec.DynastyWeights(data=[32])
    state.dynasty_weights = spec.DynastyWeights(data=[32])
    state.progress_participation = spec.HeightParticipation(data=[spec.Boolean(value=False)])
    # Each justified height follows a height that timed out, so the gate lets
    # it justify while the older justification is not finalized, and replaces it
    for height in [1, 3, 5]:
        state.target_checkpoint = spec.HeightCheckpoint(
            height=height, root=spec.Root(bytes([height]) * 32)
        )
        state.target_slot = spec.Slot(height)
        state.target_participation = spec.HeightParticipation(data=[spec.Boolean(value=True)])
        spec.process_height_events(state)
        assert state.pending_finality.checkpoint.height == height
        assert state.justified_checkpoint.height == height
        assert state.target_checkpoint.height == height + 1
        assert state.finalized_checkpoint.height == 0

    # Finalizing the pending justification clears it.
    state.pending_finality.participation[0] = spec.Boolean(value=True)
    spec.process_height_events(state)
    assert state.finalized_checkpoint.height == 5
    assert state.finalized_slot == 5
    assert state.dynasty == 0
    assert state.pending_finality == spec.PendingFinality.empty()
    assert not spec.has_pending_finality(state)

    state.target_checkpoint = spec.HeightCheckpoint(height=7, root=spec.Root(b"\x07" * 32))
    state.target_participation[0] = spec.Boolean(value=True)
    spec.process_height_events(state)
    assert state.pending_finality.checkpoint.height == 7
    assert state.finalized_checkpoint.height == 5


def full_attestation(spec, state, data):
    """An aggregate of every attestation committee member for ``data``."""
    epoch = spec.get_attestation_epoch(state, data)
    committee_bits = spec.AttestationCommitteeBits()
    size = 0
    for index in range(spec.ATTESTATION_COMMITTEES_PER_ROUND):
        members = len(spec.get_attestation_committee(state, epoch, spec.CommitteeIndex(index)))
        if members > 0:
            committee_bits[index] = True
            size += members
    return spec.Attestation(
        aggregation_bits=spec.AggregationBits(data=[True] * size),
        data=data,
        committee_bits=committee_bits,
        epoch=epoch,
    )


def test_one_block_finalizes_predecessor_and_justifies_height(spec, monkeypatch):
    monkeypatch.setattr(spec, "config", spec.config._replace(EIP8453_FORK_EPOCH=spec.Epoch(0)))
    monkeypatch.setattr(spec.stark, "VerifyAggregates", lambda statements, proof: True)
    pq = import_module(f"eth_consensus_specs.pq.{context.DEFAULT_TEST_PRESET}")
    pre = create_genesis_state(pq, [pq.MAX_EFFECTIVE_BALANCE] * 64, pq.MAX_EFFECTIVE_BALANCE)
    state = spec.upgrade_to_eip8453(pre)
    record = spec.FinalitySigningRecord(targets={}, timeouts={}, finality_locks={}, rounds=set())

    def apply_block_with_client_votes(slot, entry_state):
        spec.process_slots(state, spec.Slot(slot))
        data = spec.get_finality_attestation_data(record, state.target_checkpoint, entry_state)
        block = build_empty_block(spec, state, spec.Slot(slot))
        block.body.attestations.append(full_attestation(spec, state, data))
        spec.process_block(state, block)
        return data

    # Every committee of round 0, whose leaf these votes use, has reached its
    # slot by the last slot of the round
    first = spec.SLOTS_PER_ROUND - 1

    # Height 1 justifies; its block is the target of height 2
    data = apply_block_with_client_votes(first, state.copy())
    assert data.finality == spec.HeightCheckpoint.empty()
    assert state.justified_checkpoint.height == 1
    assert state.finalized_checkpoint.height == 0
    assert state.dynasty == 0
    entry_state = state.copy()

    # The votes for height 2 carry the justified predecessor as finality pair;
    # the block that includes them finalizes 1 and justifies 2 at once
    data = apply_block_with_client_votes(first + 1, entry_state)
    assert data.finality == entry_state.justified_checkpoint
    assert state.finalized_checkpoint == entry_state.justified_checkpoint
    assert state.justified_checkpoint == data.target
    assert state.target_checkpoint.height == 3
    assert state.dynasty == 1
    start_slot = first + 1 + spec.DYNASTY_START_DELAY
    assert state.dynasty_start_slot == start_slot
    assert state.ac_snapshots[2] == entry_state.ac_snapshots[2]

    # Height 2's target predates dynasty 1, so its finalization does not advance it.
    apply_block_with_client_votes(first + 2, state.copy())
    assert state.finalized_checkpoint.height == 2
    assert state.dynasty == 1

    # A block entered at slot ``first + 1`` or later is finalized, but dynasty 2
    # is entered only after dynasty 1 has started.
    for slot in range(first + 3, start_slot + 1):
        apply_block_with_client_votes(slot, state.copy())
        assert state.finalized_checkpoint.height == int(slot) - int(first)
        assert state.dynasty == 1

    apply_block_with_client_votes(start_slot + 1, state.copy())
    assert state.dynasty == 2
    assert state.previous_dynasty_start_slot == start_slot
    assert state.dynasty_start_slot == start_slot + 1 + spec.DYNASTY_START_DELAY


def run_heights(spec, monkeypatch, withheld, delay, keep_previous):
    """
    Run 68 minimal slots of real blocks in which every validator votes in its
    duty slot with the FG client, the first ``withheld`` validators sign no
    finality pair, and votes reach the pool ``delay`` slots after they are
    cast. Proposers include every pooled vote the state accepts; with
    ``keep_previous`` the pool also keeps votes for the previous target.
    Return the height, justified height and finalized height at the end.
    """
    monkeypatch.setattr(spec, "config", spec.config._replace(EIP8453_FORK_EPOCH=spec.Epoch(0)))
    monkeypatch.setattr(spec.stark, "VerifyAggregates", lambda statements, proof: True)
    pq = import_module(f"eth_consensus_specs.pq.{context.DEFAULT_TEST_PRESET}")
    pre = create_genesis_state(pq, [pq.MAX_EFFECTIVE_BALANCE] * 64, pq.MAX_EFFECTIVE_BALANCE)
    state = spec.upgrade_to_eip8453(pre)
    count = len(state.validators)
    # The post-state of each block, keyed by block root; the upgraded genesis
    # state is the entry state of height 1
    entry_states = {state.target_checkpoint.root: state.copy()}
    records = {
        v: spec.FinalitySigningRecord(targets={}, timeouts={}, finality_locks={}, rounds=set())
        for v in range(count)
    }
    pool = []
    in_flight = []
    for slot in range(1, 69):
        # Include the pooled votes that the block's state accepts
        pre_state = state.copy()
        spec.process_slots(pre_state, spec.Slot(slot))
        block = build_empty_block(spec, state, spec.Slot(slot))
        groups = {}
        for attestation in pool:
            if spec.is_valid_attestation_data(pre_state, attestation.data):
                groups.setdefault(
                    (spec.hash_tree_root(attestation.data), attestation.round), []
                ).append(attestation)
        for group in groups.values():
            block.body.attestations.append(spec.get_aggregate_attestation(pre_state, group))
        signed = state_transition_and_sign_block(spec, state, block)
        root = signed.message.hash_tree_root()
        entry_states[root] = state.copy()

        # Validators with a duty in this slot vote from the new block
        target = state.target_checkpoint.copy()
        if target.root == spec.Root():
            target.root = root
        entry = entry_states[target.root]
        current_round = spec.compute_round_at_slot(spec.Slot(slot))
        new = []
        for v in range(count):
            index = spec.CommitteeIndex(v % spec.ATTESTATION_COMMITTEES_PER_ROUND)
            if spec.compute_attestation_committee_slot(current_round, index) != slot:
                continue
            data = spec.get_finality_attestation_data(records[v], target, entry)
            if data is None:
                continue
            if v < withheld:
                data.finality = spec.HeightCheckpoint.empty()
            spec.record_finality_attestation(records[v], data, current_round)
            new.append(
                spec.SingleAttestation(
                    committee_index=index, attester_index=v, data=data, round=current_round
                )
            )
        in_flight.append((slot + delay, new))
        arrived = [a for due, batch in in_flight if due <= slot for a in batch]
        in_flight = [(due, batch) for due, batch in in_flight if due > slot]
        lowest = state.target_checkpoint.height - (1 if keep_previous else 0)
        pool = [a for a in pool + arrived if a.data.target.height >= lowest]

    return (
        state.target_checkpoint.height,
        state.justified_checkpoint.height,
        state.finalized_checkpoint.height,
    )


@pytest.mark.parametrize(
    ("withheld", "delay", "keep_previous", "expected"),
    [
        # height, justified height, finalized height after 68 slots
        (0, 0, False, (23, 22, 21)),
        # A quarter of the validators sign no finality pair: the target quorum
        # waits for the finality quorum of its predecessor at each height
        (16, 0, False, (18, 17, 16)),
        # Votes arrive one slot late: the last finality votes of a height
        # land after it is justified, and count only as votes for the
        # previous target
        (16, 1, False, (17, 15, 0)),
        (16, 1, True, (17, 15, 15)),
    ],
)
def test_gate_and_client_finalize_over_many_heights(
    spec, monkeypatch, withheld, delay, keep_previous, expected
):
    if spec.config.PRESET_BASE != "minimal":
        pytest.skip("the expected heights are for the minimal schedule")
    assert run_heights(spec, monkeypatch, withheld, delay, keep_previous) == expected
