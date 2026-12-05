"""XMSS leaves of FG attestations in aggregates, blocks and slashing evidence."""

from importlib import import_module

import pytest

from eth_consensus_specs.test import context
from eth_consensus_specs.test.helpers.genesis import create_genesis_state
from eth_consensus_specs.test.helpers.keys import privkeys

pytestmark = pytest.mark.usefixtures("fake_xmss")


@pytest.fixture
def spec(preset, monkeypatch):
    spec = import_module(f"eth_consensus_specs.eip8453.{context.DEFAULT_TEST_PRESET}")
    monkeypatch.setattr(spec, "config", spec.config._replace(EIP8453_FORK_EPOCH=spec.Epoch(0)))
    return spec


def checkpoint(spec, height, root_byte):
    return spec.HeightCheckpoint(height=height, root=spec.Root(bytes([root_byte]) * 32))


@pytest.fixture
def state(spec):
    """
    A state at height 3, in the epoch after its target, with height 1
    justified and pending.
    """
    pq = import_module(f"eth_consensus_specs.pq.{context.DEFAULT_TEST_PRESET}")
    pre = create_genesis_state(pq, [pq.MAX_EFFECTIVE_BALANCE] * 64, pq.MAX_EFFECTIVE_BALANCE)
    state = spec.upgrade_to_eip8453(pre)
    spec.process_slots(state, spec.Slot(spec.SLOTS_PER_EPOCH + 1))
    count = len(state.validators)
    state.target_checkpoint = checkpoint(spec, 3, 3)
    state.target_slot = spec.Slot(spec.SLOTS_PER_EPOCH)
    state.justified_checkpoint = checkpoint(spec, 1, 1)
    state.pending_finality = spec.PendingFinality(
        checkpoint=checkpoint(spec, 1, 1),
        participation=spec.HeightParticipation(data=[spec.Boolean(value=False)] * count),
    )
    return state


def target_vote(spec, state):
    return spec.AttestationData(
        target=state.target_checkpoint, timeout=False, finality=checkpoint(spec, 1, 1)
    )


def timeout(spec, state):
    return spec.AttestationData(
        target=state.target_checkpoint, timeout=True, finality=spec.HeightCheckpoint.empty()
    )


def sign(spec, state, data, attester, round, overflow=False):
    epoch = spec.get_attestation_epoch(state, data)
    return spec.SingleAttestation(
        committee_index=attester % spec.ATTESTATION_COMMITTEES_PER_ROUND,
        attester_index=attester,
        data=data,
        signature=spec.get_attestation_signature(
            state, data, epoch, spec.Round(round), overflow, privkeys[attester]
        ),
        round=round,
        overflow=overflow,
    )


def aggregate_with_proof(spec, state, attestations):
    """Aggregate ``attestations`` and prove their signatures."""
    aggregate = spec.get_aggregate_attestation(state, attestations)
    signatures = {a.attester_index: a.signature for a in attestations}
    by_committee = []
    for committee_index in spec.get_committee_indices(aggregate.committee_bits):
        committee = spec.get_attestation_committee(state, aggregate.epoch, committee_index)
        by_committee.append([signatures[v] for v in committee if v in signatures])
    return aggregate, spec.get_aggregate_stark(state, aggregate, by_committee)


def test_votes_from_different_rounds_share_one_leaf(spec, state):
    # Both rounds have ended, so every committee has reached its slot in them
    round = spec.get_current_round(state) - 1
    data = target_vote(spec, state)
    attestations = [
        sign(spec, state, data, attester=0, round=round - 1),
        sign(spec, state, data, attester=1, round=round),
    ]
    aggregate, proof = aggregate_with_proof(spec, state, attestations)
    assert aggregate.round == round
    assert not aggregate.overflow

    spec.process_attestation(state, aggregate)
    assert state.target_participation[0]
    assert state.target_participation[1]
    spec.process_stark(state, spec.BeaconBlockBody(attestations=[aggregate], proof=proof))


