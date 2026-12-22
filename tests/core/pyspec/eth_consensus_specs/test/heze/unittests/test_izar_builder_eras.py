"""
The Izar upgrade reads builder PQ registrations by era, and settles the last
Heze builder payment. Izar has no test runner of its own, so these tests build
Heze states with the minimal Heze spec, upgrade them with the minimal Izar
spec, and generate no reference test vectors.

Minimal preset: eras of 4 epochs. The upgrade is at epoch 10, so the cutoff is
the start of epoch 8, the start of the era of epoch 9.
"""

import pytest

from eth_consensus_specs.heze import minimal as heze
from eth_consensus_specs.izar import minimal as izar
from eth_consensus_specs.test.helpers.genesis import create_genesis_state
from eth_consensus_specs.test.heze.unittests.test_izar_registration_eras import (
    COUNT,
    CUTOFF_EPOCH,
    F,
    register,
)

REGISTERED, UNREGISTERED, LATE = 0, 1, 2
S = heze.SLOTS_PER_EPOCH
VALUE = heze.Gwei(10**9)


def builder_key(key_index):
    return (key_index + 1).to_bytes(2, "little") * 20


def register_builder(state, builder_index, key_index):
    builder = state.builders[builder_index]
    heze.process_builder_pq_registration_request(
        state,
        heze.BuilderPQRegistrationRequest(
            source_address=builder.execution_address,
            builder_pubkey=builder.pubkey,
            pq_data=builder_key(key_index),
        ),
    )


def chain():
    """
    A Heze chain at slot 1 of epoch ``CUTOFF_EPOCH``. Every validator and
    builder ``REGISTERED`` registered at slot 1. Builder ``LATE`` registered in
    epoch ``CUTOFF_EPOCH - 1``, before the cutoff. Builder ``UNREGISTERED``
    never registered.
    """
    state = create_genesis_state(
        heze, [heze.MIN_ACTIVATION_BALANCE] * COUNT, heze.MIN_ACTIVATION_BALANCE
    )
    for index in range(COUNT):
        state.validators[index].withdrawal_credentials = (
            heze.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + bytes([index + 1]) * 20
        )
    heze.process_slots(state, 1)
    for index in range(COUNT):
        register(state, index, index)
    register_builder(state, REGISTERED, REGISTERED)
    heze.process_slots(state, heze.compute_start_slot_at_epoch(CUTOFF_EPOCH - 1) + 1)
    register_builder(state, LATE, LATE)
    heze.process_slots(state, heze.compute_start_slot_at_epoch(CUTOFF_EPOCH) + 1)
    return state


def upgrade(state, finalized_epoch):
    pre = state.copy()
    heze.process_slots(pre, heze.compute_start_slot_at_epoch(F))
    pre.finalized_checkpoint = heze.Checkpoint(epoch=finalized_epoch, root=heze.Root())
    return izar.upgrade_to_izar(pre)


def test_builder_write_after_the_cutoff_does_not_change_its_key():
    """
    On branch A only, builder ``REGISTERED`` registers a new key after the
    cutoff. Both branches give it its pre-cutoff key.
    """
    a = chain()
    b = a.copy()
    register_builder(a, REGISTERED, 100)
    assert len(a.builder_pq_registrations) == len(b.builder_pq_registrations) + 1

    post_a = upgrade(a, CUTOFF_EPOCH)
    post_b = upgrade(b, CUTOFF_EPOCH)

    assert post_a.builders[REGISTERED].pubkey == builder_key(REGISTERED)
    assert post_a.builders == post_b.builders


def test_builder_unfinalized_registration_not_used():
    """
    Finality lags the cutoff: builder ``LATE``'s registration is not finalized,
    so it gets the derived key and is exited, as an unregistered builder is.
    With finality, it gets its registered key.
    """
    state = chain()

    lagging = upgrade(state, CUTOFF_EPOCH - 2)
    finalized = upgrade(state, CUTOFF_EPOCH)

    builder = lagging.builders[LATE]
    assert builder.pubkey == izar.compute_legacy_xmss_pubkey(state.builders[LATE].pubkey)
    assert builder.withdrawable_epoch == F
    assert finalized.builders[LATE].pubkey == builder_key(LATE)
    assert finalized.builders[LATE].withdrawable_epoch == izar.FAR_FUTURE_EPOCH


def test_builder_exit_after_the_cutoff_on_one_branch():
    """
    Both branches finalized the cutoff epoch with the same registrations. On
    branch A only, builder ``REGISTERED`` initiates an exit after the cutoff. It
    gets the derived key on A, which nobody can sign with, and on B the
    registration selected for it there, so its keys differ. Had neither branch
    exited it, both would assign it the same key.
    """
    a = chain()
    b = a.copy()
    heze.initiate_builder_exit(a, REGISTERED)

    post_a = upgrade(a, CUTOFF_EPOCH)
    post_b = upgrade(b, CUTOFF_EPOCH)

    derived = izar.compute_legacy_xmss_pubkey(a.builders[REGISTERED].pubkey)
    assert post_a.builders[REGISTERED].pubkey == derived
    assert post_b.builders[REGISTERED].pubkey == builder_key(REGISTERED)


