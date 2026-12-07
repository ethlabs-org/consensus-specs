from eth_consensus_specs.test.context import spec_state_test, with_phases, with_presets
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.pq.voting import set_participation
from eth_consensus_specs.test.helpers.rewards import leaking
from eth_consensus_specs.test.helpers.state import next_epoch

SCORE = 1000


def prepare_votes(spec, state):
    """
    Give every validator the score ``SCORE``, make the first half of the
    previous epoch's voters hit their target and the rest miss it, slash one
    validator that did not vote, and return the hitters, the missers, the
    slashed validator and the other validators that did not vote.
    """
    previous_epoch = spec.get_previous_epoch(state)
    voters = sorted(spec.get_voting_validator_indices(state, previous_epoch))
    active = spec.get_active_validator_indices(state, previous_epoch)
    others = [index for index in active if index not in voters]
    hitters, missers = voters[: len(voters) // 2], voters[len(voters) // 2 :]
    slashed, others = others[0], others[1:]
    state.validators[slashed].slashed = True
    set_participation(
        spec,
        state,
        previous_epoch,
        {index: [spec.TIMELY_TARGET_FLAG_INDEX] for index in hitters + others + [slashed]},
    )
    for index in range(len(state.validators)):
        state.inactivity_scores[index] = SCORE
    return hitters, missers, slashed, others


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
@leaking()
def test_votes_weighed_by_committee_count_in_leak(spec, state):
    """
    In a leak, a voter's hit lowers its score by the number of committees per
    slot and a miss raises it by that many times ``INACTIVITY_SCORE_BIAS``, the
    score of a validator that did not vote is kept, and a slashed validator's
    score rises by ``INACTIVITY_SCORE_BIAS``.
    """
    assert spec.is_in_inactivity_leak(state)
    weight = int(spec.get_committee_count_per_slot(state, spec.get_previous_epoch(state)))
    assert weight > 1
    hitters, missers, slashed, others = prepare_votes(spec, state)
    bias = int(spec.config.INACTIVITY_SCORE_BIAS)

    yield from run_epoch_processing_with(spec, state, "process_inactivity_updates")

    for index in hitters:
        assert state.inactivity_scores[index] == SCORE - weight
    for index in missers:
        assert state.inactivity_scores[index] == SCORE + bias * weight
    for index in others:
        assert state.inactivity_scores[index] == SCORE
    assert state.inactivity_scores[slashed] == SCORE + bias


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
def test_recovery_applies_to_every_validator(spec, state):
    """
    Outside a leak, every score also falls by ``INACTIVITY_SCORE_RECOVERY_RATE``,
    that of a validator that did not vote included.
    """
    for _ in range(3):
        next_epoch(spec, state)
    assert not spec.is_in_inactivity_leak(state)
    weight = int(spec.get_committee_count_per_slot(state, spec.get_previous_epoch(state)))
    hitters, missers, slashed, others = prepare_votes(spec, state)
    bias = int(spec.config.INACTIVITY_SCORE_BIAS)
    recovery = int(spec.config.INACTIVITY_SCORE_RECOVERY_RATE)

    yield from run_epoch_processing_with(spec, state, "process_inactivity_updates")

    for index in hitters:
        assert state.inactivity_scores[index] == SCORE - weight - recovery
    for index in missers:
        assert state.inactivity_scores[index] == SCORE + bias * weight - recovery
    for index in others:
        assert state.inactivity_scores[index] == SCORE - recovery
    assert state.inactivity_scores[slashed] == SCORE + bias - recovery


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
@leaking()
def test_inactivity_penalty_exempts_only_voters_that_hit(spec, state):
    """
    Every eligible validator pays the inactivity penalty of its score except
    the voters that hit their target: a validator that did not vote pays it
    although it counts as having every flag.
    """
    hitters, missers, slashed, others = prepare_votes(spec, state)

    _, penalties = spec.get_inactivity_penalty_deltas(state)

    def expected(index):
        return (
            int(state.validators[index].effective_balance)
            * SCORE
            // (
                int(spec.config.INACTIVITY_SCORE_BIAS)
                * int(spec.INACTIVITY_PENALTY_QUOTIENT_BELLATRIX)
            )
        )

    for index in hitters:
        assert penalties[index] == 0
    for index in missers + others + [slashed]:
        assert penalties[index] == expected(index) > 0