def test_aggregate_naming_another_leaf_fails_the_proof(spec, state):
    round = spec.get_current_round(state) - 1
    data = timeout(spec, state)
    attestations = [sign(spec, state, data, attester=v, round=round) for v in (0, 1)]
    aggregate, proof = aggregate_with_proof(spec, state, attestations)
    spec.process_stark(state, spec.BeaconBlockBody(attestations=[aggregate], proof=proof))

    # The same signatures, carried as signed at the overflow leaf
    aggregate.overflow = True
    spec.process_attestation(state.copy(), aggregate)
    with pytest.raises(AssertionError):
        spec.process_stark(state, spec.BeaconBlockBody(attestations=[aggregate], proof=proof))


def test_target_vote_at_overflow_leaf_is_not_included(spec, state):
    round = spec.get_current_round(state) - 1
    data = target_vote(spec, state)
    attestations = [sign(spec, state, data, attester=0, round=round, overflow=True)]
    with pytest.raises(AssertionError):
        spec.get_aggregate_attestation(state, attestations)
    aggregate = spec.get_aggregate_attestation(
        state, [sign(spec, state, data, attester=0, round=round)]
    )
    aggregate.overflow = True
    with pytest.raises(AssertionError):
        spec.process_attestation(state, aggregate)


def test_overflow_leaves_aggregate_per_round(spec, state):
    round = spec.get_current_round(state) - 1
    data = timeout(spec, state)
    same_round = [sign(spec, state, data, attester=v, round=round, overflow=True) for v in (0, 1)]
    aggregate, proof = aggregate_with_proof(spec, state, same_round)
    assert aggregate.overflow
    assert aggregate.round == round
    spec.process_attestation(state, aggregate)
    spec.process_stark(state, spec.BeaconBlockBody(attestations=[aggregate], proof=proof))

    other_rounds = [
        sign(spec, state, data, attester=0, round=round - 1, overflow=True),
        sign(spec, state, data, attester=1, round=round, overflow=True),
    ]
    with pytest.raises(AssertionError):
        spec.get_aggregate_attestation(state, other_rounds)
    # Nor do they aggregate with the same timeout at a height leaf
    mixed = [same_round[0], sign(spec, state, data, attester=1, round=round)]
    with pytest.raises(AssertionError):
        spec.get_aggregate_attestation(state, mixed)


def indexed(spec, state, data, attester, round, overflow):
    """Slashing evidence for ``data`` signed by ``attester`` at the given leaf."""
    epoch = spec.get_attestation_epoch(state, data)
    attestation = sign(spec, state, data, attester, round, overflow)
    leaf_index = spec.compute_xmss_attestation_leaf_index(data, spec.Round(round), overflow)
    domain = spec.get_domain(state, spec.DOMAIN_FINALITY_ATTESTER, epoch)
    statement = spec.XMSSAggregateStatement(
        pubkeys=[state.validators[attester].pubkey],
        leaf_index=leaf_index,
        message=spec.compute_signing_root(data, domain),
    )
    return spec.IndexedAttestation(
        attesting_indices=spec.AttestingIndices(data=[attester]),
        data=data,
        proof=spec.stark_prove_aggregates([statement], [[attestation.signature]]),
        epoch=epoch,
        round=round,
        overflow=overflow,
    )


def test_slashing_evidence_is_verified_at_each_carried_leaf(spec, state):
    attester = 2
    round = spec.get_current_round(state) - 1
    # A target vote whose finality pair is (1, root 1), and a timeout at
    # height 1 for root 9 signed at an overflow leaf
    target = indexed(spec, state, target_vote(spec, state), attester, round, overflow=False)
    conflicting = spec.AttestationData(
        target=checkpoint(spec, 1, 9), timeout=True, finality=spec.HeightCheckpoint.empty()
    )
    overflow = indexed(spec, state, conflicting, attester, round + 1, overflow=True)
    assert spec.is_valid_indexed_attestation(state, target)
    assert spec.is_valid_indexed_attestation(state, overflow)

    # The evidence carries its leaf, and naming another leaf invalidates it
    for evidence in (target, overflow):
        wrong = evidence.copy()
        wrong.overflow = not evidence.overflow
        assert not spec.is_valid_indexed_attestation(state, wrong)
    wrong_round = overflow.copy()
    wrong_round.round += 1
    assert not spec.is_valid_indexed_attestation(state, wrong_round)

    spec.process_attester_slashing(
        state, spec.AttesterSlashing(attestation_1=target, attestation_2=overflow)
    )
    assert state.validators[attester].slashed
