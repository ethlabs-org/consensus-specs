"""
Ultra-fast path: the Izar upgrade freezes every unregistered validator that is
not slashed and has not initiated an exit, instead of scheduling its payout.
These tests upgrade Heze states with the Izar spec and call its functions
directly. Izar has no test runner of its own, so they generate no reference
vectors.
"""

from eth_consensus_specs.test.heze.unittests.test_izar_validator_lists import (
    address,
    F,
    GWEI_PER_ETH,
    heze_chain,
    REGISTERED,
    specs,  # noqa: F401
    UNREGISTERED,
    xmss_deposit,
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


def full_exit(izar, state, index, pubkey, source=None, amount=None):
    izar.process_withdrawal_request(
        state,
        izar.WithdrawalRequest(
            source_address=source or address(index),
            validator_pubkey=pubkey,
            amount=izar.FULL_EXIT_REQUEST_AMOUNT if amount is None else amount,
        ),
    )


def test_frozen_owner_full_exit(specs):  # noqa: F811
    """
    The owner of a frozen validator can withdraw it in full at once, by naming
    its derived key from its execution address. It becomes withdrawable after
    MIN_VALIDATOR_WITHDRAWABILITY_DELAY epochs, outside the exit churn, and the
    sweep then pays it. A partial request, a request from another address and
    a request naming the BLS key do nothing.
    """
    heze, izar = specs
    pre = heze_chain(heze, izar)
    post = izar.upgrade_to_izar(pre.copy())
    derived = izar.compute_legacy_xmss_pubkey(pre.validators[UNREGISTERED].pubkey)
    named = izar.XMSS_DEPOSIT_PREFIX + derived
    before = post.validators[UNREGISTERED].copy()
    exit_balance = post.exit_balance_to_consume
    earliest_exit = post.earliest_exit_epoch

    full_exit(izar, post, UNREGISTERED, named, amount=GWEI_PER_ETH)
    full_exit(izar, post, UNREGISTERED, named, source=address(REGISTERED))
    full_exit(izar, post, UNREGISTERED, pre.validators[UNREGISTERED].pubkey)
    assert post.validators[UNREGISTERED] == before

    full_exit(izar, post, UNREGISTERED, named)
    withdrawable = F + izar.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    assert post.validators[UNREGISTERED].withdrawable_epoch == withdrawable
    assert post.validators[UNREGISTERED].exit_epoch == F
    assert not izar.is_frozen_validator(post.validators[UNREGISTERED])
    assert post.exit_balance_to_consume == exit_balance
    assert post.earliest_exit_epoch == earliest_exit
    assert UNREGISTERED not in sweep_paid(izar, post, withdrawable - 1)
    assert UNREGISTERED in sweep_paid(izar, post, withdrawable)


def test_queued_top_ups_for_frozen_validators_are_credited(specs):  # noqa: F811
    """
    Top-ups queued for frozen validators are credited at once without churn,
    instead of rotating to the back of the queue, so a deposit for a registered
    validator behind them is credited in the same epoch.
    """
    heze, izar = specs
    frozen = list(range(20, 40))
    pre = heze_chain(heze, izar, unregistered=tuple(frozen))
    post = izar.upgrade_to_izar(pre.copy())
    deposits = []
    for index in frozen + [REGISTERED]:
        key = post.validator_pq_keys[index]
        credentials = post.validators[index].withdrawal_credentials
        deposits.append(xmss_deposit(izar, key.pubkey, key.vrf_root, credentials, GWEI_PER_ETH))
    post.pending_deposits = izar.PendingDeposits(data=deposits)
    before = [int(b) for b in post.balances]
    epochs = 0
    while int(post.balances[REGISTERED]) == before[REGISTERED]:
        izar.process_pending_deposits(post)
        epochs += 1
        assert epochs < 10
    per_epoch = int(izar.MAX_PENDING_DEPOSITS_PER_EPOCH)
    assert epochs == (len(deposits) + per_epoch - 1) // per_epoch
    for index in frozen:
        assert int(post.balances[index]) == before[index] + GWEI_PER_ETH
        assert izar.is_frozen_validator(post.validators[index])
    assert len(post.pending_deposits) == 0
