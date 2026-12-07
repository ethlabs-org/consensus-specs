from eth_consensus_specs.test.context import spec_state_test, with_phases, with_presets
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.pq.voting import set_participation
from eth_consensus_specs.test.helpers.state import next_epoch


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
def test_non_voter_score_falls_as_for_an_attester(spec, state):
    """
    No voter attested in the previous epoch. Outside a leak, the score of a
    validator that did not vote falls as for one that attested, and the score
    of a voter rises as for one that missed its target.
    """
    for _ in range(3):
        next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    voters = spec.get_voting_validator_indices(state, previous_epoch)
    active = spec.get_active_validator_indices(state, previous_epoch)
    set_participation(spec, state, previous_epoch, {})
    score = 20
    for index in range(len(state.validators)):
        state.inactivity_scores[index] = score
    assert not spec.is_in_inactivity_leak(state)
    recovery = spec.config.INACTIVITY_SCORE_RECOVERY_RATE

    yield from run_epoch_processing_with(spec, state, "process_inactivity_updates")

    for index in active:
        if index in voters:
            expected = score + spec.config.INACTIVITY_SCORE_BIAS - recovery
        else:
            expected = score - 1 - recovery
        assert state.inactivity_scores[index] == expected
