from importlib import import_module

from eth_consensus_specs.test import context

MIN_PQ_REGISTRATION_SNAPSHOT_AGE = 1024


def test_pq_registration_snapshot_age():
    # Izar is not yet in the shared test phase list.
    spec = import_module(f"eth_consensus_specs.izar.{context.DEFAULT_TEST_PRESET}")
    config = spec.config
    period = config.EPOCHS_PER_PQ_REGISTRATION_SNAPSHOT
    assert period > MIN_PQ_REGISTRATION_SNAPSHOT_AGE

    if config.IZAR_FORK_EPOCH == spec.FAR_FUTURE_EPOCH:
        return

    snapshot_age = config.IZAR_FORK_EPOCH % period
    snapshot_epoch = config.IZAR_FORK_EPOCH - snapshot_age

    # Heze must process the epoch transition that takes the snapshot.
    assert snapshot_epoch > config.HEZE_FORK_EPOCH
    assert snapshot_age >= MIN_PQ_REGISTRATION_SNAPSHOT_AGE
