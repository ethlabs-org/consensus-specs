from eth_consensus_specs.test.context import single_phase, spec_test, with_izar_and_later


@with_izar_and_later
@spec_test
@single_phase
def test_pq_registration_cutoff_epoch(spec):
    """
    If a config sets both the cutoff and the upgrade, the cutoff is early enough
    to be final on every branch at the upgrade, and late enough for the state to
    still hold the RANDAO mix of its seed.
    """
    cutoff_epoch = spec.config.PQ_REGISTRATION_CUTOFF_EPOCH
    fork_epoch = spec.config.IZAR_FORK_EPOCH
    if spec.FAR_FUTURE_EPOCH not in (cutoff_epoch, fork_epoch):
        assert cutoff_epoch > spec.config.HEZE_FORK_EPOCH
        assert cutoff_epoch + 5 <= fork_epoch
        assert fork_epoch <= cutoff_epoch + spec.EPOCHS_PER_HISTORICAL_VECTOR - 3
