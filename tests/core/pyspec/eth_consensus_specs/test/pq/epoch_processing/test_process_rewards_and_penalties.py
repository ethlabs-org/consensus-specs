from eth_consensus_specs.test.context import spec_state_test, with_phases, with_presets
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.pq.voting import set_participation
from eth_consensus_specs.test.helpers.state import next_epoch


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
def test_non_voters_paid_as_perfect_attesters(spec, state):
    """
    No voter attested in the previous epoch. Every unslashed validator that
    did not vote is paid each flag's reward, with the flag's participating
    stake being that of those validators; every voter, and a slashed validator
    that did not vote, pays the source and target penalties.
    """
    for _ in range(3):
        next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    voters = spec.get_voting_validator_indices(state, previous_epoch)
    active = spec.get_active_validator_indices(state, previous_epoch)
    others = [index for index in active if index not in voters]
    slashed_other = others[0]
    state.validators[slashed_other].slashed = True
    set_participation(spec, state, previous_epoch, {})
    assert not spec.is_in_inactivity_leak(state)

    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    active_increments = sum(int(state.validators[i].effective_balance) for i in active) // increment
    participating_increments = (
        sum(int(state.validators[i].effective_balance) for i in others if i != slashed_other)
        // increment
    )
    expected = {}
    for index in active:
        base_reward = int(spec.get_base_reward(state, index))
        delta = 0
        for flag_index, flag_weight in enumerate(spec.PARTICIPATION_FLAG_WEIGHTS):
            weight = int(flag_weight)
            if index in others and index != slashed_other:
                delta += (base_reward * weight * participating_increments) // (
                    active_increments * int(spec.WEIGHT_DENOMINATOR)
                )
            elif flag_index != spec.TIMELY_HEAD_FLAG_INDEX:
                delta -= base_reward * weight // int(spec.WEIGHT_DENOMINATOR)
        expected[index] = int(state.balances[index]) + delta
    pre_balances = [int(balance) for balance in state.balances]

    yield from run_epoch_processing_with(spec, state, "process_rewards_and_penalties")

    for index in active:
        assert int(state.balances[index]) == expected[index]
    assert int(state.balances[others[1]]) > pre_balances[others[1]]
