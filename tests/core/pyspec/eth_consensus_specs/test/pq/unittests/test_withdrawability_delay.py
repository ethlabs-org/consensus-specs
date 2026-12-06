from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.withdrawals import (
    set_compounding_withdrawal_credential_with_balance,
)


def assert_pq_delay_differs(spec):
    # The checks below tell the two delays apart only if they differ
    assert (
        spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY_PQ
        != spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )


@with_phases([PQ])
@spec_state_test
def test_weak_subjectivity_period_is_withdrawability_delay(spec, state):
    assert spec.compute_weak_subjectivity_period(state) == (
        spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY_PQ
    )
    yield from ()


@with_phases([PQ])
@spec_state_test
def test_exit_withdrawable_after_pq_delay(spec, state):
    assert_pq_delay_differs(spec)
    index = 0

    spec.initiate_validator_exit(state, index)

    validator = state.validators[index]
    assert validator.withdrawable_epoch == (
        validator.exit_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY_PQ
    )
    yield from ()


@with_phases([PQ])
@spec_state_test
def test_consolidation_source_withdrawable_after_pq_delay(spec, state):
    """
    A consolidation sets its source's withdrawable epoch itself, so it must use
    the PQ delay too, or consolidating seated validators would bypass it.
    """
    assert_pq_delay_differs(spec)
    source, target = 0, 1

    spec.initiate_validator_consolidation(state, source, target)

    validator = state.validators[source]
    assert validator.withdrawable_epoch == (
        validator.exit_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY_PQ
    )
    yield from ()


@with_phases([PQ])
@spec_state_test
def test_partial_withdrawal_withdrawable_after_pq_delay(spec, state):
    """
    A partial withdrawal leaves the balance slashable until it is withdrawable,
    after the PQ delay, so a seated validator cannot take out most of its stake
    sooner than it could exit.
    """
    assert_pq_delay_differs(spec)
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    index = 0
    address = b"\x22" * 20
    excess = spec.Gwei(10**9)
    set_compounding_withdrawal_credential_with_balance(
        spec,
        state,
        index,
        effective_balance=spec.MIN_ACTIVATION_BALANCE,
        balance=spec.MIN_ACTIVATION_BALANCE + excess,
        address=address,
    )
    request = spec.WithdrawalRequest(
        source_address=address,
        validator_pubkey=spec.Bytes48(spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey),
        amount=excess,
    )

    spec.process_withdrawal_request(state, request)

    assert len(state.pending_partial_withdrawals) == 1
    withdrawal = state.pending_partial_withdrawals[0]
    assert withdrawal.amount == excess
    assert withdrawal.withdrawable_epoch == (
        state.earliest_exit_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY_PQ
    )
    yield from ()


@with_phases([PQ])
@spec_state_test
def test_block_requests_cover_weak_subjectivity_period(spec, state):
    """
    Nodes serve blocks for at least the weak subjectivity period, which is
    the PQ withdrawability delay, and for no shorter a range than in Gloas.
    """
    epochs = spec.compute_min_epochs_for_block_requests()
    assert epochs >= spec.compute_weak_subjectivity_period(state)
    churn_term = (
        3
        * spec.config.CHURN_LIMIT_QUOTIENT_GLOAS
        * spec.config.CONSOLIDATION_CHURN_LIMIT_QUOTIENT
        // (
            2 * spec.config.CONSOLIDATION_CHURN_LIMIT_QUOTIENT
            + 3 * spec.config.CHURN_LIMIT_QUOTIENT_GLOAS
        )
        // 2
    )
    assert epochs == spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY_PQ + churn_term
    assert epochs > spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY + churn_term
    yield from ()
