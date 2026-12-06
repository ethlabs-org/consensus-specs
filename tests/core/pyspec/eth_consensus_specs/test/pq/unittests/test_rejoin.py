from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.seats import set_participation
from eth_consensus_specs.test.helpers.state import next_epoch
from eth_consensus_specs.test.pq.block_processing.test_process_validator_pq_registration_request import (
    prepare_rejoin,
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
def test_rejoin_activates_once_eligibility_finalized(spec, state):
    index, bls_pubkey = prepare_rejoin(spec, state)
    current_epoch = spec.get_current_epoch(state)
    spec.process_validator_pq_registration_request(state, prepare_request(spec, bls_pubkey))
    activation_epoch = current_epoch + 1 + spec.MAX_SEED_LOOKAHEAD
    pre_seat_weight = spec.get_total_seat_weight(state, activation_epoch)

    # Not activated while its eligibility is not finalized
    state.finalized_checkpoint = spec.Checkpoint(epoch=current_epoch)
    spec.process_registry_updates(state)
    assert state.validators[index].activation_epoch == spec.FAR_FUTURE_EPOCH

    # Activated with no churn once it is, at the epoch an activation now takes effect
    state.finalized_checkpoint = spec.Checkpoint(epoch=current_epoch + 1)
    spec.process_registry_updates(state)
    validator = state.validators[index]
    assert validator.activation_epoch == activation_epoch
    assert not spec.is_active_validator(validator, activation_epoch - 1)
    assert spec.is_active_validator(validator, activation_epoch)
    # It holds no seat, so no quorum weight changes
    assert spec.get_total_seat_weight(state, activation_epoch) == pre_seat_weight


@with_phases([PQ])
@spec_state_test
def test_rejoined_validator_earns_from_activation(spec, state):
    """
    A validator exited at the fork is parked and paid. After it
    registers it is activated once its eligibility is finalized, becomes a seat
    and proposer candidate from its activation epoch, holds no seat before
    then, and earns a validator's reward from the first epoch it was active.
    """
    index, bls_pubkey = prepare_rejoin(spec, state)
    next_epoch_with_full_participation(spec, state)
    # Parked, so paid a share of an active validator's reward
    parked_balance = state.balances[index]
    next_epoch_with_full_participation(spec, state)
    assert state.balances[index] > parked_balance

    rejoin_epoch = spec.get_current_epoch(state)
    spec.process_validator_pq_registration_request(state, prepare_request(spec, bls_pubkey))

    # Activated in the first epoch transition that sees its eligibility epoch
    # finalized, effective MAX_SEED_LOOKAHEAD + 1 epochs later
    expected_activation_epoch = None
    while expected_activation_epoch is None:
        epoch = spec.get_current_epoch(state)
        assert epoch < rejoin_epoch + 10
        balance = state.balances[index]
        next_epoch_with_full_participation(spec, state)
        assert state.balances[index] == balance
        if state.finalized_checkpoint.epoch >= rejoin_epoch + 1:
            expected_activation_epoch = epoch + 1 + spec.MAX_SEED_LOOKAHEAD
    validator = state.validators[index]
    assert validator.activation_epoch == expected_activation_epoch
    assert index not in candidates(spec, state, spec.Epoch(expected_activation_epoch - 1))
    assert index in candidates(spec, state, expected_activation_epoch)

    # Not paid, as it is no longer parked, and holds no seat before it is active
    while spec.get_current_epoch(state) <= expected_activation_epoch:
        epoch = spec.get_current_epoch(state)
        if epoch < expected_activation_epoch:
            assert index not in spec.get_signer_indices(state, epoch)
        balance = state.balances[index]
        next_epoch_with_full_participation(spec, state)
        assert state.balances[index] == balance

    # Active in the previous epoch, so paid in this transition
    balance = state.balances[index]
    next_epoch_with_full_participation(spec, state)
    assert state.balances[index] > balance