def last_heze_bid(builder_index, reached_quorum):
    """
    A chain upgraded at epoch ``F`` whose last Heze block, at the last slot of
    epoch ``F - 1``, carries a bid of ``VALUE`` from ``builder_index``. Its
    pending payment has zero weight, as on any chain, since no later Heze block
    includes the attestations of its slot. With ``reached_quorum``, the state is
    constructed with the weight at the quorum instead, which no chain reaches.
    """
    state = chain()
    slot = heze.compute_start_slot_at_epoch(F) - 1
    heze.process_slots(state, slot)
    builder = state.builders[builder_index]
    state.latest_block_header.slot = slot
    state.latest_execution_payload_bid = heze.ExecutionPayloadBid(
        slot=slot,
        builder_index=builder_index,
        value=VALUE,
        fee_recipient=builder.execution_address,
    )
    quorum = heze.get_builder_payment_quorum_threshold(state)
    state.builder_pending_payments[S + slot % S] = heze.BuilderPendingPayment(
        weight=quorum if reached_quorum else 0,
        withdrawal=heze.BuilderPendingWithdrawal(
            fee_recipient=builder.execution_address,
            amount=VALUE,
            builder_index=builder_index,
        ),
    )
    return upgrade(state, CUTOFF_EPOCH)


def payments(state, builder_index):
    return sum(
        1
        for withdrawal in state.builder_pending_withdrawals
        if withdrawal.builder_index == builder_index and withdrawal.amount == VALUE
    )


def run_child(state, path):
    """
    Process the first Izar child of the last Heze block. ``next_epoch``: a
    child in epoch ``F`` on the full parent, then the boundary into ``F + 1``.
    ``skipped_epoch``: epoch ``F`` is empty, then a child in ``F + 1`` on the
    full parent. ``empty_parent``: the parent's payload is never applied.
    """
    if path == "next_epoch":
        izar.apply_parent_execution_payload(state, izar.ExecutionRequests())
        izar.process_slots(state, izar.compute_start_slot_at_epoch(F + 1))
    elif path == "skipped_epoch":
        izar.process_slots(state, izar.compute_start_slot_at_epoch(F + 1))
        izar.apply_parent_execution_payload(state, izar.ExecutionRequests())
    else:
        izar.process_slots(state, izar.compute_start_slot_at_epoch(F + 1))


PATHS = ["next_epoch", "skipped_epoch", "empty_parent"]


def known_skipped_epoch_payment(reason):
    """
    The paths, with the skipped-epoch path expected to fail for ``reason``.
    The older-parent fallback in ``apply_parent_execution_payload`` appends the
    parent's bid without checking whether its pending payment was already paid
    or cleared.
    """
    return [
        pytest.param(path, marks=pytest.mark.xfail(strict=True, reason=reason))
        if path == "skipped_epoch"
        else path
        for path in PATHS
    ]


@pytest.mark.parametrize("path", PATHS)
def test_registered_builder_bid_paid_once_if_delivered(path):
    """
    A registered builder's last Heze bid, with zero weight, is paid once when a
    child builds on the full parent, in the next epoch or after a skipped one,
    and not at all when the parent is empty.
    """
    state = last_heze_bid(REGISTERED, reached_quorum=False)
    assert payments(state, REGISTERED) == 0
    run_child(state, path)
    assert payments(state, REGISTERED) == (0 if path == "empty_parent" else 1)


@pytest.mark.parametrize(
    "path",
    known_skipped_epoch_payment(
        "constructed state: the upgrade pays the bid at quorum and the older-parent fallback again"
    ),
)
def test_unregistered_builder_bid_at_quorum_paid_once(path):
    """
    Constructed state: an unregistered builder's last Heze bid that reached the
    quorum is paid at the upgrade, and a child on the full parent in the next
    epoch settles the cleared entry without paying again.
    """
    state = last_heze_bid(UNREGISTERED, reached_quorum=True)
    assert payments(state, UNREGISTERED) == 1
    run_child(state, path)
    assert payments(state, UNREGISTERED) == 1


@pytest.mark.parametrize(
    "path",
    known_skipped_epoch_payment("the upgrade clears the bid and the older-parent fallback pays it"),
)
def test_unregistered_builder_bid_not_paid(path):
    """
    An unregistered builder's last Heze bid, with zero weight, is cleared at the
    upgrade without a withdrawal. A child on the full parent in the next epoch
    settles the empty entry and pays nothing. After a skipped epoch, the
    older-parent fallback pays the bid, on a reachable chain.
    """
    state = last_heze_bid(UNREGISTERED, reached_quorum=False)
    assert payments(state, UNREGISTERED) == 0
    run_child(state, path)
    assert payments(state, UNREGISTERED) == 0


@pytest.mark.parametrize(
    "path",
    known_skipped_epoch_payment(
        "constructed state: the quorum pays at eviction and the older-parent fallback again"
    ),
)
def test_registered_builder_bid_at_quorum_paid_once(path):
    """
    Constructed state: a registered builder's last Heze bid that reached the
    quorum is paid once, by the child on the full parent or by the quorum at
    the epoch boundary.
    """
    state = last_heze_bid(REGISTERED, reached_quorum=True)
    assert payments(state, REGISTERED) == 0
    run_child(state, path)
    assert payments(state, REGISTERED) == 1
