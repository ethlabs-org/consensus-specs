"""Gossip validation of FG attestations on ``attestation_{subnet_id}``."""

import copy
from dataclasses import fields
from importlib import import_module
from typing import get_origin

import pytest

from eth_consensus_specs.test import context
from eth_consensus_specs.test.helpers.genesis import create_genesis_state
from eth_consensus_specs.test.helpers.keys import privkeys

ATTESTER = 1

pytestmark = pytest.mark.usefixtures("fake_xmss")


@pytest.fixture
def spec(preset):
    return import_module(f"eth_consensus_specs.eip8453.{context.DEFAULT_TEST_PRESET}")


def set_fork_epoch(spec, monkeypatch, epoch):
    monkeypatch.setattr(spec, "config", spec.config._replace(EIP8453_FORK_EPOCH=spec.Epoch(epoch)))


@pytest.fixture(autouse=True)
def fork_at_genesis(spec, monkeypatch):
    set_fork_epoch(spec, monkeypatch, 0)


@pytest.fixture
def state(spec):
    pq = import_module(f"eth_consensus_specs.pq.{context.DEFAULT_TEST_PRESET}")
    balances = [pq.MAX_EFFECTIVE_BALANCE] * 64
    pre = create_genesis_state(pq, balances, pq.MAX_EFFECTIVE_BALANCE)
    state = spec.upgrade_to_eip8453(pre)
    spec.process_slots(state, state.slot + 1)
    return state


def make_store(spec, head_root, head_state):
    block = spec.BeaconBlock(slot=head_state.slot)
    return spec.Store(
        time_ms=spec.Uint64(0),
        genesis_time_ms=spec.Uint64(0),
        justified_checkpoint=spec.HeightCheckpoint(),
        finalized_checkpoint=spec.HeightCheckpoint(),
        blocks={head_root: block},
        block_states={head_root: head_state},
        payloads={},
        max_height=spec.Height(0),
        deep_since_ms=spec.Uint64(0),
        block_receipt_times={},
        payload_receipt_times={},
        latest_confirmed=spec.ForkChoiceNode(
            root=head_root, payload_status=spec.PAYLOAD_STATUS_PENDING
        ),
        saved_confirmations={},
        locks=set(),
        head_votes={},
        head_vote_receipt_times={},
    )


def make_seen(spec):
    return spec.Seen(
        **{field.name: (get_origin(field.type) or field.type)() for field in fields(spec.Seen)}
    )


def current_target_keys(seen):
    """The number of seen keys taken by attestations for the current target."""
    return len(seen.attestation_validator_rounds) + len(seen.attestation_validator_height_leaves)


def committee_round(spec, committee_index, slot):
    # The round of the latest slot of the committee at or before ``slot``
    round = spec.compute_round_at_slot(slot)
    while round > 0 and spec.compute_attestation_committee_slot(round, committee_index) > slot:
        round -= 1
    return spec.Round(round)


def sign(
    spec,
    state,
    data,
    attester=ATTESTER,
    committee_index=None,
    round=None,
    slot=None,
    overflow=False,
):
    if committee_index is None:
        committee_index = attester % spec.ATTESTATION_COMMITTEES_PER_ROUND
    if slot is None:
        slot = 2 * spec.SLOTS_PER_ROUND
    if round is None:
        round = committee_round(spec, committee_index, spec.Slot(slot))
    epoch = spec.get_attestation_epoch(state, data)
    return spec.SingleAttestation(
        committee_index=committee_index,
        attester_index=attester,
        data=data,
        signature=spec.get_attestation_signature(
            state, data, epoch, round, overflow, privkeys[attester]
        ),
        round=round,
        overflow=overflow,
    )


def validate(spec, monkeypatch, store, attestation, head_root, seen=None, slot=None):
    head = spec.ForkChoiceNode(root=head_root, payload_status=spec.PAYLOAD_STATUS_EMPTY)
    monkeypatch.setattr(spec, "get_head", lambda _store: head)
    if seen is None:
        seen = make_seen(spec)
    if slot is None:
        # A slot after the first round, so every committee has a started slot
        slot = 2 * spec.SLOTS_PER_ROUND
    time_ms = spec.compute_time_at_slot_ms(spec.Uint64(0), spec.Slot(slot))
    subnet = spec.compute_subnet_for_attestation(attestation.committee_index)
    spec.validate_attestation_gossip(seen, store, attestation, time_ms, subnet)
    return seen


