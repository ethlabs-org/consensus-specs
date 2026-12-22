"""
The Izar upgrade, checked on Heze states upgraded with the minimal Izar spec.
Izar has no test runner of its own, so these tests generate no reference
vectors.
"""

from types import SimpleNamespace

from eth_consensus_specs.heze import minimal as heze
from eth_consensus_specs.izar import minimal as izar
from eth_consensus_specs.test.helpers.genesis import create_genesis_state

F = 6
COUNT = 64
QUEUED, SLASHED, WITHDRAWABLE, REGISTERED_QUEUED = 1, 2, 3, 4


def pq_data(index):
    # 40 bytes of key and 40 of VRF root, unique per index
    return (index + 1).to_bytes(2, "little") * 40


def chain(unregistered):
    """
    A Heze state at the start of epoch F whose validators all registered at
    slot 1, finalized, except ``unregistered``.
    """
    state = create_genesis_state(
        heze, [heze.MIN_ACTIVATION_BALANCE] * COUNT, heze.MIN_ACTIVATION_BALANCE
    )
    for index in range(COUNT):
        state.validators[index].withdrawal_credentials = (
            heze.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + bytes([index + 1]) * 20
        )
        if index not in unregistered:
            state.validator_pq_registrations.append(
                heze.ValidatorPQRegistration(
                    validator_index=index,
                    pq_data=pq_data(index),
                    target_index=index,
                    sweep_threshold=32,
                    slot=1,
                )
            )
    heze.process_slots(state, heze.compute_start_slot_at_epoch(F))
    state.finalized_checkpoint = heze.Checkpoint(epoch=F - 2, root=heze.Root())
    return state


def test_legacy_validators_exit_at_the_upgrade():
    """
    An unregistered validator with an exit queued after the upgrade exits at
    the upgrade, since nobody can sign for it, and becomes withdrawable after
    the unregistered delay. A slashed one exits at the upgrade and keeps its
    withdrawable epoch, as does one that is already withdrawable. A registered
    validator keeps its queued exit.
    """
    state = chain(unregistered={QUEUED, SLASHED, WITHDRAWABLE})
    for index in (QUEUED, SLASHED, REGISTERED_QUEUED):
        state.validators[index].exit_epoch = F + 3
        state.validators[index].withdrawable_epoch = F + 3 + 256
    state.validators[SLASHED].slashed = True
    state.validators[SLASHED].withdrawable_epoch = F + 8192
    state.validators[WITHDRAWABLE].exit_epoch = F - 2
    state.validators[WITHDRAWABLE].withdrawable_epoch = F - 1

    post = izar.upgrade_to_izar(state.copy())

    delay = izar.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
    assert post.validators[QUEUED].exit_epoch == F
    assert post.validators[QUEUED].withdrawable_epoch == F + delay
    assert post.validators[SLASHED].exit_epoch == F
    assert post.validators[SLASHED].withdrawable_epoch == F + 8192
    assert post.validators[WITHDRAWABLE].exit_epoch == F - 2
    assert post.validators[WITHDRAWABLE].withdrawable_epoch == F - 1
    assert post.validators[REGISTERED_QUEUED].exit_epoch == F + 3
    assert post.validators[REGISTERED_QUEUED].withdrawable_epoch == F + 3 + 256
    for index in (QUEUED, SLASHED):
        assert index not in izar.get_active_validator_indices(post, F)


def test_exiting_validators_fill_the_free_seats_of_the_upgrade_core():
    """
    The upgrade core takes registered validators with a queued exit when the
    others leave seats free, so it is not empty when all of them are exiting.
    """
    state = chain(unregistered=set())
    for index in range(COUNT):
        state.validators[index].exit_epoch = F + 10
        state.validators[index].withdrawable_epoch = F + 10 + 256

    post = izar.upgrade_to_izar(state)

    core = izar.get_attesting_set(post, F).core
    assert len(core) == min(COUNT, izar.config.CORE_SIZE)


def test_slashings_keep_their_share_of_the_stake():
    """
    A validator slashed before the upgrade pays the same correlation penalty
    whatever share of the stake registered.
    """
    state = chain(unregistered=set(range(COUNT // 4, COUNT)))
    state.slashings[F - 1] = state.validators[SLASHED].effective_balance
    total = heze.get_total_active_balance(state)

    post = izar.upgrade_to_izar(state.copy())

    post_total = izar.get_total_active_balance(post)
    assert post_total == total // 4
    assert post.slashings[F - 1] == state.slashings[F - 1] // 4


def test_builder_payments_are_settled_against_the_stake_that_voted():
    """
    The payments of the last epoch before the upgrade are settled at the
    upgrade. One below the quorum keeps no weight, so that it does not reach
    the smaller quorum of the attesting set later.
    """
    state = chain(unregistered=set(range(COUNT // 4, COUNT)))
    pubkey = heze.BLSPubkey(b"\xb0" * 48)
    state.builders.append(
        heze.Builder(pubkey=pubkey, balance=10**11, withdrawable_epoch=heze.FAR_FUTURE_EPOCH)
    )
    state.builder_pq_registrations.append(
        heze.BuilderPQRegistration(builder_pubkey=pubkey, pq_data=b"\x07" * 40)
    )
    builder_index = len(state.builders) - 1
    quorum = heze.get_builder_payment_quorum_threshold(state)
    for slot, weight in ((0, quorum), (1, quorum - 1)):
        state.builder_pending_payments[slot] = heze.BuilderPendingPayment(
            weight=weight,
            withdrawal=heze.BuilderPendingWithdrawal(amount=slot + 1, builder_index=builder_index),
        )

    post = izar.upgrade_to_izar(state)

    assert quorum - 1 > izar.get_builder_payment_quorum_threshold(post)
    assert [withdrawal.amount for withdrawal in post.builder_pending_withdrawals] == [1]
    assert post.builder_pending_payments[0] == izar.BuilderPendingPayment.empty()
    assert post.builder_pending_payments[1].withdrawal.amount == 2
    assert post.builder_pending_payments[1].weight == 0


def test_fork_choice_counts_registrations_finalized_after_the_justified_block(monkeypatch):
    """
    Until the first Izar justification, fork choice counts the core of the
    chain, including validators whose registrations were finalized only after
    the justified block.
    """
    monkeypatch.setattr(izar, "config", izar.config._replace(IZAR_FORK_EPOCH=izar.Epoch(F)))
    late = set(range(16, COUNT))
    head_state = chain(unregistered=set())
    for registration in head_state.validator_pq_registrations:
        if registration.validator_index in late:
            registration.slot = heze.compute_start_slot_at_epoch(F - 2)
    # The justified block does not know that epoch F - 2 is finalized
    justified_state = head_state.copy()
    justified_state.slot = heze.compute_start_slot_at_epoch(F - 1)
    justified_state.finalized_checkpoint = heze.Checkpoint(epoch=F - 3)
    root = izar.Root(b"\x01" * 32)
    store = SimpleNamespace(
        block_states={root: justified_state},
        checkpoint_states={},
        finalized_checkpoint=head_state.finalized_checkpoint,
    )

    state = izar.get_checkpoint_state(store, izar.Checkpoint(epoch=F - 1, root=root))

    post = izar.upgrade_to_izar(head_state)
    core = izar.get_fork_choice_indices(post)
    assert late <= core
    assert izar.get_fork_choice_indices(state) == core
