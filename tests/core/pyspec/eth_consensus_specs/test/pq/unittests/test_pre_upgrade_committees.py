from eth_consensus_specs.test.context import (
    get_copy_of_spec,
    spec_test,
    with_config_overrides,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store

FORK_EPOCH = 2
# A root that fast confirmation's checks are made to confirm
CONFIRMED = b"\x11" * 32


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


@with_phases([PQ])
@spec_test
@with_config_overrides({"PQ_FORK_EPOCH": FORK_EPOCH})
@with_state
def test_fast_confirmation_confirms_nothing_before_upgrade_justified(spec, phases, state):
    """
    While the justified checkpoint is before the upgrade, fast confirmation
    keeps the finalized block, whatever its checks would confirm; once the
    justified checkpoint reaches the upgrade epoch, it takes what they
    confirm.
    """
    store = get_genesis_forkchoice_store(spec, state)
    fcr_store = spec.get_fast_confirmation_store(store)
    spec = get_copy_of_spec(spec)
    spec.get_latest_confirmed = lambda fcr_store: CONFIRMED
    assert store.justified_checkpoint.epoch < FORK_EPOCH
    spec.on_fast_confirmation(fcr_store)
    assert fcr_store.confirmed_root == store.finalized_checkpoint.root
    justified = spec.Checkpoint(epoch=FORK_EPOCH, root=store.justified_checkpoint.root)
    store.checkpoint_states[justified] = store.checkpoint_states[store.justified_checkpoint]
    store.justified_checkpoint = justified
    spec.on_fast_confirmation(fcr_store)
    assert fcr_store.confirmed_root == CONFIRMED
    yield "post", None
