"""
V-early fork choice across the upgrade: until a checkpoint after the upgrade
is justified, the proposer boost is a fraction of the live stake, not of the
Heze stake that still counts the frozen validators.
"""

from eth_consensus_specs.test.context import (
    spec_test,
    with_custom_state,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import get_valid_attestation
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR, MINIMAL
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store_and_block
from eth_consensus_specs.test.helpers.fork_transition import (
    _state_transition_and_sign_block_at_slot,
)
from eth_consensus_specs.test.helpers.pq.fork import enable_cross_fork_dispatch
from eth_consensus_specs.test.helpers.pq.registrations import register_xmss_pubkeys
from eth_consensus_specs.test.izar.test_v_early import (
    activation_threshold,
    FORK_EPOCH,
    get_izar_spec,
    v_early_balances,
)


def setup_v_early_store(spec, phases, state, **overrides):
    """
    Register the even validators, start a Heze store from genesis in Izar's
    store type, and give the Izar spec, with the config ``overrides``, dispatch
    across the upgrade. Return the Izar spec, the store, the genesis block root
    and the live validators.
    """
    izar_spec = get_izar_spec(phases, **overrides)
    enable_cross_fork_dispatch(
        spec,
        izar_spec,
        upgrade=lambda post_spec, pre: post_spec.upgrade_to_izar(pre),
        fork_epoch=FORK_EPOCH,
    )
    live = set(range(0, len(state.validators), 2))
    register_xmss_pubkeys(spec, state, live)
    heze_store, genesis_block = get_genesis_forkchoice_store_and_block(spec, state)
    fields = {name: getattr(heze_store, name) for name in heze_store.__dataclass_fields__}
    store = izar_spec.Store(**fields)
    return izar_spec, store, spec.hash_tree_root(genesis_block), live


def block_at(spec, izar_spec, state, slot):
    """
    Sign an Izar block at ``slot`` on the genesis block, with empty slots and
    the upgrade before it. Return the block and its post-state.
    """
    chain_state = state.copy()
    spec.process_slots(chain_state, izar_spec.compute_start_slot_at_epoch(FORK_EPOCH))
    chain_state = izar_spec.upgrade_to_izar(chain_state)
    if chain_state.slot < slot:
        izar_spec.process_slots(chain_state, slot)
    signed = _state_transition_and_sign_block_at_slot(izar_spec, chain_state)
    return signed, chain_state


def tick_to(izar_spec, store, slot):
    izar_spec.on_tick(store, izar_spec.compute_time_at_slot_ms(store.genesis_time_ms, slot))


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=v_early_balances, threshold_fn=activation_threshold)
@spec_test
def test_proposer_boost_is_a_fraction_of_live_stake(spec, phases, state):
    """
    In the upgrade epoch the justified checkpoint is still the Heze genesis.
    Its Heze state counts the frozen validators, whose stake is 32 times the
    live stake here, so 40% of a slot's share of it exceeds the stake of every
    live validator. A boosted sibling block at F + 1 would then outweigh the
    votes of the live committee of F for the block at F. With the boost read
    from the justified state advanced across the upgrade, it is 40% of a
    slot's share of the live stake, and the block with the votes stays head.
    """
    izar_spec, store, genesis_root, live = setup_v_early_store(spec, phases, state)
    fork_slot = izar_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    boost_percent = izar_spec.config.PROPOSER_SCORE_BOOST
    slots = int(izar_spec.SLOTS_PER_EPOCH)

    # The Heze justified state counts the frozen validators
    assert store.justified_checkpoint.epoch < FORK_EPOCH
    heze_justified = store.checkpoint_states[store.justified_checkpoint]
    assert isinstance(heze_justified, spec.BeaconState)
    heze_total = sum(int(v.effective_balance) for v in heze_justified.validators)
    heze_boost = heze_total // slots * boost_percent // 100
    assert heze_boost == spec.compute_proposer_score(heze_justified)

    # The justified state is read across the upgrade, where only live validators are active
    justified = izar_spec.get_checkpoint_state(store, store.justified_checkpoint)
    assert isinstance(justified, izar_spec.BeaconState)
    assert izar_spec.get_current_epoch(justified) == FORK_EPOCH
    assert set(izar_spec.get_active_validator_indices(justified, FORK_EPOCH)) == live
    live_total = sum(int(justified.validators[index].effective_balance) for index in live)
    live_boost = live_total // slots * boost_percent // 100
    assert izar_spec.get_proposer_score(store) == live_boost
    # The old denominator gives a boost larger than the stake of all live validators
    assert heze_boost > live_total

    # Block A at F is boosted against the live stake
    tick_to(izar_spec, store, fork_slot)
    signed_a, state_a = block_at(spec, izar_spec, state, fork_slot)
    izar_spec.on_block(store, signed_a)
    root_a = signed_a.message.hash_tree_root()
    assert store.proposer_boost_root == root_a
    node_a = izar_spec.ForkChoiceNode(root=root_a, payload_status=izar_spec.PAYLOAD_STATUS_PENDING)
    assert izar_spec.get_weight(store, node_a) == live_boost

    # At F + 1 the live committee of F votes for A, and sibling B is boosted
    tick_to(izar_spec, store, fork_slot + 1)
    attestation = get_valid_attestation(izar_spec, state_a, slot=fork_slot, index=0, signed=True)
    izar_spec.on_attestation(store, attestation, is_from_block=False)
    voters = izar_spec.get_attesting_indices(state_a, attestation)
    assert len(voters) > 0
    assert set(voters) <= live
    votes = sum(int(state_a.validators[index].effective_balance) for index in voters)

    signed_b, _ = block_at(spec, izar_spec, state, fork_slot + 1)
    assert signed_b.message.parent_root == genesis_root
    izar_spec.on_block(store, signed_b)
    root_b = signed_b.message.hash_tree_root()
    assert store.proposer_boost_root == root_b
    node_b = izar_spec.ForkChoiceNode(root=root_b, payload_status=izar_spec.PAYLOAD_STATUS_PENDING)
    assert izar_spec.get_weight(store, node_a) == votes
    assert izar_spec.get_weight(store, node_b) == live_boost
    assert live_boost < votes < heze_boost
    assert izar_spec.get_head(store).root == root_a

    # With the Heze justified state as the denominator, B would take the head
    get_checkpoint_state = izar_spec.get_checkpoint_state
    izar_spec.get_checkpoint_state = lambda store, checkpoint: store.checkpoint_states[checkpoint]
    try:
        assert izar_spec.get_weight(store, node_b) == heze_boost
        assert izar_spec.get_head(store).root == root_b
    finally:
        izar_spec.get_checkpoint_state = get_checkpoint_state
    assert izar_spec.get_head(store).root == root_a
