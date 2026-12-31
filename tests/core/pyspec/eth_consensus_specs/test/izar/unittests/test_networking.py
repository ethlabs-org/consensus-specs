from eth_consensus_specs.test.context import (
    always_bls,
    fork_epochs_at_genesis,
    spec_configured_state_test,
    spec_test,
    with_config_overrides,
    with_izar_and_later,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.attestations import (
    build_attestation_data,
    get_attestation_signature,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block,
    build_empty_block_for_next_slot,
)
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store_and_block
from eth_consensus_specs.test.helpers.gloas.proposer_preferences import (
    build_signed_proposer_preferences,
)
from eth_consensus_specs.test.helpers.gossip import get_seen, run_validate_gossip
from eth_consensus_specs.test.helpers.izar.fork import setup_heze_store
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.signatures import (
    get_dummy_signature,
    get_payload_attestation_message_signature,
)
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block

# The gossip checks at the upgrade that no ``gossip_validation`` vector can test
# on its own: their messages refer to blocks from before the upgrade, which that
# format cannot hold. The blocks here are of Izar from genesis, unless a test has
# a Heze store.


def import_blocks(spec, store, state, slot):
    """
    Import an empty block in each slot from the slot of ``state`` to ``slot``.
    """
    while state.slot < slot:
        block = build_empty_block_for_next_slot(spec, state)
        signed_block = state_transition_and_sign_block(spec, state, block)
        spec.on_tick(store, spec.compute_time_at_slot_ms(store.genesis_time_ms, block.slot))
        spec.on_block(store, signed_block)


@with_izar_and_later
@spec_configured_state_test({"IZAR_FORK_EPOCH": 1}, activate_at_genesis=True)
def test_payload_attestation_message_gossip__reject_slot_before_upgrade(spec, state):
    """
    A payload attestation message for the last slot before the upgrade is
    rejected at the start of the upgrade epoch, when the clock disparity still
    counts that slot as current.
    """
    store, _ = get_genesis_forkchoice_store_and_block(spec, state)
    fork_slot = spec.compute_start_slot_at_epoch(spec.config.IZAR_FORK_EPOCH)
    import_blocks(spec, store, state, fork_slot - 1)
    message = spec.PayloadAttestationMessage(
        validator_index=spec.get_ptc(state, state.slot)[0],
        data=spec.PayloadAttestationData(
            beacon_block_root=spec.get_head(store).root,
            slot=state.slot,
            payload_present=True,
            blob_data_available=True,
        ),
    )
    message.signature = get_payload_attestation_message_signature(
        spec, state, message, privkeys[message.validator_index]
    )
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, fork_slot)
    assert spec.is_current_slot(store, state.slot, current_time_ms)

    result, reason = run_validate_gossip(
        spec,
        seen=get_seen(spec),
        store=store,
        payload_attestation_message=message,
        current_time_ms=current_time_ms,
    )

    assert result == "reject"
    assert reason == "payload attestation's slot is pre-izar"


@with_izar_and_later
@spec_configured_state_test({"IZAR_FORK_EPOCH": 1}, activate_at_genesis=True)
def test_proposer_preferences_gossip__ignore_upgrade_epoch(spec, state):
    """
    Proposer preferences for a slot of the upgrade epoch, whose proposers the
    upgrade draws again, are ignored. Those for the epoch after it are valid.
    """
    store, _ = get_genesis_forkchoice_store_and_block(spec, state)
    seen = get_seen(spec)
    fork_epoch = spec.config.IZAR_FORK_EPOCH
    for proposal_epoch, expected in (
        (fork_epoch, ("ignore", "proposal epoch is the upgrade epoch")),
        (fork_epoch + 1, ("valid", None)),
    ):
        # The proposers of the epoch are known in the epoch before it
        proposal_slot = spec.compute_start_slot_at_epoch(proposal_epoch)
        import_blocks(spec, store, state, proposal_slot - spec.SLOTS_PER_EPOCH + 1)
        signed_preferences = build_signed_proposer_preferences(
            spec,
            state,
            proposal_slot=proposal_slot,
            validator_index=state.proposer_lookahead[spec.SLOTS_PER_EPOCH],
        )

        result = run_validate_gossip(
            spec,
            seen=seen,
            store=store,
            signed_proposer_preferences=signed_preferences,
            current_time_ms=store.time_ms,
        )

        assert result == expected


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_config_overrides({**fork_epochs_at_genesis(HEZE), "IZAR_FORK_EPOCH": 1})
@with_state
@always_bls
def test_beacon_attestation_gossip__target_state_of_heze_block(spec, phases, state):
    """
    An attestation of the first Izar slot for the last Heze block is checked with
    the cached state of its target. That state is computed for the first one, and
    not at all if the target is not the attested block.
    """
    post_spec, store, genesis_root = setup_heze_store(spec, phases, state)
    fork_slot = post_spec.compute_start_slot_at_epoch(post_spec.config.IZAR_FORK_EPOCH)
    block = build_empty_block(spec, state, slot=fork_slot - 1)
    signed_block = state_transition_and_sign_block(spec, state, block)
    post_spec.on_block(store, signed_block)
    root = signed_block.message.hash_tree_root()
    izar_state = state.copy()
    post_spec.process_slots(izar_state, fork_slot)

    data = build_attestation_data(post_spec, izar_state, fork_slot, 0, beacon_block_root=root)
    assert data.target.root == root
    attester_index = post_spec.get_beacon_committee(izar_state, fork_slot, 0)[0]
    committees_per_slot = post_spec.get_committee_count_per_slot(izar_state, data.target.epoch)

    def validate(data, signature):
        return run_validate_gossip(
            post_spec,
            seen=get_seen(post_spec),
            store=store,
            attestation=post_spec.SingleAttestation(
                committee_index=0, attester_index=attester_index, data=data, signature=signature
            ),
            current_time_ms=post_spec.compute_time_at_slot_ms(store.genesis_time_ms, fork_slot),
            subnet_id=post_spec.compute_subnet_for_attestation(committees_per_slot, fork_slot, 0),
            block_payload_statuses={},
        )

    wrong_target = data.copy()
    wrong_target.target.root = genesis_root
    result = validate(wrong_target, get_dummy_signature(post_spec))
    assert result == ("reject", "target block is not an ancestor of LMD vote block")
    assert data.target not in store.checkpoint_states

    result = validate(data, get_dummy_signature(post_spec))
    assert result == ("reject", "invalid attestation signature")
    target_state = store.checkpoint_states[data.target]
    assert target_state == izar_state
    signature = get_attestation_signature(post_spec, izar_state, data, privkeys[attester_index])
    assert validate(data, signature) == ("valid", None)
    assert store.checkpoint_states[data.target] is target_state
