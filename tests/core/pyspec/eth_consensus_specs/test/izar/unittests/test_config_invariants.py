from importlib import import_module

from eth_consensus_specs.test import context

# A day, less a few epochs
MIN_PQ_REGISTRATION_LOOKBACK = 220


def test_pq_registration_lookback():
    # Izar is not yet in the shared test phase list.
    spec = import_module(f"eth_consensus_specs.izar.{context.DEFAULT_TEST_PRESET}")
    config = spec.config
    period = config.EPOCHS_PER_PQ_REGISTRATION_PERIOD
    assert period > MIN_PQ_REGISTRATION_LOOKBACK

    if config.IZAR_FORK_EPOCH == spec.FAR_FUTURE_EPOCH:
        return

    lookback = (config.IZAR_FORK_EPOCH - 1) % period

    # Registrations count only if Heze wrote them before the period started.
    assert config.IZAR_FORK_EPOCH - lookback > config.HEZE_FORK_EPOCH
    assert lookback >= MIN_PQ_REGISTRATION_LOOKBACK