def add_target_state(spec, store, state, height):
    # The post-state of a block that opened ``height``
    target_state = state.copy()
    target_state.target_checkpoint = spec.HeightCheckpoint(height=height, root=spec.Root())
    store.block_states[state.target_checkpoint.root] = target_state


def current_data(spec, state):
    return spec.AttestationData(
        target=state.target_checkpoint.copy(), timeout=False, finality=spec.HeightCheckpoint()
    )


def test_current_target_is_accepted(spec, state, monkeypatch):
    head = spec.Root(b"\x01" * 32)
    store = make_store(spec, head, state)
    seen = validate(spec, monkeypatch, store, sign(spec, state, current_data(spec, state)), head)
    assert current_target_keys(seen) == 1


def test_non_current_target_is_ignored(spec, state, monkeypatch):
    head = spec.Root(b"\x01" * 32)
    store = make_store(spec, head, state)
    data = current_data(spec, state)
    data.target.height += 1
    with pytest.raises(spec.GossipIgnore, match="not for the current or previous target"):
        validate(spec, monkeypatch, store, sign(spec, state, data), head)


def with_previous_target(spec, state):
    """
    Make the head state's height 3, with previous target height 2 and height 1
    justified and pending. Return the previous target and the pending pair.
    """
    previous = spec.HeightCheckpoint(height=2, root=spec.Root(b"\x05" * 32))
    pending = spec.HeightCheckpoint(height=1, root=spec.Root(b"\x07" * 32))
    state.previous_target_checkpoint = previous
    state.target_checkpoint.height = spec.Height(3)
    state.pending_finality = spec.PendingFinality(
        checkpoint=pending,
        participation=spec.HeightParticipation(
            data=[spec.Boolean(value=False)] * len(state.validators)
        ),
    )
    return previous, pending


def test_previous_target_with_pending_pair_is_accepted(spec, state, monkeypatch):
    previous, pending = with_previous_target(spec, state)
    head = spec.Root(b"\x01" * 32)
    store = make_store(spec, head, state)
    data = spec.AttestationData(target=previous, timeout=False, finality=pending)
    seen = validate(spec, monkeypatch, store, sign(spec, state, data), head)
    assert len(seen.attestation_validator_previous_targets) == 1
    assert current_target_keys(seen) == 0
    # A second row for the same previous target is ignored
    with pytest.raises(spec.GossipIgnore, match="already seen previous-target"):
        validate(spec, monkeypatch, store, sign(spec, state, data), head, seen=seen)


@pytest.mark.parametrize("finality_root", [None, b"\x08"])
def test_previous_target_without_pending_pair_is_ignored(spec, state, monkeypatch, finality_root):
    previous, pending = with_previous_target(spec, state)
    head = spec.Root(b"\x01" * 32)
    store = make_store(spec, head, state)
    finality = (
        spec.HeightCheckpoint.empty()
        if finality_root is None
        else spec.HeightCheckpoint(height=pending.height, root=spec.Root(finality_root * 32))
    )
    data = spec.AttestationData(target=previous, timeout=False, finality=finality)
    seen = make_seen(spec)
    with pytest.raises(spec.GossipIgnore, match="no pending finality pair"):
        validate(spec, monkeypatch, store, sign(spec, state, data), head, seen=seen)
    assert len(seen.attestation_validator_previous_targets) == 0


def test_empty_finality_pair_without_pending_justification_is_ignored(spec, state, monkeypatch):
    previous, _ = with_previous_target(spec, state)
    state.pending_finality = spec.PendingFinality.empty()
    head = spec.Root(b"\x01" * 32)
    store = make_store(spec, head, state)
    data = spec.AttestationData(
        target=previous, timeout=False, finality=spec.HeightCheckpoint.empty()
    )
    with pytest.raises(spec.GossipIgnore, match="no pending finality pair"):
        validate(spec, monkeypatch, store, sign(spec, state, data), head)


@pytest.mark.parametrize("previous_first", [True, False])
def test_previous_and_current_target_rows_keep_separate_keys(
    spec, state, monkeypatch, previous_first
):
    # A replayed previous-target row, cast or rebroadcast in the same round as
    # the validator's vote for the current target, never takes its round
    previous, pending = with_previous_target(spec, state)
    head = spec.Root(b"\x01" * 32)
    store = make_store(spec, head, state)
    previous_row = sign(
        spec, state, spec.AttestationData(target=previous, timeout=False, finality=pending)
    )
    current_row = sign(spec, state, current_data(spec, state))
    rows = [previous_row, current_row] if previous_first else [current_row, previous_row]
    seen = make_seen(spec)
    for row in rows:
        validate(spec, monkeypatch, store, row, head, seen=seen)
    assert current_target_keys(seen) == 1
    assert len(seen.attestation_validator_previous_targets) == 1


