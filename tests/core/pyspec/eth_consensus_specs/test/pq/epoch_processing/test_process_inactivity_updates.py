from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.pq.attesting_set import (
    get_core,
    remove_from_attesting_sets,
    set_previous_participation,
)
from eth_consensus_specs.test.helpers.state import next_epoch

CAP = 16
SCORE = 200


def draw_orbit_outside_core(spec, state):
    """
    Leave every validator from ``CAP`` on outside the core, and draw the orbits
    of the previous and current epochs from them. Return the previous epoch's
    attesting set and its scale.
    """
    for index in range(CAP, len(state.validators)):
        remove_from_attesting_sets(spec, state, index)
    for epoch in (spec.get_previous_epoch(state), spec.get_current_epoch(state)):
        core = get_core(spec, state, epoch)
        state.attesting_sets[epoch % spec.ATTESTING_SET_EPOCHS] = spec.compute_attesting_set(
            state, epoch, core, spec.get_attesting_candidates(state, epoch)
        )
    attesting_set = spec.get_attesting_set(state, spec.get_previous_epoch(state))
    return attesting_set, attesting_set.orbit_candidate_count // len(attesting_set.orbit)


def inactivity_penalty(spec, state, index, score):
    return (
        state.validators[index].effective_balance
        * score
        // (spec.config.INACTIVITY_SCORE_BIAS * spec.INACTIVITY_PENALTY_QUOTIENT_BELLATRIX)
    )


def run_inactivity_updates(spec, state, scored, misses):
    for index in scored:
        state.inactivity_scores[index] = SCORE
    set_previous_participation(
        spec, state, [index for index in range(len(state.validators)) if index not in misses]
    )
    yield from run_epoch_processing_with(spec, state, "process_inactivity_updates")


@with_phases([PQ])
@spec_configured_state_test({"CORE_SIZE": CAP, "ORBIT_SIZE": 8})
def test_orbit_inactivity_counts_for_its_draw_in_stall(spec, state):
    """
    In a stall, an orbit miss raises the score by the bias times the epochs its
    draw stands for (48 // 8 = 6) and a vote lowers it by 6. A miss is charged
    on its score less the part of the raise beyond one epoch, multiplied by 6,
    so a lone miss costs 6 times a lone core miss. The core is as upstream.
    """
    for _ in range(spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY + 2):
        next_epoch(spec, state)
    attesting_set, scale = draw_orbit_outside_core(spec, state)
    assert scale == 6
    core_miss, core_vote, core_fresh = list(attesting_set.core)[:3]
    orbit_miss, orbit_vote, orbit_fresh = list(attesting_set.orbit)[:3]

    yield from run_inactivity_updates(
        spec,
        state,
        scored=(core_miss, core_vote, orbit_miss, orbit_vote),
        misses=(core_miss, core_fresh, orbit_miss, orbit_fresh),
    )

    assert spec.is_in_inactivity_leak(state)
    bias = spec.config.INACTIVITY_SCORE_BIAS
    assert state.inactivity_scores[core_miss] == SCORE + bias
    assert state.inactivity_scores[core_vote] == SCORE - 1
    assert state.inactivity_scores[core_fresh] == bias
    assert state.inactivity_scores[orbit_miss] == SCORE + bias * scale
    assert state.inactivity_scores[orbit_vote] == SCORE - scale
    assert state.inactivity_scores[orbit_fresh] == bias * scale

    _, penalties = spec.scale_orbit_deltas(state, spec.get_inactivity_penalty_deltas(state))
    assert penalties[core_miss] == inactivity_penalty(spec, state, core_miss, SCORE + bias)
    assert penalties[core_fresh] == inactivity_penalty(spec, state, core_fresh, bias)
    assert penalties[orbit_miss] == scale * inactivity_penalty(
        spec, state, orbit_miss, SCORE + bias
    )
    assert penalties[orbit_fresh] == scale * penalties[core_fresh] > 0
    assert penalties[core_vote] == penalties[orbit_vote] == 0


@with_phases([PQ])
@spec_configured_state_test({"CORE_SIZE": CAP, "ORBIT_SIZE": 8})
def test_orbit_inactivity_recovers_by_its_draw(spec, state):
    """
    Without a stall, a drawn orbit validator's score also falls by the recovery
    rate times its scale, and a miss from a clean score costs nothing.
    """
    next_epoch(spec, state)
    attesting_set, scale = draw_orbit_outside_core(spec, state)
    orbit_miss, orbit_vote, orbit_fresh = list(attesting_set.orbit)[:3]

    yield from run_inactivity_updates(
        spec,
        state,
        scored=(orbit_miss, orbit_vote),
        misses=(orbit_miss, orbit_fresh),
    )

    assert not spec.is_in_inactivity_leak(state)
    bias = spec.config.INACTIVITY_SCORE_BIAS
    recovery = spec.config.INACTIVITY_SCORE_RECOVERY_RATE
    assert state.inactivity_scores[orbit_vote] == SCORE - scale - recovery * scale
    assert state.inactivity_scores[orbit_miss] == SCORE + bias * scale - recovery * scale
    assert state.inactivity_scores[orbit_fresh] == 0
    _, penalties = spec.scale_orbit_deltas(state, spec.get_inactivity_penalty_deltas(state))
    charged = SCORE - recovery * scale + bias
    assert penalties[orbit_miss] == scale * inactivity_penalty(spec, state, orbit_miss, charged)
    assert penalties[orbit_fresh] == 0
