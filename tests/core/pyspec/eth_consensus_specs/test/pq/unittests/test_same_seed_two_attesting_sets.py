from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.pq.attesting_set import get_core, NO_ORBIT
from eth_consensus_specs.test.helpers.state import next_epoch

CAP = 48
CHURN = {"CONSOLIDATION_CHURN_LIMIT_QUOTIENT": 16}


def target_epoch(spec, state):
    return spec.get_current_epoch(state) + spec.MIN_SEED_LOOKAHEAD + 1


@with_phases([PQ])
@spec_configured_state_test({**NO_ORBIT, **CHURN, "CORE_SIZE": CAP})
def test_same_seed_two_attesting_sets(spec, state):
    """
    The attesting set of an epoch depends on the blocks of the epoch two
    before it, not only on its seed: a slashing included there removes a
    candidate. Two branches whose blocks reveal the same RANDAO values, as
    with a proposer that equivocates with and without a slashing, share the
    seed of the epoch after next and differ in its attesting set and
    committees. A committee cache keyed by the seed alone serves one branch
    the other's committees. This is a unit test, not a vector: a vector for
    it needs two branches in fork choice.
    """
    next_epoch(spec, state)
    epoch = target_epoch(spec, state)
    with_slashing = state.copy()
    slashed = get_core(spec, state, spec.get_current_epoch(state))[0]
    spec.slash_validator(with_slashing, slashed)

    next_epoch(spec, state)
    next_epoch(spec, with_slashing)

    for domain in (spec.DOMAIN_BEACON_ATTESTER, spec.DOMAIN_ORBIT):
        assert spec.get_seed(state, epoch, domain) == spec.get_seed(with_slashing, epoch, domain)
    assert slashed in get_core(spec, state, epoch)
    assert slashed not in get_core(spec, with_slashing, epoch)
    slot = spec.compute_start_slot_at_epoch(epoch)
    assert any(
        spec.get_beacon_committee(state, s, 0) != spec.get_beacon_committee(with_slashing, s, 0)
        for s in range(slot, slot + spec.SLOTS_PER_EPOCH)
    )