def test_two_heights_back_is_ignored(spec, state, monkeypatch):
    with_previous_target(spec, state)
    head = spec.Root(b"\x01" * 32)
    store = make_store(spec, head, state)
    older = spec.HeightCheckpoint(height=1, root=spec.Root(b"\x06" * 32))
    data = spec.AttestationData(target=older, timeout=False, finality=spec.HeightCheckpoint())
    with pytest.raises(spec.GossipIgnore, match="not for the current or previous target"):
        validate(spec, monkeypatch, store, sign(spec, state, data), head)


def test_head_on_branch_split_before_target_is_ignored(spec, state, monkeypatch):
    # The head's branch has another target, and on it the attester has exited,
    # so checking its committee there would wrongly reject the attestation.
    data = current_data(spec, state)
    attestation = sign(spec, state, data)
    branch = state.copy()
    branch.target_checkpoint.root = spec.Root(b"\x02" * 32)
    branch.validators[ATTESTER].exit_epoch = spec.Epoch(0)
    head = spec.Root(b"\x03" * 32)
    store = make_store(spec, head, branch)
    with pytest.raises(spec.GossipIgnore, match="not for the current or previous target"):
        validate(spec, monkeypatch, store, attestation, head)


def test_wrong_committee_is_rejected(spec, state, monkeypatch):
    head = spec.Root(b"\x01" * 32)
    store = make_store(spec, head, state)
    wrong = (ATTESTER + 1) % spec.ATTESTATION_COMMITTEES_PER_ROUND
    attestation = sign(spec, state, current_data(spec, state), committee_index=wrong)
    with pytest.raises(spec.GossipReject, match="not a member of the committee"):
        validate(spec, monkeypatch, store, attestation, head)


def test_target_height_must_match_target_block(spec, state, monkeypatch):
    head = spec.Root(b"\x01" * 32)
    store = make_store(spec, head, state)
    add_target_state(spec, store, state, state.target_checkpoint.height)
    validate(spec, monkeypatch, store, sign(spec, state, current_data(spec, state)), head)
    data = current_data(spec, state)
    data.target.height += 1
    with pytest.raises(spec.GossipReject, match="did not open the target height"):
        validate(spec, monkeypatch, store, sign(spec, state, data), head)


def test_target_block_that_opened_no_height_is_rejected(spec, state, monkeypatch):
    state.target_checkpoint.height = spec.Height(2)
    head = spec.Root(b"\x01" * 32)
    store = make_store(spec, head, state)
    # The target block's own state has a filled-in target, so it opened no height
    store.block_states[state.target_checkpoint.root] = state.copy()
    with pytest.raises(spec.GossipReject, match="did not open the target height"):
        validate(spec, monkeypatch, store, sign(spec, state, current_data(spec, state)), head)


def test_first_round_before_committee_slot_is_ignored(spec, state, monkeypatch):
    head = spec.Root(b"\x01" * 32)
    store = make_store(spec, head, state)
    committee_index = next(
        index
        for index in range(spec.ATTESTATION_COMMITTEES_PER_ROUND)
        if spec.compute_attestation_committee_slot(spec.GENESIS_ROUND, index) > spec.GENESIS_SLOT
    )
    # Timing is checked before signer membership, independently of registry size.
    attestation = sign(spec, state, current_data(spec, state), committee_index=committee_index)
    with pytest.raises(spec.GossipIgnore, match="no slot of the attestation committee"):
        validate(spec, monkeypatch, store, attestation, head, slot=spec.GENESIS_SLOT)


def test_stale_row_does_not_take_the_round(spec, state, monkeypatch):
    state.target_checkpoint.height = spec.Height(5)
    head = spec.Root(b"\x01" * 32)
    store = make_store(spec, head, state)
    stale = current_data(spec, state)
    stale.target.height -= 1
    stale.target.root = spec.Root(b"\x04" * 32)
    seen = make_seen(spec)
    with pytest.raises(spec.GossipIgnore, match="not for the current or previous target"):
        validate(spec, monkeypatch, store, sign(spec, state, stale), head, seen=seen)
    assert current_target_keys(seen) == 0
    validate(
        spec, monkeypatch, store, sign(spec, state, current_data(spec, state)), head, seen=seen
    )
    assert current_target_keys(seen) == 1


