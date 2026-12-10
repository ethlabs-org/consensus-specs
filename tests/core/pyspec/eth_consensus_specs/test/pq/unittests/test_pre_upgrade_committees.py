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
def test_slot_committee_before_upgrade_is_empty(spec, phases, state):
    """
    Fast confirmation reads the committees of slots before the upgrade, which
    an upgraded state of epoch two before it no longer holds: they are empty,
    without reading any state.
    """
    store = get_genesis_forkchoice_store(spec, state)
    for epoch in (FORK_EPOCH - 2, FORK_EPOCH - 1):
        slot = spec.compute_start_slot_at_epoch(epoch)
        assert spec.get_slot_committee(store, slot) == set()
    yield "post", None


@with_phases([PQ])
@spec_test
@with_config_overrides({"PQ_FORK_EPOCH": FORK_EPOCH})
@with_state
def test_head_before_upgrade_is_weak_without_committees(spec, phases, state):
    """
    A head from two epochs before the upgrade has a block state upgraded at
    the upgrade epoch, which no longer holds the head's epoch: its committees
    are empty, so with no votes the head is weak, without reading them.
    """
    store = get_genesis_forkchoice_store(spec, state)
    head_root = spec.get_head(store).root
    assert spec.compute_epoch_at_slot(store.blocks[head_root].slot) == FORK_EPOCH - 2
    upgraded = state.copy()
    spec.process_slots(upgraded, spec.compute_start_slot_at_epoch(FORK_EPOCH))
    store.block_states[head_root] = upgraded
    assert spec.is_head_weak(store, head_root)
    yield "post", None
