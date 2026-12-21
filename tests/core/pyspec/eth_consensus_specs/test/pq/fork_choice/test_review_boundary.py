"""
Review probes for the upgrade boundary (area 3 of the PQ consensus review).

Run on pq-orbit with Izar and PQ at the same epoch, which is what #6044 merges
into one Izar upgrade.
"""

from eth_consensus_specs.test.context import (
    ForkMeta,
    never_bls,
    with_fork_metas,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import (
    get_valid_attestation,
    state_transition_with_full_block,
)
from eth_consensus_specs.test.helpers.block import build_empty_block
from eth_consensus_specs.test.helpers.constants import HEZE, MINIMAL, PQ
from eth_consensus_specs.test.helpers.fork_choice import (
    add_attestation,
    check_head_against_root,
    get_fork_choice_node,
    tick_and_add_block,
)
from eth_consensus_specs.test.helpers.pq.attestations import (
    get_block_attestations_at_slot,
    state_transition_with_attestations,
)
from eth_consensus_specs.test.helpers.fork_transition import (
    _state_transition_and_sign_block_at_slot,
)
from eth_consensus_specs.test.helpers.pq.upgrade import upgrade_to_pq
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block
from eth_consensus_specs.test.pq.fork_choice.test_upgrade import setup, tick_to_slot

FORK_EPOCH = 3


def _weight(spec, store, root):
    return spec.get_weight(store, get_fork_choice_node(spec, root, spec.PAYLOAD_STATUS_PENDING))


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=FORK_EPOCH)])
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_review_last_heze_block_orphaned_by_boost_alone(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    The last Heze block B is timely and its whole committee votes for it. Those
    votes target F-1, so fork choice refuses them at F. The first proposer of F
    builds C on B's parent and wins with proposer boost alone, with no
    adversarial votes. The same layout at a later PQ epoch boundary keeps B'.
    """
    spec, post_spec, store, anchor_block, config = setup(spec, post_spec, state, fork_epoch)
    test_steps = []
    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)

    # Heze chain with full participation up to A at fork_slot - 2
    while state.slot < fork_slot - 2:
        signed = state_transition_with_full_block(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=True
        )
        for _ in tick_and_add_block(spec, store, pre_tag(signed), test_steps):
            pass
    state_a = state.copy()

    # B: timely last Heze block
    signed_b = state_transition_with_full_block(
        spec, state, fill_cur_epoch=True, fill_prev_epoch=True
    )
    for _ in tick_and_add_block(spec, store, pre_tag(signed_b), test_steps):
        pass
    root_b = signed_b.message.hash_tree_root()
    check_head_against_root(spec, store, root_b)

    # Every member of B's committees votes for B (target F-1)
    votes = []
    for index in range(spec.get_committee_count_per_slot(state, fork_epoch - 1)):
        vote = get_valid_attestation(spec, state, slot=state.slot, index=index, signed=False)
        assert vote.data.beacon_block_root == root_b
        committee = spec.get_beacon_committee(state, vote.data.slot, index)
        votes.append(
            post_spec.Attestation(
                aggregation_bits=[True] * len(committee),
                data=vote.data,
                committee_bits=vote.committee_bits,
                signature=post_spec.XMSSSignatures(
                    data=[post_spec.XMSSSignature()] * len(committee)
                ),
            )
        )

    # At F's first slot the votes are refused
    tick_to_slot(post_spec, store, fork_slot, test_steps)
    for vote in votes:
        for _ in add_attestation(post_spec, store, vote, test_steps, valid=False):
            pass
    assert _weight(post_spec, store, root_b) == 0

    # C: F's first proposer builds on A, skipping B, and releases on time
    spec.process_slots(state_a, fork_slot)
    state_c = upgrade_to_pq(post_spec, state_a)
    signed_c = _state_transition_and_sign_block_at_slot(post_spec, state_c)
    assert signed_c.message.parent_root == signed_b.message.parent_root
    for _ in tick_and_add_block(post_spec, store, post_tag(signed_c), test_steps):
        pass
    root_c = signed_c.message.hash_tree_root()
    assert store.proposer_boost_root == root_c
    print("weights at F's first slot: B", _weight(post_spec, store, root_b),
          "C", _weight(post_spec, store, root_c))
    check_head_against_root(post_spec, store, root_c)

    # Control: same layout at the boundary between F+1 and F+2, on the PQ chain
    # that follows B (upgraded state of B)
    spec.process_slots(state, fork_slot)
    state = upgrade_to_pq(post_spec, state)
    boundary = post_spec.compute_start_slot_at_epoch(fork_epoch + 2)
    while state.slot < boundary - 2:
        signed = state_transition_with_attestations(
            post_spec, state, fill_cur_epoch=True, fill_prev_epoch=True
        )
        for _ in tick_and_add_block(post_spec, store, post_tag(signed), test_steps):
            pass
    state_a2 = state.copy()
    signed_b2 = state_transition_with_attestations(
        post_spec, state, fill_cur_epoch=True, fill_prev_epoch=True
    )
    for _ in tick_and_add_block(post_spec, store, post_tag(signed_b2), test_steps):
        pass
    root_b2 = signed_b2.message.hash_tree_root()
    check_head_against_root(post_spec, store, root_b2)
    votes2 = get_block_attestations_at_slot(post_spec, state, state.slot)
    tick_to_slot(post_spec, store, boundary, test_steps)
    for vote in votes2:
        for _ in add_attestation(post_spec, store, vote, test_steps):
            pass
    signed_c2 = state_transition_and_sign_block(
        post_spec, state_a2, build_empty_block(post_spec, state_a2, slot=boundary)
    )
    for _ in tick_and_add_block(post_spec, store, post_tag(signed_c2), test_steps):
        pass
    root_c2 = signed_c2.message.hash_tree_root()
    assert store.proposer_boost_root == root_c2
    print("weights at F+2's first slot: B'", _weight(post_spec, store, root_b2),
          "C'", _weight(post_spec, store, root_c2))
    check_head_against_root(post_spec, store, root_b2)
    yield "steps", test_steps
