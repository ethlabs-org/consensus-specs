from eth_consensus_specs.test.context import spec_configured_state_test, with_izar_and_later
from eth_consensus_specs.test.helpers.attester_slashings import get_valid_attester_slashing
from eth_consensus_specs.test.helpers.block import build_empty_block
from eth_consensus_specs.test.helpers.fork_choice import (
    setup_one_block_store,
    tick_and_add_block,
    tick_store_to_slot,
)
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block


@with_izar_and_later
@spec_configured_state_test(
    {"ATTESTER_SLASHINGS_DISABLED_EPOCH": 0, "ATTESTER_SLASHINGS_ENABLED_EPOCH": 1},
    activate_at_genesis=True,
)
def test_on_block_attester_slashing_when_enabled_again(spec, state):
    """
    Test that once the store reaches ``ATTESTER_SLASHINGS_ENABLED_EPOCH``,
    on_block accepts a block with an attester slashing from that epoch, and
    still rejects one from the epoch before.
    """
    store, _, block_state, _, test_steps = yield from setup_one_block_store(spec, state)
    attester_slashing = get_valid_attester_slashing(spec, block_state, signed_1=True, signed_2=True)
    enabled_slot = spec.compute_start_slot_at_epoch(spec.Epoch(1))
    tick_store_to_slot(spec, store, enabled_slot, test_steps)

    for slot, valid in ((enabled_slot - 1, False), (enabled_slot, True)):
        child = build_empty_block(spec, block_state, slot=slot)
        child.body.attester_slashings = spec.AttesterSlashings(data=[attester_slashing])
        signed_child = state_transition_and_sign_block(spec, block_state.copy(), child)
        yield from tick_and_add_block(spec, store, signed_child, test_steps, valid=valid)
    assert store.equivocating_indices == set(attester_slashing.attestation_1.attesting_indices)
    yield "steps", test_steps
