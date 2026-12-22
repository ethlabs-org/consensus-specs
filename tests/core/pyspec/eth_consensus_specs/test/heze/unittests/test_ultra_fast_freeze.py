"""
Ultra-fast path bench: build Heze states with the minimal Heze spec, upgrade
them with the minimal Izar spec, and check what happens to validators that did
not register. Run on #6044 as is and on the keep-in-place variant; the
``FROZEN`` flag tells which rule the generated Izar spec follows.
"""

from eth_consensus_specs.heze import minimal as heze
from eth_consensus_specs.izar import minimal as izar
from eth_consensus_specs.test.helpers.genesis import create_genesis_state

F = 4
COUNT = 64
REGISTERED = range(16)
FROZEN = "ultra-fast" in open(izar.__file__).read() or hasattr(izar, "is_frozen_validator")


def pq_data(key_index):
    return (key_index + 1).to_bytes(2, "little") * 40


def address(index):
    return bytes([index + 1]) * 20


def register(state, index, key_index):
    validator = state.validators[index]
    heze.process_validator_pq_registration_request(
        state,
        heze.ValidatorPQRegistrationRequest(
            source_address=validator.withdrawal_credentials[12:],
            validator_pubkey=validator.pubkey,
            pq_data=pq_data(key_index),
            sweep_threshold=32,
        ),
    )


def heze_chain(registered=REGISTERED):
    state = create_genesis_state(
        heze, [heze.MIN_ACTIVATION_BALANCE] * COUNT, heze.MIN_ACTIVATION_BALANCE
    )
    for index in range(COUNT):
        state.validators[index].withdrawal_credentials = (
            heze.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + address(index)
        )
    heze.process_slots(state, 1)
    for index in registered:
        register(state, index, index)
    return state


def upgrade(state):
    pre = state.copy()
    heze.process_slots(pre, heze.compute_start_slot_at_epoch(F))
    pre.finalized_checkpoint = heze.Checkpoint(epoch=F - 1, root=heze.Root())
    return izar.upgrade_to_izar(pre)


def full_exit(state, index):
    pubkey = izar.Bytes48(izar.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey)
    izar.process_withdrawal_request(
        state,
        izar.WithdrawalRequest(
            source_address=address(index),
            validator_pubkey=pubkey,
            amount=izar.FULL_EXIT_REQUEST_AMOUNT,
        ),
    )


def sweep_at(state, epoch):
    """The sweep's withdrawals over the whole registry at ``epoch``."""
    state = state.copy()
    state.slot = izar.compute_start_slot_at_epoch(epoch)
    paid = {}
    for start in range(COUNT):
        state.next_withdrawal_validator_index = start
        withdrawals, _, _ = izar.get_validators_sweep_withdrawals(state, 0, [])
        for withdrawal in withdrawals:
            if int(withdrawal.validator_index) == start:
                paid[start] = int(withdrawal.amount)
    return paid


def test_unregistered_stake_fate():
    post = upgrade(heze_chain())
    unregistered = [i for i in range(COUNT) if i not in REGISTERED]
    delay = int(izar.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY)
    for index in unregistered:
        validator = post.validators[index]
        assert validator.exit_epoch == F
        if FROZEN:
            assert validator.withdrawable_epoch == izar.FAR_FUTURE_EPOCH
        else:
            assert validator.withdrawable_epoch == F + delay
    # After the delay, #6044's sweep pays every unregistered validator in full;
    # the keep-in-place variant pays none of them
    paid = sweep_at(post, F + delay + 1)
    if FROZEN:
        assert not set(paid) & set(unregistered)
    else:
        assert set(paid) >= set(unregistered)
        assert all(paid[i] == int(post.balances[i]) for i in unregistered)
    print(
        "FATE",
        "frozen" if FROZEN else "6044",
        len(unregistered),
        "unregistered;",
        len(set(paid) & set(unregistered)),
        "swept at F+delay+1",
    )


