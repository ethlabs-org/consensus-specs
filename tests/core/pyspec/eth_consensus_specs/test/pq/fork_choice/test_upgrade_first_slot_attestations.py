"""
The attestations of the upgrade epoch F's first slot, after blocks are
imported through F - 1.

A client that fills F's shuffling-cache entry from a Heze state during F - 1
rejects correct attestations at F's first slot and accepts ones built from
Heze's committees for F. This test fixes what the spec says for both sets:

- a node that imported every block through F - 1 with Heze's handlers, as a
  node crossing the upgrade does, ticks into F, where the head's block state
  stays a Heze state and the target checkpoint state of F on it crosses the
  upgrade;
- at F's first slot, 500 ms in, ``validate_beacon_attestation_gossip`` accepts
  every member of every PQ committee of that slot, and rejects every member
  of Heze's committees for that slot who is not in the PQ committee of the
  same index, as not a committee member (asserted here, not emitted: the
  gossip_validation format cannot carry blocks from before an upgrade);
- at F's second slot, the first slot at which fork choice may take them,
  ``on_attestation`` takes the same attestations as one-bit ``Attestation``s:
  the PQ ones are valid and the Heze ones invalid (emitted, fork_choice
  format, with the branch's ``post_fork`` / ``fork_epoch`` / ``fork_block``).

Every attestation is signed with XMSS under the PQ domain by its own
validator, and every validator is registered, so the Heze ones fail on
committee membership only.
"""

from eth_consensus_specs.test.context import (
    ALL_PHASES,
    always_bls,
    default_activation_threshold,
    ForkMeta,
    get_copy_of_spec,
    set_fork_metas,
    spec_test,
    spec_with_config_overrides,
    with_custom_state,
    with_phases,
    with_presets,
    yield_fork_meta,
)
from eth_consensus_specs.test.helpers.attestations import (
    get_attestation_signature,
    next_slots_with_attestations,
)
from eth_consensus_specs.test.helpers.constants import HEZE, MINIMAL, PQ
from eth_consensus_specs.test.helpers.fork_choice import (
    get_attestation_file_name,
    get_basic_store_checks,
    get_block_file_name,
    get_genesis_forkchoice_store_and_block,
)
from eth_consensus_specs.test.helpers.gossip import get_seen, run_validate_gossip
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.pq.fork import (
    enable_cross_fork_dispatch,
    register_xmss_pubkeys,
)

FORK_EPOCH = 3
VALIDATOR_COUNT = 256
# Attesting set of 160 (5/8 of 256): core 128, orbit 32
OVERRIDES = {"PQ_FORK_EPOCH": FORK_EPOCH, "CORE_SIZE": 128, "ORBIT_SIZE": 32}
FORK_META = [ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=FORK_EPOCH)]
GOSSIP_OFFSET_MS = 500
NOT_IN_COMMITTEE = "attester is not a member of the committee"


def _balances(spec):
    return [spec.MAX_EFFECTIVE_BALANCE] * VALIDATOR_COUNT


def with_fork_metas_and_custom_state(fork_metas, balances_fn, threshold_fn):
    """``with_fork_metas`` with a custom genesis state."""

    def decorator(fn):
        return set_fork_metas(fork_metas)(
            with_phases(ALL_PHASES)(
                spec_test(
                    with_custom_state(balances_fn, threshold_fn)(yield_fork_meta(fork_metas)(fn))
                )
            )
        )

    return decorator


def _one_bit_attestation(post, data, committee_index, committee_size, position, signature):
    """
    The ``Attestation`` of one committee member: one committee bit, and one
    aggregation bit at the member's position in a committee of
    ``committee_size``.
    """
    attestation = post.Attestation(data=data, signature=post.XMSSSignatures(data=bytes(signature)))
    attestation.committee_bits[committee_index] = True
    bits_type = type(attestation.aggregation_bits)
    attestation.aggregation_bits = bits_type(data=[i == position for i in range(committee_size)])
    return attestation


