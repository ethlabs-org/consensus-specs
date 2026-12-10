from eth_consensus_specs.test.context import (
    ForkMeta,
    get_copy_of_spec,
    never_bls,
    spec_with_config_overrides,
    with_fork_metas,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import state_transition_with_full_block
from eth_consensus_specs.test.helpers.constants import HEZE, MINIMAL, PQ
from eth_consensus_specs.test.helpers.fork_choice import (
    get_genesis_forkchoice_store_and_block,
    tick_and_add_block,
)
from eth_consensus_specs.test.helpers.gossip import get_seen, run_validate_gossip
from eth_consensus_specs.test.helpers.pq.fork import (
    register_builder_xmss_pubkeys,
    register_xmss_pubkeys,
)

FORK_EPOCH = 4
FEE = b"\x11" * 20


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=FORK_EPOCH)])
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_gossip_execution_payload_bid__ignore_upgrade_epoch_after_empty_epoch(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    The epoch before the upgrade has no block, so the dependent root of the
    upgrade epoch's proposals is the same block before and after the upgrade.
    A proposer preference for a slot of the upgrade epoch, accepted on Heze's
    topic and cached under that key, names Heze's proposer and fee recipient. A
    bid for that slot carrying that fee recipient is ignored, before it is
    matched to the preference.
    """
    early = {"GLOAS_FORK_EPOCH": 0, "HEZE_FORK_EPOCH": 0}
    spec, _ = spec_with_config_overrides(get_copy_of_spec(spec), early)
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {**early, "PQ_FORK_EPOCH": fork_epoch}
    )
    register_xmss_pubkeys(spec, state)
    register_builder_xmss_pubkeys(spec, state)
    _, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    store = post_spec.get_forkchoice_store(state, anchor_block)
    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)

    # Blocks through the epoch two before the upgrade; the epoch before has none
    while state.slot < fork_slot - spec.SLOTS_PER_EPOCH - 1:
        signed = state_transition_with_full_block(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=True
        )
        for _ in tick_and_add_block(spec, store, pre_tag(signed), []):
            pass
    head = signed.message.hash_tree_root()
    heze_dependent_root = spec.get_shuffling_dependent_root(store, head, fork_epoch)

    slot = fork_slot + 1
    current_time_ms = (
        post_spec.compute_time_at_slot_ms(store.genesis_time_ms, slot - 1)
        + post_spec.get_payload_attestation_due_ms()
        + 50
    )
    post_spec.on_tick(store, current_time_ms)
    parent_state = store.block_states[head]
    assert post_spec.get_shuffling_dependent_root(store, head, fork_epoch) == heze_dependent_root

    gas_limit = parent_state.latest_execution_payload_bid.gas_limit
    seen = get_seen(post_spec)
    seen.proposer_preferences[(slot, heze_dependent_root)] = post_spec.ProposerPreferences(
        dependent_root=heze_dependent_root,
        proposal_slot=slot,
        validator_index=0,
        fee_recipient=post_spec.ExecutionAddress(FEE),
        target_gas_limit=gas_limit,
    )
    head_bid = store.blocks[head].body.signed_execution_payload_bid.message
    seen.execution_payloads[head_bid.parent_block_hash] = post_spec.ExecutionPayload(
        block_hash=head_bid.parent_block_hash, gas_limit=gas_limit
    )
    bid = post_spec.ExecutionPayloadBid(
        parent_block_hash=head_bid.parent_block_hash,
        parent_block_root=head,
        block_hash=post_spec.Hash32(b"\x02" + b"\x00" * 31),
        prev_randao=post_spec.get_randao_mix(
            parent_state, post_spec.get_current_epoch(parent_state)
        ),
        fee_recipient=post_spec.ExecutionAddress(FEE),
        gas_limit=gas_limit,
        builder_index=0,
        slot=slot,
        value=post_spec.Gwei(1),
        execution_payment=post_spec.Gwei(0),
        blob_kzg_commitments=post_spec.BlobKZGCommitments(),
        execution_requests_root=post_spec.hash_tree_root(post_spec.ExecutionRequests()),
    )
    signed_bid = post_spec.SignedExecutionPayloadBid(message=bid)

    result, reason = run_validate_gossip(
        post_spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "bid's slot is in the upgrade epoch"
    yield "post", None
