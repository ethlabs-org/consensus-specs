"""
The Izar upgrade reads PQ registrations by era. Izar has no test runner of its
own, so these tests build Heze states with the minimal Heze spec, upgrade them
with the minimal Izar spec, and check the upgraded keys. They generate no
reference test vectors.

Minimal preset: eras of 4 epochs. The upgrade is at epoch 10, so the cutoff is
the start of epoch 8 (slot 64), the start of the era of epoch 9.
"""

from eth_consensus_specs.heze import minimal as heze
from eth_consensus_specs.izar import minimal as izar
from eth_consensus_specs.test.helpers.genesis import create_genesis_state

F = 10
CUTOFF_EPOCH = 8
V = 3
COUNT = 64


def pq_data(key_index):
    # 40 bytes of key and 40 of VRF root, unique per key index
    return (key_index + 1).to_bytes(2, "little") * 40


def key(key_index):
    return pq_data(key_index)[:40]


def register(state, index, key_index, sweep_threshold=32):
    validator = state.validators[index]
    heze.process_validator_pq_registration_request(
        state,
        heze.ValidatorPQRegistrationRequest(
            source_address=validator.withdrawal_credentials[12:],
            validator_pubkey=validator.pubkey,
            pq_data=pq_data(key_index),
            sweep_threshold=sweep_threshold,
        ),
    )


def registered_chain():
    """
    A Heze chain at slot 1 of epoch ``CUTOFF_EPOCH`` on which every validator
    registered its own key at slot 1.
    """
    assert heze.config.PQ_REGISTRATION_ERA_EPOCHS == 4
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
    heze.process_slots(state, heze.compute_start_slot_at_epoch(CUTOFF_EPOCH) + 1)
    return state


def upgrade(state, finalized_epoch, exact_balances=()):
    """
    Upgrade a copy of ``state`` at epoch ``F`` with ``finalized_epoch``
    finalized. The validators in ``exact_balances`` hold exactly
    ``MIN_ACTIVATION_BALANCE`` at the upgrade, whatever rewards they earned.
    """
    pre = state.copy()
    heze.process_slots(pre, heze.compute_start_slot_at_epoch(F))
    for index in exact_balances:
        pre.balances[index] = heze.MIN_ACTIVATION_BALANCE
    pre.finalized_checkpoint = heze.Checkpoint(epoch=finalized_epoch, root=heze.Root())
    return izar.upgrade_to_izar(pre)


def test_writes_after_the_cutoff_do_not_change_keys():
    """
    Two branches that both finalized the cutoff epoch. On branch A only, V
    corrects its key and another validator changes its sweep threshold, after
    the cutoff. Both upgraded states give every validator the same key, V its
    pre-cutoff key, and the same thresholds.
    """
    a = registered_chain()
    b = a.copy()
    register(a, V, COUNT)
    register(a, V + 1, V + 1, sweep_threshold=64)

    post_a = upgrade(a, CUTOFF_EPOCH)
    post_b = upgrade(b, CUTOFF_EPOCH)

    assert post_a.validators[V].pubkey == key(V)
    assert post_a.validators == post_b.validators


def test_correction_in_an_earlier_era_counts():
    """
    A correction written before the cutoff, in an earlier era, replaces the
    earlier key once finalized.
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
    heze.process_slots(state, heze.compute_start_slot_at_epoch(CUTOFF_EPOCH - 3))
    register(state, V, COUNT)
    heze.process_slots(state, heze.compute_start_slot_at_epoch(CUTOFF_EPOCH) + 1)

    post = upgrade(state, CUTOFF_EPOCH)

    assert post.validators[V].pubkey == key(COUNT)


def test_unfinalized_record_before_the_cutoff_not_counted():
    """
    Finality lags the cutoff: V's correction before the cutoff is not finalized
    at the upgrade, so V gets the derived key and exits at the upgrade. The
    record is not replaced by its finalized predecessor.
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
    heze.process_slots(state, heze.compute_start_slot_at_epoch(CUTOFF_EPOCH - 1) + 1)
    register(state, V, COUNT)
    heze.process_slots(state, heze.compute_start_slot_at_epoch(CUTOFF_EPOCH) + 1)

    post = upgrade(state, CUTOFF_EPOCH - 2)

    validator = post.validators[V]
    assert validator.pubkey == izar.compute_legacy_xmss_pubkey(state.validators[V].pubkey)
    assert validator.exit_epoch == F


