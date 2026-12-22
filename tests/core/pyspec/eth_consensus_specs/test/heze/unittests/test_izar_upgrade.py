"""
The Izar upgrade, checked on Heze states upgraded with the minimal Izar spec.
Izar has no test runner of its own, so these tests generate no reference
vectors.
"""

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
