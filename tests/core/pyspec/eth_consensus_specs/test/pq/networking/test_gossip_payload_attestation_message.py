from eth_consensus_specs.test.context import (
    ForkMeta,
    get_copy_of_spec,
    never_bls,
    spec_with_config_overrides,
    with_fork_metas,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import HEZE, MINIMAL, PQ
from eth_consensus_specs.test.helpers.gossip import (
    get_seen,
    get_store_from_state,
    run_validate_gossip,
)
from eth_consensus_specs.test.helpers.pq.fork import register_xmss_pubkeys
from eth_consensus_specs.test.helpers.state import next_epoch

FORK_EPOCH = 2


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=FORK_EPOCH)])
@with_presets([MINIMAL], reason="the cut needs PTC_SIZE above PTC_SIZE_PQ")
@never_bls
def test_gossip_payload_attestation_message__ignore_cut_heze_member_in_upgrade_epoch(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    In the upgrade epoch, a vote from a member of Heze's payload timeliness
    committee that the upgrade cut is ignored, not rejected.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec),
        {"GLOAS_FORK_EPOCH": 0, "HEZE_FORK_EPOCH": 0, "PQ_FORK_EPOCH": fork_epoch},
    )
    register_xmss_pubkeys(spec, state)
    while spec.get_current_epoch(state) < fork_epoch:
        next_epoch(spec, state)
    # Heze's committee for the first slot of the upgrade epoch, the current one
    heze_ptc = list(state.ptc_window[spec.SLOTS_PER_EPOCH + state.slot % spec.SLOTS_PER_EPOCH])
    state = post_spec.upgrade_to_pq(state)
    kept = list(post_spec.get_ptc(state, state.slot))
    cut = [index for index in heze_ptc if index not in kept]
    assert kept == heze_ptc[: post_spec.PTC_SIZE_PQ]
    assert len(cut) > 0

    store, signed_anchor = get_store_from_state(post_spec, state)
    data = post_spec.PayloadAttestationData(
        beacon_block_root=signed_anchor.message.hash_tree_root(),
        slot=state.slot,
        payload_present=True,
        blob_data_available=True,
    )
    message = post_spec.PayloadAttestationMessage(validator_index=cut[0], data=data)
    current_time_ms = post_spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot) + 100
    result, reason = run_validate_gossip(
        post_spec,
        seen=get_seen(post_spec),
        store=store,
        payload_attestation_message=message,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "validator is not in the cut payload timeliness committee"
    yield "post", None