def test_late_exit_on_one_branch_keeps_the_key():
    """
    V starts an exit after the cutoff on branch A only. V keeps its key on both
    branches, and on A it keeps its duties until its scheduled exit epoch, with
    its normal withdrawable epoch.
    """
    a = registered_chain()
    b = a.copy()
    heze.initiate_validator_exit(a, V)
    exit_epoch = a.validators[V].exit_epoch
    assert exit_epoch > F

    post_a = upgrade(a, CUTOFF_EPOCH)
    post_b = upgrade(b, CUTOFF_EPOCH)

    assert post_a.validators[V].pubkey == post_b.validators[V].pubkey == key(V)
    assert post_a.validators[V].exit_epoch == exit_epoch
    assert post_a.validators[V].withdrawable_epoch == a.validators[V].withdrawable_epoch
    assert izar.is_active_validator(post_a.validators[V], F)
    assert post_b.validators[V].exit_epoch == izar.FAR_FUTURE_EPOCH


def consolidate(state, index, target_index):
    validator = state.validators[index]
    heze.process_validator_pq_registration_request(
        state,
        heze.ValidatorPQRegistrationRequest(
            source_address=validator.withdrawal_credentials[12:],
            validator_pubkey=validator.pubkey,
            pq_data=b"\x00" * 32 + state.validators[target_index].pubkey,
            sweep_threshold=0,
        ),
    )


def test_selected_consolidation_replaces_an_older_self_registration():
    """
    V registered its own key in era 0, then a consolidation into T in era 1,
    before the cutoff. V still holds both records. The upgrade selects only
    the consolidation, for the keys and for the consolidations alike: V gets the
    derived key and exits, and its balance moves to T. V never keeps its old key
    while also acting as a consolidation source.
    """
    T = V + 1
    state = create_genesis_state(
        heze, [heze.MIN_ACTIVATION_BALANCE] * COUNT, heze.MIN_ACTIVATION_BALANCE
    )
    for index in range(COUNT):
        state.validators[index].withdrawal_credentials = (
            heze.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + bytes([index + 1]) * 20
        )
    heze.process_slots(state, 1)
    for index in range(COUNT):
        register(state, index, index, sweep_threshold=64 if index == T else 32)
    heze.process_slots(state, heze.compute_start_slot_at_epoch(CUTOFF_EPOCH - 3))
    consolidate(state, V, T)
    assert [r.validator_index for r in state.validator_pq_registrations].count(V) == 2
    heze.process_slots(state, heze.compute_start_slot_at_epoch(CUTOFF_EPOCH) + 1)

    post = upgrade(state, CUTOFF_EPOCH, exact_balances=(V, T))

    validator = post.validators[V]
    assert validator.pubkey == izar.compute_legacy_xmss_pubkey(state.validators[V].pubkey)
    assert validator.exit_epoch == F
    assert post.balances[V] == 0
    assert post.balances[T] == 2 * heze.MIN_ACTIVATION_BALANCE


def test_consolidation_after_the_cutoff_is_not_used():
    """
    On branch A only, V consolidates into T after the cutoff. Both branches
    select V's own registration, so V keeps its key and balance and is not a
    consolidation source on either.
    """
    T = V + 1
    a = registered_chain()
    b = a.copy()
    consolidate(a, V, T)
    assert [r.validator_index for r in a.validator_pq_registrations].count(V) == 2

    post_a = upgrade(a, CUTOFF_EPOCH)
    post_b = upgrade(b, CUTOFF_EPOCH)

    assert post_a.validators[V].pubkey == key(V)
    assert post_a.validators == post_b.validators
    assert post_a.balances == post_b.balances


def test_selected_consolidations_in_list_order():
    """
    Two sources consolidate into one target with room for one, in an earlier
    era. The source whose selected record comes first in the registration list
    moves its balance; the other keeps it.
    """
    T = V + 2
    state = create_genesis_state(
        heze, [heze.MIN_ACTIVATION_BALANCE] * COUNT, heze.MIN_ACTIVATION_BALANCE
    )
    for index in range(COUNT):
        state.validators[index].withdrawal_credentials = (
            heze.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + bytes([index + 1]) * 20
        )
    heze.process_slots(state, 1)
    for index in range(COUNT):
        register(state, index, index, sweep_threshold=64 if index == T else 32)
    heze.process_slots(state, heze.compute_start_slot_at_epoch(CUTOFF_EPOCH - 3))
    # V + 1 first, then V: each appends a second record after all of era 0
    consolidate(state, V + 1, T)
    consolidate(state, V, T)
    heze.process_slots(state, heze.compute_start_slot_at_epoch(CUTOFF_EPOCH) + 1)

    post = upgrade(state, CUTOFF_EPOCH, exact_balances=(V, V + 1, T))

    assert post.balances[V + 1] == 0
    assert post.balances[V] == heze.MIN_ACTIVATION_BALANCE
    assert post.balances[T] == 2 * heze.MIN_ACTIVATION_BALANCE
