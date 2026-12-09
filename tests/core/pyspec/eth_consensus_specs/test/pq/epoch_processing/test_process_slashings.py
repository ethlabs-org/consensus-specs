from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_to
from eth_consensus_specs.test.helpers.pq.attesting_set import remove_from_attesting_sets


def get_penalty(spec, state, index, total):
    adjusted = min(sum(state.slashings) * spec.PROPORTIONAL_SLASHING_MULTIPLIER_BELLATRIX, total)
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    per_increment = adjusted // (total // increment)
    return per_increment * (state.validators[index].effective_balance // increment)


@with_phases([PQ])
@spec_configured_state_test({"ORBIT_SIZE": 0})
def test_slashings_outside_attesting_set_measured_against_it(spec, state):
    """
    Validators outside the attesting set add their effective balance to
    ``state.slashings``, but the proportional penalty divides by the stake of
    the attesting set only. A correlated slashing of validators outside it, as
    when an operator runs its keys twice, is therefore penalized by all active
    stake over the attesting stake times more than with Heze's denominator,
    about 2.7 times at the stake expected at the upgrade.
    """
    epoch = spec.get_current_epoch(state)
    # Half the validators are outside the attesting set
    outside = list(range(len(state.validators) // 2, len(state.validators)))
    for index in outside:
        remove_from_attesting_sets(spec, state, index)
    slashed = outside[:4]
    for index in slashed:
        spec.slash_validator(state, index)
        # The penalty applies at the end of this epoch
        state.validators[index].withdrawable_epoch = epoch + spec.EPOCHS_PER_SLASHINGS_VECTOR // 2

    run_epoch_processing_to(spec, state, "process_slashings")
    total = spec.get_total_active_balance(state)
    stake = spec.get_total_active_stake(state)
    assert total < stake
    pre_balances = list(state.balances)
    yield "pre", state
    spec.process_slashings(state)
    yield "post", state

    for index in slashed:
        penalty = get_penalty(spec, state, index, total)
        assert state.balances[index] == pre_balances[index] - penalty
        # Larger than the penalty measured against all active stake
        assert penalty > get_penalty(spec, state, index, stake)
