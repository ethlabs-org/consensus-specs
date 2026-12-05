from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.seats import set_participation
from eth_consensus_specs.test.helpers.state import next_epoch
from eth_consensus_specs.test.pq.block_processing.test_process_validator_pq_registration_request import (
    exit_as_unregistered,
    get_unseated_index,
    prepare_request,
)


def next_epoch_with_full_participation(spec, state):
    epoch = spec.get_current_epoch(state)
    set_participation(spec, state, epoch, spec.get_signer_indices(state, epoch))
    next_epoch(spec, state)


def candidates(spec, state, epoch):
    return [
        index
        for index in spec.get_active_validator_indices(state, epoch)
        if not state.validators[index].slashed
    ]


@with_phases([PQ])
@spec_state_test
def test_rejoined_validator_earns_from_activation(spec, state):
    """
    A validator exited at the fork earns nothing while exited. After it
    registers it becomes active at the activation epoch, a seat candidate and a
    proposer candidate, and earns a validator's reward without a seat from
    then on.
    """
    index = get_unseated_index(spec, state)
    bls_pubkey = exit_as_unregistered(spec, state, index)
    next_epoch_with_full_participation(spec, state)
    next_epoch_with_full_participation(spec, state)

    yield "pre", state

    exited_balance = state.balances[index]
    next_epoch_with_full_participation(spec, state)
    assert state.balances[index] == exited_balance

    spec.process_validator_pq_registration_request(state, prepare_request(spec, bls_pubkey))
    activation_epoch = state.validators[index].activation_epoch
    assert index not in candidates(spec, state, spec.Epoch(activation_epoch - 1))
    assert index in candidates(spec, state, activation_epoch)

    # Not paid before it is active
    while spec.get_current_epoch(state) <= activation_epoch:
        balance = state.balances[index]
        next_epoch_with_full_participation(spec, state)
        assert state.balances[index] == balance

    # Active in the previous epoch, so paid in this transition
    balance = state.balances[index]
    next_epoch_with_full_participation(spec, state)
    assert state.balances[index] > balance
    assert index in spec.get_active_validator_indices(state, spec.get_current_epoch(state))

    yield "post", state
