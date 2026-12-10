from eth_consensus_specs.test.context import spec_configured_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.pq.attesting_set import (
    get_core,
    NO_ORBIT,
    remove_from_attesting_sets,
)
from eth_consensus_specs.test.helpers.state import next_epoch

ETH = 10**9
CAP = 48
# Enough churn that a 1 ETH step in it is visible
CHURN = {"CONSOLIDATION_CHURN_LIMIT_QUOTIENT": 16}


@with_phases([PQ])
@spec_configured_state_test({**NO_ORBIT, **CHURN, "CORE_SIZE": CAP})
def test_core_entry_churn_after_effective_balance_updates(spec, state):
    """
    The core entry churn is read after the effective balance updates of the
    epoch. Core validators whose effective balances step down in the epoch
    lower it below its value at the start of the epoch, so an entrant whose
    effective balance equals the start-of-epoch churn waits, and the budget
    carries the churn read after the updates. A client that reads a total
    cached at the start of the epoch seats the entrant.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    for index in outside:
        remove_from_attesting_sets(spec, state, index)
    churn = int(spec.get_core_entry_churn_limit(state))
    entrant = outside[0]
    validator = state.validators[entrant]
    validator.withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX
        + int(spec.MAX_EFFECTIVE_BALANCE_PQ // ETH).to_bytes(2, "little")
        + b"\x00" * 9
        + validator.withdrawal_credentials[12:]
    )
    validator.effective_balance = churn
    state.balances[entrant] = churn
    # Four core validators' balances fall, so their effective balances step down
    for index in range(4):
        state.balances[index] = 20 * ETH
    after = state.copy()
    spec.process_effective_balance_updates(after)
    churn_after = int(spec.get_core_entry_churn_limit(after))
    assert churn_after < churn
    epoch = spec.get_current_epoch(state) + spec.MIN_SEED_LOOKAHEAD + 1
    assert state.core_entry_balance == 0
    yield "pre", state

    slots = spec.SLOTS_PER_EPOCH - state.slot % spec.SLOTS_PER_EPOCH
    yield "slots", int(slots)
    spec.process_slots(state, state.slot + slots)

    yield "post", state
    assert state.validators[entrant].effective_balance == churn
    assert entrant not in get_core(spec, state, epoch)
    assert 0 < state.core_entry_balance < churn