def test_other_round_is_ignored(spec, state, monkeypatch):
    head = spec.Root(b"\x01" * 32)
    store = make_store(spec, head, state)
    committee_index = ATTESTER % spec.ATTESTATION_COMMITTEES_PER_ROUND
    round = committee_round(spec, committee_index, spec.Slot(2 * spec.SLOTS_PER_ROUND))
    attestation = sign(spec, state, current_data(spec, state), round=round - 1)
    with pytest.raises(spec.GossipIgnore, match="round is not the round"):
        validate(spec, monkeypatch, store, attestation, head)


def timeout_data(spec, state):
    data = current_data(spec, state)
    data.timeout = True
    return data


def test_target_vote_is_signed_at_its_height_leaf_in_any_round(spec, state):
    # The signature of a target vote does not depend on the round it names
    attestation = sign(spec, state, current_data(spec, state))
    other = sign(spec, state, current_data(spec, state), round=attestation.round + 1)
    assert attestation.signature == other.signature
    leaf_index = spec.compute_xmss_attestation_leaf_index(
        attestation.data, attestation.round, attestation.overflow
    )
    assert leaf_index == spec.XMSS_RESERVED_LEAVES + state.target_checkpoint.height


@pytest.mark.parametrize("overflow", [False, True])
def test_timeout_is_accepted_at_either_leaf(spec, state, monkeypatch, overflow):
    head = spec.Root(b"\x01" * 32)
    store = make_store(spec, head, state)
    attestation = sign(spec, state, timeout_data(spec, state), overflow=overflow)
    seen = validate(spec, monkeypatch, store, attestation, head)
    assert current_target_keys(seen) == 1


def test_target_vote_at_overflow_leaf_is_rejected(spec, state, monkeypatch):
    head = spec.Root(b"\x01" * 32)
    store = make_store(spec, head, state)
    attestation = sign(spec, state, current_data(spec, state), overflow=True)
    with pytest.raises(spec.GossipReject, match="leaf is not permitted"):
        validate(spec, monkeypatch, store, attestation, head)


@pytest.mark.parametrize("timeout", [False, True])
def test_height_past_its_leaf_range_is_rejected(spec, state, monkeypatch, timeout):
    # The leaf of this height would be the first leaf of the next range
    state.target_checkpoint.height = spec.Height(spec.XMSS_TARGET_LEAVES)
    head = spec.Root(b"\x01" * 32)
    store = make_store(spec, head, state)
    data = current_data(spec, state)
    data.timeout = timeout
    with pytest.raises(spec.GossipReject, match="leaf is not permitted"):
        validate(spec, monkeypatch, store, sign(spec, state, data), head)
    # A timeout at that height can still use the overflow leaf
    if timeout:
        validate(spec, monkeypatch, store, sign(spec, state, data, overflow=True), head)


@pytest.mark.parametrize("overflow", [False, True])
def test_signature_at_another_leaf_is_rejected(spec, state, monkeypatch, overflow):
    head = spec.Root(b"\x01" * 32)
    store = make_store(spec, head, state)
    attestation = sign(spec, state, timeout_data(spec, state), overflow=overflow)
    other = sign(spec, state, timeout_data(spec, state), overflow=not overflow)
    attestation.signature = other.signature
    with pytest.raises(spec.GossipReject, match="invalid attestation signature"):
        validate(spec, monkeypatch, store, attestation, head)


@pytest.fixture
def fork_transition(spec, monkeypatch):
    # The fork activates at epoch 1; the genesis block is the last PQ block
    set_fork_epoch(spec, monkeypatch, 1)
    pq = import_module(f"eth_consensus_specs.pq.{context.DEFAULT_TEST_PRESET}")
    balances = [pq.MAX_EFFECTIVE_BALANCE] * 64
    pq_state = create_genesis_state(pq, balances, pq.MAX_EFFECTIVE_BALANCE)
    fork_slot = spec.compute_start_slot_at_epoch(spec.Epoch(1))
    pre = pq_state.copy()
    pq.process_slots(pre, fork_slot)
    pq_root = pre.latest_block_header.hash_tree_root()
    upgraded = spec.upgrade_to_eip8453(pre)
    assert upgraded.target_checkpoint == spec.HeightCheckpoint(height=1, root=pq_root)
    return pq_state, pq_root, upgraded, fork_slot


