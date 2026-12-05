from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import next_epoch_with_attestations
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.state import next_epoch_via_block


def run_finality_across_rotation(spec, state, *, fill_cur_epoch, fill_prev_epoch):
    """
    Attest with every seat for a whole rotation period, shortened to six
    epochs, and a few epochs more, and check that the chain keeps finalizing
    while every seat changes hands.
    """
    next_epoch_via_block(spec, state)
    genesis_signers = set(spec.get_signer_indices(state, spec.get_current_epoch(state)))
    yield "pre", state
    blocks = []
    for _ in range(spec.config.SEAT_ROTATION_PERIOD + 3):
        _, new_blocks, state = next_epoch_with_attestations(
            spec, state, fill_cur_epoch, fill_prev_epoch
        )
        blocks += new_blocks
        current_epoch = spec.get_current_epoch(state)
        # Votes included only in the next epoch finalize four epochs back
        if current_epoch >= 5:
            assert state.finalized_checkpoint.epoch + 4 >= current_epoch
    yield "blocks", blocks
    yield "post", state

    current_epoch = spec.get_current_epoch(state)
    # Every seat was re-drawn, and the signers changed
    assert all(seat.start_epoch > 0 for seat in state.seats)
    assert set(spec.get_signer_indices(state, current_epoch)) != genesis_signers
    assert state.current_justified_checkpoint.epoch + 2 >= current_epoch


@with_phases([PQ])
@with_presets([MINIMAL], reason="too slow")
@spec_configured_state_test({"SEAT_ROTATION_PERIOD": 6})
def test_finality_across_rotation(spec, state):
    yield from run_finality_across_rotation(spec, state, fill_cur_epoch=True, fill_prev_epoch=True)


@with_phases([PQ])
@with_presets([MINIMAL], reason="too slow")
@spec_configured_state_test({"SEAT_ROTATION_PERIOD": 6})
def test_finality_across_rotation_late_votes(spec, state):
    """
    Every vote is included in the epoch after its own, so every vote crosses
    an epoch boundary at which a rotation step may take effect.
    """
    yield from run_finality_across_rotation(spec, state, fill_cur_epoch=False, fill_prev_epoch=True)
