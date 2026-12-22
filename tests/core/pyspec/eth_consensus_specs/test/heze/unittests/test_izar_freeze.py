"""
Ultra-fast path: the Izar upgrade freezes every unregistered validator that is
not slashed and has not initiated an exit, instead of scheduling its payout.
These tests upgrade Heze states with the Izar spec and call its functions
directly. Izar has no test runner of its own, so they generate no reference
vectors.
"""

from eth_consensus_specs.test.heze.unittests.test_izar_validator_lists import (
    F,
    heze_chain,
    REGISTERED,
    specs,  # noqa: F401
    UNREGISTERED,
)

EXITING, SLASHED, SOURCE = 10, 11, 12


def sweep_paid(izar, state, epoch):
    """The indices that the sweep pays over the whole registry at ``epoch``."""
    state = state.copy()
    state.slot = izar.compute_start_slot_at_epoch(epoch)
    paid = set()
    for start in range(len(state.validators)):
        state.next_withdrawal_validator_index = start
        withdrawals, _, _ = izar.get_validators_sweep_withdrawals(state, 0, [])
        if any(int(w.validator_index) == start for w in withdrawals):
            paid.add(start)
    return paid


def test_unregistered_validator_is_frozen(specs):  # noqa: F811
    """
    An unregistered validator exits at the fork and is never withdrawable, so
    the sweep never pays it, even long after the delay that would have applied.
    One that was exiting, or slashed, keeps a finite withdrawable epoch.
    """
    heze, izar = specs
    pre = heze_chain(heze, izar, unregistered=(UNREGISTERED, EXITING, SLASHED))
    heze.initiate_validator_exit(pre, EXITING)
    pre.validators[SLASHED].slashed = True
    pre.validators[SLASHED].withdrawable_epoch = F + 100
    post = izar.upgrade_to_izar(pre.copy())

    frozen = post.validators[UNREGISTERED]
    assert frozen.exit_epoch == F
    assert frozen.withdrawable_epoch == izar.FAR_FUTURE_EPOCH
    assert izar.is_frozen_validator(frozen)
    assert not izar.is_frozen_validator(post.validators[REGISTERED])
    assert not izar.is_frozen_validator(post.validators[EXITING])
    assert post.validators[EXITING].withdrawable_epoch != izar.FAR_FUTURE_EPOCH
    assert not izar.is_frozen_validator(post.validators[SLASHED])
    # The record keeps its BLS key and credentials; only the epochs change
    assert frozen.pubkey == pre.validators[UNREGISTERED].pubkey
    assert frozen.withdrawal_credentials == pre.validators[UNREGISTERED].withdrawal_credentials

    delay = int(izar.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY)
    assert UNREGISTERED not in sweep_paid(izar, post, F + delay + 1)
    # Not active, so no duties
    assert not izar.is_active_validator(frozen, izar.Epoch(F))
    assert UNREGISTERED not in izar.get_attesting_candidates(post, izar.Epoch(F))


def test_consolidation_source_without_counted_target_stays_frozen(specs):  # noqa: F811
    """
    A source that registered a consolidation into a target whose own
    registration did not count moves nothing at the upgrade, and keeps its
    balance frozen instead of being paid out. A source whose target counts
    hands over its balance and is frozen empty.
    """
    heze, izar = specs
    for target_counts in (True, False):
        pre = heze_chain(heze, izar, unregistered=(SOURCE,))
        target = REGISTERED
        pre.validator_pq_registrations.append(
            heze.ValidatorPQRegistration(
                validator_index=SOURCE,
                pq_data=b"\x00" * 80,
                target_index=target,
                sweep_threshold=0,
                slot=1,
            )
        )
        for registration in pre.validator_pq_registrations:
            if registration.validator_index == target:
                registration.sweep_threshold = 2048
                if not target_counts:
                    registration.slot = pre.slot
        balance = int(pre.balances[SOURCE])
        post = izar.upgrade_to_izar(pre.copy())
        assert izar.is_frozen_validator(post.validators[SOURCE])
        if target_counts:
            assert int(post.balances[SOURCE]) == 0
            assert int(post.balances[target]) >= 2 * balance
        else:
            assert int(post.balances[SOURCE]) == balance