def test_height_one_with_post_fork_head(spec, monkeypatch, fork_transition):
    _, pq_root, upgraded, fork_slot = fork_transition
    head_state = upgraded.copy()
    spec.process_slots(head_state, fork_slot + 1)
    head = spec.Root(b"\x05" * 32)
    # The target of height 1 is the last PQ block, which the store does not hold
    store = make_store(spec, head, head_state)
    assert head_state.target_checkpoint == spec.HeightCheckpoint(height=1, root=pq_root)
    slot = fork_slot + 2 * spec.SLOTS_PER_ROUND
    data = current_data(spec, head_state)
    attestation = sign(spec, head_state, data, slot=slot)
    seen = validate(spec, monkeypatch, store, attestation, head, slot=slot)
    assert current_target_keys(seen) == 1
    # A stored block that did not open height 2 is not its target
    data.target = spec.HeightCheckpoint(height=2, root=head)
    with pytest.raises(spec.GossipReject, match="did not open the target height"):
        validate(spec, monkeypatch, store, sign(spec, head_state, data, slot=slot), head, slot=slot)


def test_pre_fork_duty_is_ignored(spec, monkeypatch, fork_transition):
    _, _, upgraded, fork_slot = fork_transition
    head_state = upgraded.copy()
    spec.process_slots(head_state, fork_slot + 1)
    head = spec.Root(b"\x05" * 32)
    store = make_store(spec, head, head_state)
    round = spec.compute_round_at_slot(fork_slot)
    committee_index = next(
        index
        for index in range(spec.ATTESTATION_COMMITTEES_PER_ROUND)
        if spec.compute_attestation_committee_slot(round, index) > fork_slot
    )
    attestation = sign(
        spec, head_state, current_data(spec, head_state), committee_index=committee_index
    )
    with pytest.raises(spec.GossipIgnore, match="no slot of the attestation committee"):
        validate(spec, monkeypatch, store, attestation, head, slot=fork_slot)


@pytest.mark.parametrize(("round_offset", "accepted"), [(-1, True), (1, False)])
def test_previous_target_row_round_is_not_later(spec, state, monkeypatch, round_offset, accepted):
    # A previous-target row may be relayed after the round it was signed in,
    # but it never names a later round
    previous, pending = with_previous_target(spec, state)
    head = spec.Root(b"\x01" * 32)
    store = make_store(spec, head, state)
    data = spec.AttestationData(target=previous, timeout=False, finality=pending)
    committee_index = ATTESTER % spec.ATTESTATION_COMMITTEES_PER_ROUND
    round = committee_round(spec, committee_index, spec.Slot(2 * spec.SLOTS_PER_ROUND))
    attestation = sign(spec, state, data, round=round + round_offset)
    if accepted:
        seen = validate(spec, monkeypatch, store, attestation, head)
        assert len(seen.attestation_validator_previous_targets) == 1
    else:
        with pytest.raises(spec.GossipIgnore, match="round is after the round"):
            validate(spec, monkeypatch, store, attestation, head)


def test_replayed_vote_with_a_later_round_does_not_block_a_new_attestation(
    spec, state, monkeypatch
):
    # The round of a target vote is not signed, so anyone can replay it in the
    # next round. It must not take the key of the validator's next attestation.
    head = spec.Root(b"\x01" * 32)
    store = make_store(spec, head, state)
    slot = spec.Slot(2 * spec.SLOTS_PER_ROUND)
    vote = sign(spec, state, current_data(spec, state), slot=slot)
    seen = validate(spec, monkeypatch, store, vote, head, slot=slot)

    next_slot = slot + spec.SLOTS_PER_ROUND
    replayed = vote.copy()
    replayed.round = committee_round(spec, vote.committee_index, next_slot)
    with pytest.raises(spec.GossipIgnore, match="already seen attestation at this leaf"):
        validate(spec, monkeypatch, store, replayed, head, seen=seen, slot=next_slot)

    for overflow in (False, True):
        timeout = sign(spec, state, timeout_data(spec, state), slot=next_slot, overflow=overflow)
        validate(spec, monkeypatch, store, timeout, head, seen=copy.deepcopy(seen), slot=next_slot)
