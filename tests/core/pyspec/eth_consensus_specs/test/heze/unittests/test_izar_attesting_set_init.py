"""
The first attesting sets of Izar, checked on Heze states upgraded with the
minimal Izar spec. Izar has no test runner of its own, so these tests generate
no reference vectors.
"""

from eth_consensus_specs.heze import minimal as heze
from eth_consensus_specs.izar import minimal as izar
from eth_consensus_specs.test.helpers.genesis import create_genesis_state

# The last epoch before the upgrade is the last of its registration era, so
# the cutoff is a whole era before the upgrade
F = 2 * izar.config.PQ_REGISTRATION_ERA_EPOCHS
COUNT = 64


def pq_data(index):
    # 40 bytes of key and 40 of VRF root, unique per index
    return (index + 1).to_bytes(2, "little") * 40


def chain(registered, balance=heze.MIN_ACTIVATION_BALANCE):
    """
    A Heze state at the start of epoch F whose ``registered`` validators all
    registered at slot 1, finalized.
    """
    state = create_genesis_state(heze, [balance] * COUNT, heze.MIN_ACTIVATION_BALANCE)
    for index in range(COUNT):
        state.validators[index].withdrawal_credentials = (
            heze.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + bytes([index + 1]) * 20
        )
        if index in registered:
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


def with_core_size(core_size, orbit_size):
    previous = izar.config
    izar.config = previous._replace(
        CORE_SIZE=izar.Uint64(core_size), ORBIT_SIZE=izar.Uint64(orbit_size)
    )
    return previous


def test_first_core_does_not_depend_on_reveals_after_the_cutoff():
    """
    Fork choice reads the first core from the state of the justified
    checkpoint, processed to the upgrade through empty slots, which lacks the
    RANDAO reveals of the blocks after that checkpoint. With every validator
    tied, the first core must be the same whatever those reveals are, and
    still depend on the mix from before the registration cutoff.
    """
    previous = with_core_size(16, 4)
    try:
        state = chain(registered=set(range(COUNT)))
        cutoff_epoch = heze.compute_epoch_at_slot(izar.compute_pq_registration_cutoff_slot(state))
        assert cutoff_epoch == F - izar.config.PQ_REGISTRATION_ERA_EPOCHS
        core = list(izar.get_attesting_set(izar.upgrade_to_izar(state.copy()), F).core)
        assert len(core) == 16

        # Other reveals in every epoch from the cutoff on: the same core
        other = state.copy()
        for epoch in range(cutoff_epoch, F + 1):
            other.randao_mixes[epoch % heze.EPOCHS_PER_HISTORICAL_VECTOR] = heze.Bytes32(
                bytes([epoch]) * 32
            )
        assert list(izar.get_attesting_set(izar.upgrade_to_izar(other), F).core) == core

        # Another mix before the cutoff: another core
        earlier = state.copy()
        earlier.randao_mixes[(cutoff_epoch - 1) % heze.EPOCHS_PER_HISTORICAL_VECTOR] = heze.Bytes32(
            b"\x77" * 32
        )
        assert list(izar.get_attesting_set(izar.upgrade_to_izar(earlier), F).core) != core
    finally:
        izar.config = previous


def test_slashed_balances_are_rescaled_to_the_attesting_set():
    """
    A validator slashed before the upgrade, whose correlation penalty falls
    after it, pays the share of its balance it would have paid without the
    upgrade, although the attesting set holds less stake than all validators.
    """
    previous = with_core_size(16, 4)
    try:
        state = chain(registered=set(range(COUNT)))
        half = heze.EPOCHS_PER_SLASHINGS_VECTOR // 2
        for index in (5, 6):
            state.validators[index].slashed = True
            state.validators[index].exit_epoch = F - 1
            state.validators[index].withdrawable_epoch = F + half
        state.slashings[0] = 2 * heze.MIN_ACTIVATION_BALANCE

        without_upgrade = state.copy()
        heze.process_slashings(without_upgrade)
        expected = state.balances[5] - without_upgrade.balances[5]
        assert expected > 0

        post = izar.upgrade_to_izar(state.copy())
        assert izar.get_total_active_balance(post) < heze.get_total_active_balance(state)
        before = post.balances[5]
        izar.process_slashings(post)
        penalty = before - post.balances[5]
        # Equal up to the rounding of the rescaled balance to whole increments
        increment = izar.EFFECTIVE_BALANCE_INCREMENT
        assert expected - increment <= penalty <= expected
    finally:
        izar.config = previous


def test_upgrade_with_fewer_registered_validators_than_slots_per_epoch():
    """
    With fewer registered validators than slots in an epoch, some slots have no
    committee member. The upgrade and the epochs after it still run, and the
    payload timeliness committee of such a slot is drawn from the attesting set.
    """
    registered = set(range(izar.SLOTS_PER_EPOCH - 3))
    post = izar.upgrade_to_izar(chain(registered))
    attesting_set = izar.get_attesting_set(post, F)
    assert set(attesting_set.core) == registered
    assert len(attesting_set.orbit) == 0
    for offset in range(izar.SLOTS_PER_EPOCH, len(post.ptc_window)):
        assert set(post.ptc_window[offset]) <= registered
    izar.process_slots(post, izar.compute_start_slot_at_epoch(F + 2))
    assert set(izar.get_attesting_set(post, F + 3).core) == registered
