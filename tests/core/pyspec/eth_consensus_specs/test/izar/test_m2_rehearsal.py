"""
M2 rehearsal on minimal Izar: the chain halts before F, operators export the
upgraded state offline from the same finalized Heze bytes, one XMSS restart
block is built on it, and a fresh fork-choice store anchored at that block
justifies and finalizes on XMSS votes without any Heze object in the store.
"""

from eth_consensus_specs.test.context import (
    spec_test,
    with_custom_state,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import (
    next_epoch_with_attestations,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR, MINIMAL
from eth_consensus_specs.test.helpers.fork_choice import tick_and_add_block
from eth_consensus_specs.test.helpers.fork_transition import (
    _state_transition_and_sign_block_at_slot,
)
from eth_consensus_specs.test.helpers.pq.registrations import register_xmss_pubkeys
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block
from eth_consensus_specs.test.izar.test_v_early import (
    FORK_EPOCH,
    activation_threshold,
    get_izar_spec,
    upgrade,
    v_early_balances,
)


def export_upgraded_state(spec, izar_spec, heze_bytes):
    """One operator's offline export: decode the agreed Heze bytes and upgrade."""
    return upgrade(spec, izar_spec, spec.BeaconState.decode_bytes(heze_bytes))


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=v_early_balances, threshold_fn=activation_threshold)
@spec_test
def test_m2_halt_export_restart(spec, phases, state):
    izar_spec = get_izar_spec(phases)
    registered = range(0, len(state.validators), 2)
    register_xmss_pubkeys(spec, state, registered)

    # The chain halts: the agreed checkpoint is the Heze state as it stands,
    # and no block is produced in epoch F - 1 or later before the restart.
    heze_bytes = state.encode_bytes()

    # Two operators export independently and must agree on the root.
    export_a = export_upgraded_state(spec, izar_spec, heze_bytes)
    export_b = export_upgraded_state(spec, izar_spec, heze_bytes)
    assert export_a.hash_tree_root() == export_b.hash_tree_root()
    assert export_a.slot == izar_spec.compute_start_slot_at_epoch(FORK_EPOCH)

    # The proposer of F signs one restart block with XMSS on the exported
    # state; operators agree on its root as the trusted checkpoint.
    # The restart block sits at F's first slot, on the halted Heze head, so the
    # trusted checkpoint is an epoch-boundary block as checkpoint sync expects.
    restart_state = export_a.copy()
    signed_restart = _state_transition_and_sign_block_at_slot(izar_spec, restart_state)
    assert signed_restart.message.slot == export_a.slot

    # A fresh node starts from the trusted (state, block) pair only.
    store = izar_spec.get_forkchoice_store(restart_state, signed_restart.message)
    anchor_root = signed_restart.message.hash_tree_root()
    assert set(store.blocks) == {anchor_root}

    test_steps = []
    state = restart_state
    for step in range(3):
        fill_prev_epoch = izar_spec.get_previous_epoch(state) >= FORK_EPOCH
        _, signed_blocks, post = next_epoch_with_attestations(
            izar_spec, state, fill_cur_epoch=True, fill_prev_epoch=fill_prev_epoch
        )
        for signed_block in signed_blocks:
            slot_time_ms = izar_spec.compute_time_at_slot_ms(
                store.genesis_time_ms, signed_block.message.slot
            )
            if store.time_ms < slot_time_ms:
                izar_spec.on_tick(store, slot_time_ms)
            izar_spec.on_block(store, signed_block)
            for attestation in signed_block.message.body.attestations:
                izar_spec.on_attestation(store, attestation, is_from_block=True)
        state = post

    head = izar_spec.get_head(store)
    head_root = head.root if hasattr(head, "root") else head
    assert store.block_states[head_root].hash_tree_root() == state.hash_tree_root()
    # The chain state finalizes F at the end of F + 1 and F + 1 at the end of F + 2.
    assert state.finalized_checkpoint.epoch == FORK_EPOCH + 1
    # The store follows it.
    assert store.finalized_checkpoint.epoch >= FORK_EPOCH + 1
