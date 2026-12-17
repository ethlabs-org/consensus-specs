"""
Cross-fork replay through a fork-choice store: the last BLS verification, and
restarts from checkpoints before and after the fork.

Crypto in these tests: post-fork XMSS is real (leanXMSS, pruned test keys).
The late Heze envelope is signed and verified with real BLS. Other pre-fork
BLS signatures (blocks, votes) are stubbed, and recorded but not checked.
"""

import pytest

from eth_consensus_specs.test.replay.cross_fork import CrossForkNode, Recorder
from eth_consensus_specs.test.replay.harness import Chain, crypto, PROFILE

ETH = 10**9
N = 64
F = 4
S = 8
REGISTERED = set(range(16))

freeze_only = pytest.mark.skipif(PROFILE != "freeze", reason="V-early rules only")


def build_chain(last_heze_full, f_builds_on_full, epochs=F + 3):
    chain = Chain([32 * ETH] * N, fork_epoch=F)
    chain.register(sorted(REGISTERED))
    last = F * S - 1
    if last_heze_full:
        chain.full_pre_fork = {last}
    if not f_builds_on_full:
        chain.empty_parent_at = {F * S}
    chain.run(epochs * S, voters=lambda s: None if s < F * S else REGISTERED)
    return chain


def genesis_anchor(chain):
    state = chain.genesis_state.copy()
    block = chain.pre.BeaconBlock(state_root=state.hash_tree_root())
    # The genesis body carries the state's committed bid
    block.body.signed_execution_payload_bid.message = state.latest_execution_payload_bid
    assert block.hash_tree_root() == chain.blocks[0].message.parent_root
    return state, block


def replay(chain, node, recorder, deliver_late_envelope, from_slot=0):
    """
    Feed ``node`` every block after ``from_slot`` in order, with its
    attestations. The last Heze block's envelope, when delivered, arrives
    once the clock reads F's first slot, before F's first block.
    """
    finality = {}
    rejected = []
    for signed in chain.blocks:
        slot = int(signed.message.slot)
        if slot <= from_slot:
            continue
        if slot == F * S and deliver_late_envelope:
            with crypto(real_xmss=True, real_bls=True):
                envelope = chain.envelope(F * S - 1)
                recorder.label = "late_heze_envelope"
                node.on_envelope(envelope, at_slot=F * S)
        recorder.label = "pre" if slot < F * S else "post"
        node.on_block(signed)
        spec = node.spec_for_slot(slot)
        for att in signed.message.body.attestations:
            try:
                spec.on_attestation(node.store, att, is_from_block=True)
            except AssertionError:
                # Fork choice checks a vote against its target's checkpoint
                # state: for a pre-fork target that is a Heze state, so a
                # post-fork XMSS vote for it fails there
                rejected.append(int(att.data.target.epoch))
        if slot % S == 0:
            finality[slot // S] = (
                int(node.store.justified_checkpoint.epoch),
                int(node.store.finalized_checkpoint.epoch),
            )
    recorder.label = "post"
    head = node.head()
    return finality, head, rejected


CASES = {
    # (last Heze payload delivered, F's first block builds on it as FULL,
    #  late envelope delivered to the node)
    "full_late_envelope": (True, True, True),
    "empty_no_envelope": (True, False, False),
    "empty_late_envelope_ignored": (True, False, True),
}


@freeze_only
@pytest.mark.parametrize("case", list(CASES))
def test_last_bls_verification(case):
    last_full, builds_full, deliver = CASES[case]
    with crypto(real_xmss=True):
        chain = build_chain(last_full, builds_full)
        anchor_state, anchor_block = genesis_anchor(chain)
        recorder = Recorder()
        with recorder.active():
            node = CrossForkNode(chain, anchor_state, anchor_block)
            finality, head, rejected = replay(chain, node, recorder, deliver)
    # Only votes whose target is before the fork are rejected by fork choice
    # (they would not count after the upgrade anyway)
    assert all(epoch < F for epoch in rejected), rejected
    last_heze_root = chain.block_root_at[F * S - 1]
    f_block = next(b for b in chain.blocks if b.message.slot == F * S).message
    f_bid = f_block.body.signed_execution_payload_bid.message
    heze_bid = next(
        b for b in chain.blocks if b.message.slot == F * S - 1
    ).message.body.signed_execution_payload_bid.message
    assert (f_bid.parent_block_hash == heze_bid.block_hash) == builds_full

    # New duties after the upgrade never verify BLS: blocks, votes, the
    # head, and any post-fork payload
    post_bls = recorder.of("bls", {"post"})
    assert post_bls == [], post_bls
    assert len(recorder.of("xmss", {"post"})) > 0

    # Accepting old history: the late Heze envelope, if delivered, is
    # verified once with BLS against its Heze state
    late = recorder.of("bls", {"late_heze_envelope"})
    if deliver:
        assert [(c[2], c[3]) for c in late] == [
            ("Verify", "verify_execution_payload_envelope_signature")
        ], late
        assert late[0][4].startswith("eth_consensus_specs.heze"), late
        assert last_heze_root in node.store.payloads
    else:
        assert late == []
        assert last_heze_root not in node.store.payloads

    # Both branches justify F at the end of F and finalize it at the end of F+1
    assert finality[F + 1][0] == F, finality
    assert finality[F + 2] == (F + 1, F), finality
    assert head == chain.blocks[-1].message.hash_tree_root()
    test_last_bls_verification.report = {
        "case": case,
        "bls_after_upgrade_new_duties": len(post_bls),
        "bls_late_envelope": [(c[2], c[3], c[4]) for c in late],
        "xmss_after_upgrade": len(recorder.of("xmss", {"post"})),
        "finality": finality,
    }
