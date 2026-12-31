from eth_consensus_specs.test.context import (
    always_bls,
    fork_epochs_at_genesis,
    spec_test,
    with_config_overrides,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.block import build_empty_block
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR
from eth_consensus_specs.test.helpers.gloas.proposer_preferences import (
    build_signed_proposer_preferences,
)
from eth_consensus_specs.test.helpers.gossip import get_seen, run_validate_gossip
from eth_consensus_specs.test.helpers.izar.fork import setup_heze_store
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block


def count_upgrades(post_spec):
    """
    Record each call of ``upgrade_to_izar`` in ``post_spec`` from now on.
    """
    upgrades = []
    upgrade_to_izar = post_spec.upgrade_to_izar

    def counting_upgrade_to_izar(pre):
        upgrades.append(pre.slot)
        return upgrade_to_izar(pre)

    post_spec.upgrade_to_izar = counting_upgrade_to_izar
    return upgrades


def import_last_heze_block(spec, post_spec, store, state):
    """
    Import an empty block in the last Heze slot. Return the first Izar slot, the
    root of the block and its state processed to that slot.
    """
    fork_slot = post_spec.compute_start_slot_at_epoch(post_spec.config.IZAR_FORK_EPOCH)
    block = build_empty_block(spec, state, slot=spec.Slot(fork_slot - 1))
    signed_block = state_transition_and_sign_block(spec, state, block)
    post_spec.on_block(store, signed_block)
    root = signed_block.message.hash_tree_root()
    izar_state = store.block_states[root].copy()
    post_spec.process_slots(izar_state, fork_slot)
    return fork_slot, root, izar_state


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_config_overrides({**fork_epochs_at_genesis(HEZE), "IZAR_FORK_EPOCH": 2})
@with_state
@always_bls
def test_proposer_preferences_gossip_upgrades_heze_dependent_block_once(spec, phases, state):
    """
    Preferences for the epoch after the upgrade, whose dependent block is from
    Heze, run the upgrade of its state at most once, also when they name another
    validator than the proposer.
    """
    post_spec, store, _ = setup_heze_store(spec, phases, state)
    fork_slot, dependent_root, izar_state = import_last_heze_block(spec, post_spec, store, state)
    proposal_slot = post_spec.Slot(fork_slot + post_spec.SLOTS_PER_EPOCH)
    proposer_index = izar_state.proposer_lookahead[post_spec.SLOTS_PER_EPOCH]
    other_index = post_spec.ValidatorIndex((proposer_index + 1) % len(izar_state.validators))
    current_time_ms = post_spec.compute_time_at_slot_ms(store.genesis_time_ms, fork_slot)

    upgrades = count_upgrades(post_spec)
    counts = []
    for _ in range(3):
        signed_preferences = build_signed_proposer_preferences(
            post_spec,
            izar_state,
            proposal_slot=proposal_slot,
            validator_index=other_index,
            dependent_root=dependent_root,
            valid_signature=False,
        )
        result = run_validate_gossip(
            post_spec,
            seen=get_seen(post_spec),
            store=store,
            signed_proposer_preferences=signed_preferences,
            current_time_ms=current_time_ms,
        )
        assert result == ("reject", "validator is not the proposer for the given slot")
        counts.append(len(upgrades))
    signed_preferences = build_signed_proposer_preferences(
        post_spec,
        izar_state,
        proposal_slot=proposal_slot,
        validator_index=proposer_index,
        dependent_root=dependent_root,
    )
    result = run_validate_gossip(
        post_spec,
        seen=get_seen(post_spec),
        store=store,
        signed_proposer_preferences=signed_preferences,
        current_time_ms=current_time_ms,
    )
    assert result == ("valid", None)
    counts.append(len(upgrades))
    assert counts == [counts[0]] * len(counts)
