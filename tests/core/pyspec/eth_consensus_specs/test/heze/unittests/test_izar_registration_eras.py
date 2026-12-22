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
from eth_consensus_specs.test.helpers.deposits import prepare_pending_deposit
from eth_consensus_specs.test.helpers.genesis import create_genesis_state
from eth_consensus_specs.utils import bls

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


def upgrade(state, finalized_epoch):
    pre = state.copy()
    heze.process_slots(pre, heze.compute_start_slot_at_epoch(F))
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


def test_registration_of_a_derived_key_not_filtered():
    """
    The spec assumes that the registration contract's proof of possession keeps
    keys derived from BLS public keys out of the registry. The upgrade does not
    filter them. This test builds a state that violates the assumption: V's
    registration names the key derived from another validator's BLS key, and V
    gets that key.
    """
    state = registered_chain()
    derived = izar.compute_legacy_xmss_pubkey(state.validators[V + 1].pubkey)
    for registration in state.validator_pq_registrations:
        if registration.validator_index == V:
            registration.pq_data = heze.Bytes80(bytes(derived) + bytes(40))

    post = upgrade(state, CUTOFF_EPOCH)

    assert post.validators[V].pubkey == derived


def pending_bls_deposit_registries(signed):
    """
    The same finalized deposit for a new BLS key, processed by Heze before the
    upgrade on one branch and by Izar after it on the other. Return the keys of
    the validators it creates on each.
    """
    state = registered_chain()
    previous = bls.bls_active
    bls.bls_active = True
    try:
        deposit = prepare_pending_deposit(
            heze,
            COUNT,
            heze.MIN_ACTIVATION_BALANCE,
            withdrawal_credentials=heze.ETH1_ADDRESS_WITHDRAWAL_PREFIX
            + b"\x00" * 11
            + b"\x11" * 20,
            signed=signed,
            slot=heze.compute_start_slot_at_epoch(CUTOFF_EPOCH),
        )
        by_heze, by_izar = state.copy(), state.copy()
        heze.apply_pending_deposit(by_heze, deposit)
        by_izar.pending_deposits.append(deposit)
        post_heze = upgrade(by_heze, CUTOFF_EPOCH)
        post_izar = upgrade(by_izar, CUTOFF_EPOCH)
        izar.process_pending_deposits(post_izar)
    finally:
        bls.bls_active = previous
    return (
        [bytes(v.pubkey) for v in post_heze.validators[COUNT:]],
        [bytes(v.pubkey) for v in post_izar.validators[COUNT:]],
    )


def test_pending_bls_deposit_same_registry_on_both_paths():
    """
    A BLS-named deposit pending at the upgrade creates the same validator, with
    the key derived from the BLS key alone, whether Heze or Izar processes it.
    """
    by_heze, by_izar = pending_bls_deposit_registries(signed=True)
    assert len(by_heze) == 1
    assert by_heze == by_izar


def test_pending_bls_deposit_without_proof_of_possession_creates_nothing():
    """
    Without a valid proof of possession, the deposit creates no validator on
    either path, as in Heze.
    """
    assert pending_bls_deposit_registries(signed=False) == ([], [])


def consolidate(state, index, target):
    validator = state.validators[index]
    heze.process_validator_pq_registration_request(
        state,
        heze.ValidatorPQRegistrationRequest(
            source_address=validator.withdrawal_credentials[12:],
            validator_pubkey=validator.pubkey,
            pq_data=b"\x00" * 32 + state.validators[target].pubkey,
            sweep_threshold=0,
        ),
    )


def test_exiting_consolidation_source_keeps_its_balance():
    """
    V registers a consolidation into a target, then initiates an exit. V's
    registration is kept, but V is not consolidated at the upgrade: an exiting
    validator's stake must not return to the active set through its target. A
    consolidation source that is not exiting moves its balance as usual.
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
        register(state, index, index, sweep_threshold=2048 if index in (10, 11) else 32)
    heze.process_slots(state, heze.compute_start_slot_at_epoch(2))
    consolidate(state, V, 10)
    consolidate(state, V + 1, 11)
    heze.initiate_validator_exit(state, V)
    heze.process_slots(state, heze.compute_start_slot_at_epoch(CUTOFF_EPOCH) + 1)

    post = upgrade(state, CUTOFF_EPOCH)

    pre = state.copy()
    heze.process_slots(pre, heze.compute_start_slot_at_epoch(F))
    assert post.balances[V] == pre.balances[V] > 0
    assert post.balances[10] == pre.balances[10]
    assert post.balances[V + 1] == 0
    assert post.balances[11] == pre.balances[11] + pre.balances[V + 1]


def test_slashed_orbit_validator_flag_penalty_not_multiplied():
    """
    A slashed validator pays the flag penalty every epoch, in the orbit or not.
    Drawing it into the orbit does not multiply that penalty, while an unslashed
    orbit validator's penalty is multiplied by the orbit's scale.
    """
    post = upgrade(registered_chain(), CUTOFF_EPOCH)
    previous_epoch = izar.get_previous_epoch(post)
    drawn, undrawn, unslashed = 20, 21, 22
    for index in (drawn, undrawn):
        post.validators[index].slashed = True
    post.attesting_sets[previous_epoch % izar.ATTESTING_SET_EPOCHS] = izar.AttestingSet(
        epoch=previous_epoch,
        core=izar.AttestingSetIndices(data=list(range(16))),
        orbit=izar.AttestingSetIndices(data=[drawn, unslashed]),
        orbit_candidate_count=izar.Uint64(20),
    )
    unscaled = (
        izar.get_base_reward(post, undrawn)
        * izar.PARTICIPATION_FLAG_WEIGHTS_IZAR[izar.TIMELY_TARGET_FLAG_INDEX]
        // izar.WEIGHT_DENOMINATOR
    )

    _, penalties = izar.get_flag_index_deltas(post, izar.TIMELY_TARGET_FLAG_INDEX)

    assert penalties[undrawn] == unscaled > 0
    assert penalties[drawn] == penalties[undrawn]
    assert penalties[unslashed] == unscaled * 20 // 2