@with_fork_metas_and_custom_state(FORK_META, _balances, default_activation_threshold)
@with_presets([MINIMAL], reason="256 validators fill four committees a slot only on minimal")
@always_bls
def test_upgrade_first_slot_pq_attestations_valid_heze_committee_invalid(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    post, config = spec_with_config_overrides(get_copy_of_spec(post_spec), OVERRIDES)
    enable_cross_fork_dispatch(spec, post)
    yield "config", "cfg", config
    register_xmss_pubkeys(spec, state)
    _, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    store = post.get_forkchoice_store(state.copy(), anchor_block)
    yield "anchor_state", state.copy()
    yield "anchor_block", anchor_block
    steps = []

    def tick(sp, slot, offset_ms=0):
        time_ms = sp.compute_time_at_slot_ms(store.genesis_time_ms, slot) + offset_ms
        sp.on_tick(store, time_ms)
        steps.append({"tick": int(sp.milliseconds_to_seconds(time_ms))})

    # Blocks with every committee's votes in every slot through F - 1,
    # imported with Heze's handlers, as by a node before the upgrade
    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    _, blocks, state = next_slots_with_attestations(
        spec, state, fork_slot - 1, fill_cur_epoch=True, fill_prev_epoch=False
    )
    for signed in blocks:
        pre_tag(signed)
        tick(spec, signed.message.slot)
        spec.on_block(store, signed)
        for attestation in signed.message.body.attestations:
            spec.on_attestation(store, attestation, is_from_block=True)
        yield get_block_file_name(signed), signed
        steps.append({"block": get_block_file_name(signed)})
    head_root = blocks[-1].message.hash_tree_root()
    assert blocks[-1].message.slot == fork_slot - 1

    # At F's first tick the head's block state stays a Heze state; the target
    # checkpoint state of F on it is processed across the upgrade
    tick(post, fork_slot)
    assert post.get_head(store).root == head_root
    assert isinstance(store.block_states[head_root], spec.BeaconState)
    target = post.Checkpoint(epoch=fork_epoch, root=head_root)
    post.store_target_checkpoint_state(store, target)
    ring_state = store.checkpoint_states[target]
    assert ring_state.fork.current_version == post.config.PQ_FORK_VERSION
    assert ring_state.slot == fork_slot
    attesting = set(post.get_active_validator_indices(ring_state, fork_epoch))
    assert len(attesting) == OVERRIDES["CORE_SIZE"] + OVERRIDES["ORBIT_SIZE"]

    # Heze's committees for F, from the same block's Heze state processed into
    # F by Heze, as a node without the PQ upgrade rules computes them during F - 1
    heze_state = store.block_states[head_root].copy()
    spec.process_slots(heze_state, fork_slot)
    assert len(spec.get_active_validator_indices(heze_state, fork_epoch)) == VALIDATOR_COUNT

    data = post.AttestationData(
        slot=fork_slot,
        index=0,
        beacon_block_root=head_root,
        source=ring_state.current_justified_checkpoint,
        target=target,
    )
    ring_count = post.get_committee_count_per_slot(ring_state, fork_epoch)
    heze_count = spec.get_committee_count_per_slot(heze_state, fork_epoch)
    ring_committees = [
        list(post.get_beacon_committee(ring_state, fork_slot, i)) for i in range(ring_count)
    ]
    heze_committees = [
        list(spec.get_beacon_committee(heze_state, fork_slot, i)) for i in range(heze_count)
    ]
    assert ring_committees != heze_committees

    def signature(index):
        return get_attestation_signature(post, ring_state, data, privkeys[index])

    # (committee index, attester, committee size, position, signature)
    ring_set = [
        (i, v, len(c), p, signature(v))
        for i, c in enumerate(ring_committees)
        for p, v in enumerate(c)
    ]
    heze_set = []
    overlap = []
    for i, committee in enumerate(heze_committees):
        for p, v in enumerate(committee):
            # A validator in the PQ committee of the same index is a correct
            # PQ attester; it is not in the second set
            if i < ring_count and v in ring_committees[i]:
                overlap.append(v)
                continue
            heze_set.append((i, v, len(committee), p, signature(v)))
    assert len(ring_set) > 0
    assert len(heze_set) > 0

    # Gossip at F's first slot: each set checked by its own node, so that a
    # validator in both sets is not ignored as already seen
    current_time_ms = (
        post.compute_time_at_slot_ms(store.genesis_time_ms, fork_slot) + GOSSIP_OFFSET_MS
    )

    def gossip(attestations, committee_count):
        seen = get_seen(post)
        results = []
        for i, v, _, _, sig in attestations:
            single = post.SingleAttestation(
                committee_index=i, attester_index=v, data=data, signature=sig
            )
            results.append(
                run_validate_gossip(
                    post,
                    seen=seen,
                    store=store,
                    attestation=single,
                    current_time_ms=current_time_ms,
                    subnet_id=post.compute_subnet_for_attestation(committee_count, fork_slot, i),
                    block_payload_statuses={},
                )
            )
        return results

    ring_gossip = gossip(ring_set, ring_count)
    heze_gossip = gossip(heze_set, heze_count)
    assert all(result == ("valid", None) for result in ring_gossip), ring_gossip
    assert all(result == ("reject", NOT_IN_COMMITTEE) for result in heze_gossip), heze_gossip

    # Fork choice takes them from F's second slot
    tick(post, fork_slot + 1)
    steps.append({"checks": get_basic_store_checks(post, store)})
    for attestations, valid in ((ring_set, True), (heze_set, False)):
        for i, _, size, position, sig in attestations:
            attestation = _one_bit_attestation(post, data, i, size, position, sig)
            try:
                post.on_attestation(store, attestation, is_from_block=False)
                accepted = True
            except AssertionError:
                accepted = False
            assert accepted == valid, (i, position, valid)
            name = get_attestation_file_name(attestation)
            yield name, attestation
            steps.append({"attestation": name} if valid else {"attestation": name, "valid": False})
    # Every PQ voter's latest message is now of F; no Heze-set vote moved one
    ring_voters = {int(v) for _, v, _, _, _ in ring_set}
    for index, message in store.latest_messages.items():
        assert (message.slot == fork_slot) == (int(index) in ring_voters), (index, message.slot)
    steps.append({"checks": get_basic_store_checks(post, store)})

    yield (
        "description",
        "meta",
        (
            f"F = {fork_epoch}: blocks through F - 1, then at F's first slot "
            f"{len(ring_set)} PQ attestations (valid) and {len(heze_set)} from Heze's "
            f"committees for F (invalid); {len(overlap)} Heze members in the PQ "
            "committee of the same index are left out"
        ),
    )
    yield "steps", steps
