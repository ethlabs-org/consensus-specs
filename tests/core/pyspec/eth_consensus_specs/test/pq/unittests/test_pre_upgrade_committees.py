from eth_consensus_specs.test.context import (
    spec_test,
    with_config_overrides,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store

FORK_EPOCH = 2


@with_phases([PQ])
@spec_test
@with_config_overrides({"PQ_FORK_EPOCH": FORK_EPOCH})
@with_state
def test_head_before_upgrade_is_weak_without_committees(spec, phases, state):
    """
    No validator attests before the upgrade, so the committees of a head from
    two epochs before it are not read: with no votes the head is weak, even
    from a block state processed to the upgrade epoch, which no longer holds
    the head's epoch.
    """
    store = get_genesis_forkchoice_store(spec, state)
    head_root = spec.get_head(store).root
    assert spec.compute_epoch_at_slot(store.blocks[head_root].slot) == FORK_EPOCH - 2
    upgraded = state.copy()
    spec.process_slots(upgraded, spec.compute_start_slot_at_epoch(FORK_EPOCH))
    store.block_states[head_root] = upgraded
    assert spec.is_head_weak(store, head_root)
    yield "post", None