def test_frozen_owner_can_still_withdraw():
    if not FROZEN:
        return
    post = upgrade(heze_chain())
    index = 40
    full_exit(post, index)
    withdrawable = int(post.validators[index].withdrawable_epoch)
    assert withdrawable == F + int(izar.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY)
    assert index in sweep_at(post, withdrawable)
    # A partial request does nothing, and a request from another address does nothing
    other = 41
    before = post.validators[other].copy()
    pubkey = izar.Bytes48(izar.XMSS_DEPOSIT_PREFIX + post.validators[other].pubkey)
    izar.process_withdrawal_request(
        post,
        izar.WithdrawalRequest(source_address=address(other), validator_pubkey=pubkey, amount=1),
    )
    izar.process_withdrawal_request(
        post,
        izar.WithdrawalRequest(
            source_address=address(0),
            validator_pubkey=pubkey,
            amount=izar.FULL_EXIT_REQUEST_AMOUNT,
        ),
    )
    assert post.validators[other] == before


def follow_up_fork(state, index, key, epoch):
    """
    What a later fork must be able to do: give a frozen validator, found by its
    marker and authorised by its execution address, a new key and duties again.
    Written here as a test function; nothing in Izar runs it.
    """
    validator = state.validators[index]
    assert validator.exit_epoch == F and validator.withdrawable_epoch == izar.FAR_FUTURE_EPOCH
    assert validator.execution_address == izar.ExecutionAddress(address(index))
    assert state.balances[index] > 0
    validator.pubkey = izar.XMSSPubkey(key)
    validator.exit_epoch = izar.FAR_FUTURE_EPOCH
    validator.activation_epoch = izar.compute_activation_exit_epoch(epoch)


def test_follow_up_fork_can_restore():
    post = upgrade(heze_chain())
    index = 33
    later = F + int(izar.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY) + 10
    paid = sweep_at(post, later)
    if not FROZEN:
        # On #6044 the stake has been paid out by then: nothing to restore
        assert index in paid
        return
    assert index not in paid
    post.slot = izar.compute_start_slot_at_epoch(later)
    follow_up_fork(post, index, pq_data(1000)[:40], later)
    active_from = int(post.validators[index].activation_epoch)
    assert izar.is_active_validator(post.validators[index], izar.Epoch(active_from))
    assert not izar.is_active_validator(post.validators[index], izar.Epoch(active_from - 1))
    assert len({bytes(v.pubkey) for v in post.validators}) == COUNT


def test_how_few_registrations_upgrade():
    """
    The smallest number of registered validators (32 ETH each) with which the
    upgrade and the first epochs of #6044 work on the minimal preset.
    """
    results = {}
    for n in (0, 1, 4, 7, 8, 16):
        try:
            post = upgrade(heze_chain(range(n)))
            izar.process_slots(post, izar.compute_start_slot_at_epoch(F + 3))
            results[n] = "ok"
        except Exception as error:
            results[n] = type(error).__name__
    print("FEW", "frozen" if FROZEN else "6044", results)


def pending_topup(state, index, amount, slot):
    # A Heze deposit for an existing validator, named by its BLS key
    return heze.PendingDeposit(
        pubkey=state.validators[index].pubkey,
        withdrawal_credentials=state.validators[index].withdrawal_credentials,
        amount=amount,
        signature=heze.BLSSignature(),
        slot=slot,
    )


def test_pending_topups_to_unregistered():
    """
    Heze top-ups still queued at the upgrade for unregistered validators, ahead
    of a deposit for a registered one. Count the epochs until the registered
    one is credited, and what happens to the top-ups.
    """
    state = heze_chain()
    frozen_count = 40
    for index in range(16, 16 + frozen_count):
        state.pending_deposits.append(pending_topup(state, index, 10**9, 1))
    live = 3
    state.pending_deposits.append(pending_topup(state, live, 10**9, 1))
    post = upgrade(state)
    post.finalized_checkpoint = izar.Checkpoint(epoch=F, root=izar.Root())
    live_balance = int(post.balances[live])
    frozen_before = sum(int(post.balances[i]) for i in range(16, 16 + frozen_count))
    epochs = None
    later = 5
    later_balance = int(post.balances[later])
    later_epochs = None
    for epoch in range(1, 20):
        if epoch == 4:
            # A later top-up for a registered validator, named by its XMSS key
            post.pending_deposits.append(
                izar.PendingDeposit(
                    pubkey=izar.Bytes48(izar.XMSS_DEPOSIT_PREFIX + post.validators[later].pubkey),
                    withdrawal_credentials=heze_chain().validators[later].withdrawal_credentials,
                    amount=10**9,
                    signature=izar.BLSSignature(),
                    slot=1,
                )
            )
        izar.process_pending_deposits(post)
        if int(post.balances[live]) > live_balance and epochs is None:
            epochs = epoch
        if int(post.balances[later]) > later_balance and later_epochs is None:
            later_epochs = epoch - 3
    frozen_after = sum(int(post.balances[i]) for i in range(16, 16 + frozen_count))
    print(
        "TOPUPS",
        "frozen" if FROZEN else "6044",
        "live credited after",
        epochs,
        "epochs; later deposit after",
        later_epochs,
        "; queue",
        len(post.pending_deposits),
        "; unregistered credited ETH",
        (frozen_after - frozen_before) // 10**9,
    )


