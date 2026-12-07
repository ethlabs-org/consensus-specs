from eth_consensus_specs.test.context import spec_state_test, with_phases, with_presets
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.state import next_epoch


def get_committee_quorum(spec, state, slot):
    """
    Six tenths of the stake of the first committee of ``slot``.
    """
    committee = spec.get_beacon_committee(state, slot, spec.CommitteeIndex(0))
    stake = sum(int(state.validators[index].effective_balance) for index in committee)
    return (
        stake
        * spec.BUILDER_PAYMENT_THRESHOLD_NUMERATOR
        // spec.BUILDER_PAYMENT_THRESHOLD_DENOMINATOR
    )


def set_payment(spec, state, offset, weight, amount):
    state.builder_pending_payments[offset] = spec.BuilderPendingPayment(
        weight=weight,
        withdrawal=spec.BuilderPendingWithdrawal(
            fee_recipient=spec.ExecutionAddress(b"\x11" * 20),
            amount=amount,
            builder_index=0,
        ),
    )


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
def test_quorum_is_six_tenths_of_slot_committee(spec, state):
    """
    A slot's payment needs six tenths of the stake of the committee that votes
    in it. The first slot's committee has twice the stake of the others, so its
    payment one Gwei short of its quorum is not paid, although it outweighs
    six tenths of an average committee. The second slot's payment at exactly
    its quorum is paid.
    """
    next_epoch(spec, state)
    next_epoch(spec, state)
    # The payments of the previous epoch are settled against its committees
    previous_epoch = spec.get_previous_epoch(state)
    start_slot = spec.compute_start_slot_at_epoch(previous_epoch)
    heavy = spec.get_beacon_committee(state, start_slot, spec.CommitteeIndex(0))
    for index in heavy:
        state.validators[index].effective_balance = 2 * spec.MAX_EFFECTIVE_BALANCE
    heavy_quorum = get_committee_quorum(spec, state, start_slot)
    light_quorum = get_committee_quorum(spec, state, start_slot + 1)
    voting_stake = sum(
        int(state.validators[index].effective_balance)
        for index in spec.get_voting_validator_indices(state, previous_epoch)
    )
    average_quorum = (
        voting_stake
        // spec.SLOTS_PER_EPOCH
        * spec.BUILDER_PAYMENT_THRESHOLD_NUMERATOR
        // spec.BUILDER_PAYMENT_THRESHOLD_DENOMINATOR
    )
    assert average_quorum < heavy_quorum - 1
    set_payment(spec, state, 0, heavy_quorum - 1, 1)
    set_payment(spec, state, 1, light_quorum, 2)
    pre_withdrawals = len(state.builder_pending_withdrawals)

    yield from run_epoch_processing_with(spec, state, "process_builder_pending_payments")

    withdrawals = state.builder_pending_withdrawals[pre_withdrawals:]
    assert [int(withdrawal.amount) for withdrawal in withdrawals] == [2]
