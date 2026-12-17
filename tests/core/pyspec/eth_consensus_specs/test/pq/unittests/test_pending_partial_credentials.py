from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ


@with_phases([PQ])
@spec_state_test
def test_pending_partial_requires_execution_credentials(spec, state):
    """Consume all due entries but pay only validators with execution credentials."""
    amount = spec.EFFECTIVE_BALANCE_INCREMENT
    address = b"\x44" * 20
    for index, prefix in enumerate((b"\x00", b"\x03", b"\x02")):
        state.validators[index].withdrawal_credentials = prefix + b"\xaa" * 11 + address
        state.balances[index] = spec.MIN_ACTIVATION_BALANCE + amount
        state.pending_partial_withdrawals.append(
            spec.PendingPartialWithdrawal(
                validator_index=index, amount=amount, withdrawable_epoch=0
            )
        )

    withdrawals, _, processed = spec.get_pending_partial_withdrawals(state, 0, [])
    assert processed == 3
    assert [(w.validator_index, w.address, w.amount) for w in withdrawals] == [(2, address, amount)]