def test_bls_named_full_exit():
    if not FROZEN:
        return
    post = upgrade(heze_chain())
    pre_state = heze_chain()
    index, live = 50, 2
    for target in (index, live):
        izar.process_withdrawal_request(
            post,
            izar.WithdrawalRequest(
                source_address=address(target),
                validator_pubkey=pre_state.validators[target].pubkey,
                amount=izar.FULL_EXIT_REQUEST_AMOUNT,
            ),
        )
    assert post.validators[index].withdrawable_epoch == F + int(
        izar.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    # A live validator named by its old BLS key is not found
    assert post.validators[live].exit_epoch == izar.FAR_FUTURE_EPOCH


def test_astra_checks():
    """Excess skim of a frozen 0x01 validator, and a BLS-named top-up after F."""
    state = heze_chain()
    index = 33
    state.validators[index].withdrawal_credentials = (
        heze.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + address(index)
    )
    state.balances[index] = 33 * 10**9
    bls_pubkey = state.validators[index].pubkey
    credentials = state.validators[index].withdrawal_credentials
    post = upgrade(state)
    skim = sweep_at(post, F).get(index)
    before = len(post.pending_deposits)
    izar.process_deposit_request(
        post,
        izar.DepositRequest(
            pubkey=bls_pubkey,
            withdrawal_credentials=credentials,
            amount=10**9,
            signature=izar.BLSSignature(),
            index=0,
        ),
    )
    queued = len(post.pending_deposits) - before
    print("ASTRA skim", skim, "; BLS top-up queued", queued)
    if FROZEN:
        # Credited to the frozen validator once finalized
        post.finalized_checkpoint = izar.Checkpoint(epoch=F + 1, root=izar.Root())
        post.slot = izar.compute_start_slot_at_epoch(F + 1)
        balance = int(post.balances[index])
        izar.process_pending_deposits(post)
        assert int(post.balances[index]) == balance + 10**9


def consolidation_upgrade(target_finalized):
    state = heze_chain()
    source, target = 40, 3
    heze.process_validator_pq_registration_request(
        state,
        heze.ValidatorPQRegistrationRequest(
            source_address=address(source),
            validator_pubkey=state.validators[source].pubkey,
            pq_data=b"\x00" * 32 + bytes(state.validators[target].pubkey),
            sweep_threshold=0,
        ),
    )
    for registration in state.validator_pq_registrations:
        if registration.validator_index == target:
            registration.sweep_threshold = 2048
            if not target_finalized:
                registration.slot = 10**6
    return upgrade(state), source, target


def test_consolidation_sources_with_pause():
    """
    A source that registered a consolidation into a registered target moves its
    balance at the upgrade. If the target's registration is not finalized, the
    move does not happen, and the source keeps its balance frozen rather than
    being paid out.
    """
    if not FROZEN:
        return
    post, source, target = consolidation_upgrade(True)
    assert int(post.balances[source]) == 0
    assert int(post.balances[target]) > 63 * 10**9
    post, source, target = consolidation_upgrade(False)
    assert izar.is_frozen_validator(post.validators[source])
    assert izar.is_frozen_validator(post.validators[target])
    assert int(post.balances[source]) > 31 * 10**9
