"""
PQ tests whose vectors are those of a single Izar upgrade.

The PQ feature is specified on top of Izar and upgrades at the same epoch, while
clients implement both as one Izar fork. The two agree on everything but the
fork versions: the two-step upgrade leaves the Izar version as the previous one.
Under the config here, Izar has Heze's version and PQ has Izar's, so the states,
signatures and roots are those of the single upgrade.
"""

from eth_consensus_specs.test.context import (
    fork_epochs_at_genesis,
    get_copy_of_spec,
    single_phase,
    spec_test,
    spec_with_config_overrides,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import HEZE


def get_izar_overrides(spec, fork_epoch):
    """
    Config overrides that make the PQ spec ``spec`` a single Izar upgrade from
    Heze at ``fork_epoch``.
    """
    return {
        **fork_epochs_at_genesis(HEZE),
        "IZAR_FORK_EPOCH": fork_epoch,
        "PQ_FORK_EPOCH": fork_epoch,
        "IZAR_FORK_VERSION": spec.config.HEZE_FORK_VERSION,
        "PQ_FORK_VERSION": spec.config.IZAR_FORK_VERSION,
    }


def get_emitted_izar_config(config):
    """
    The config to emit for a client with a single Izar fork, from the ``config``
    made with ``get_izar_overrides``.
    """
    emitted = {
        name.removesuffix("_PQ") + "_IZAR" if name.endswith("_PQ") else name: value
        for name, value in config.items()
        if name not in ("PQ_FORK_VERSION", "PQ_FORK_EPOCH")
    }
    emitted["IZAR_FORK_VERSION"] = config["PQ_FORK_VERSION"]
    return emitted


def get_izar_transition_specs(spec, post_spec, fork_epoch):
    """
    Copies of the Heze ``spec`` and the PQ ``post_spec`` with a single Izar
    upgrade at ``fork_epoch``, and the config to emit.
    """
    overrides = get_izar_overrides(post_spec, fork_epoch)
    spec, _ = spec_with_config_overrides(get_copy_of_spec(spec), overrides)
    post_spec, config = spec_with_config_overrides(get_copy_of_spec(post_spec), overrides)
    return spec, post_spec, get_emitted_izar_config(config)


def spec_izar_state_test(fn):
    """
    As ``spec_state_test``, for a PQ test whose state is that of a chain with a
    single Izar fork at genesis.
    """

    def wrapper(*args, spec, **kw):
        overrides = get_izar_overrides(spec, spec.GENESIS_EPOCH)
        spec, config = spec_with_config_overrides(get_copy_of_spec(spec), overrides)
        yield "config", "cfg", get_emitted_izar_config(config)
        yield from with_state(single_phase(fn))(*args, spec=spec, **kw)

    return spec_test(wrapper)
