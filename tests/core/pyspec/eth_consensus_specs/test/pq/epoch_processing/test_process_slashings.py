from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_to
from eth_consensus_specs.test.helpers.pq.dynasty import seat_half


@with_phases([PQ])
@spec_state_test
def test_correlation_penalty_against_finality_voters(spec, state):
    """
    Slashing a third of the finality voters' stake burns the whole balance of
    the slashed, as slashing a third of all stake does without the fast path.
    """
    seat_half(spec, state)
    epoch = spec.get_current_epoch(state)
    voters = sorted(spec.get_finality_voter_indices(state, epoch))
    voter_balance = sum(state.validators[i].effective_balance for i in voters)
    total_balance = spec.get_total_active_balance(state)
    assert voter_balance < total_balance

    slashed = voters[: len(voters) // 3 + 1]
    slashed_balance = sum(state.validators[i].effective_balance for i in slashed)
    assert slashed_balance * spec.PROPORTIONAL_SLASHING_MULTIPLIER_BELLATRIX >= voter_balance
    for index in slashed:
        validator = state.validators[index]
        validator.slashed = True
        validator.withdrawable_epoch = epoch + spec.EPOCHS_PER_SLASHINGS_VECTOR // 2
    state.slashings[0] = slashed_balance
    run_epoch_processing_to(spec, state, "process_slashings")
    pre_balances = {index: state.balances[index] for index in slashed}

    yield "pre", state
    spec.process_slashings(state)
    yield "post", state

    for index in slashed:
        # The penalty is the whole effective balance, up to rounding
        increments = state.validators[index].effective_balance // spec.EFFECTIVE_BALANCE_INCREMENT
        penalty = pre_balances[index] - state.balances[index]
        assert penalty >= state.validators[index].effective_balance - increments
