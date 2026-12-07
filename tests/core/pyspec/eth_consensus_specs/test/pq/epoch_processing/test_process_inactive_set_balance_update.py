from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.seats import get_unseated_indices

ADDRESS = b"\x22" * 20


def move_to_inactive_set(spec, state, indices):
    """
    Leave ``indices`` as the fork leaves validators it moves to the inactive
    set, and record the set's total as the fork does.
    """
    epoch = spec.get_current_epoch(state)
    for index in indices:
        validator = state.validators[index]
        validator.withdrawal_credentials = (
            spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
        )
        validator.exit_epoch = epoch
        validator.withdrawable_epoch = spec.FAR_FUTURE_EPOCH
    state.inactive_set_balance = spec.get_total_inactive_set_balance(state, epoch)


@with_phases([PQ])
@spec_state_test
def test_total_kept_without_exits(spec, state):
    indices = get_unseated_indices(spec, state, spec.get_current_epoch(state))[:2]
    move_to_inactive_set(spec, state, indices)
    total = state.inactive_set_balance
    assert total > 0

    yield from run_epoch_processing_with(spec, state, "process_inactive_set_balance_update")

    assert state.inactive_set_balance == total


@with_phases([PQ])
@spec_state_test
def test_full_exit_leaves_total_at_epoch_end(spec, state):
    indices = get_unseated_indices(spec, state, spec.get_current_epoch(state))[:2]
    move_to_inactive_set(spec, state, indices)
    total = state.inactive_set_balance
    leaving = indices[0]
    spec.process_withdrawal_request(
        state,
        spec.WithdrawalRequest(
            source_address=ADDRESS,
            validator_pubkey=spec.XMSS_DEPOSIT_PREFIX + state.validators[leaving].pubkey,
            amount=spec.FULL_EXIT_REQUEST_AMOUNT,
        ),
    )
    # The base reward keeps the total until the epoch ends
    assert state.inactive_set_balance == total

    yield from run_epoch_processing_with(spec, state, "process_inactive_set_balance_update")

    assert state.inactive_set_balance == total - state.validators[leaving].effective_balance
