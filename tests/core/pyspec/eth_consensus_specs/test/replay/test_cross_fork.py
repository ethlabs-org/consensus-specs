"""
Cross-fork replay through a fork-choice store: the last BLS verification, and
restarts from checkpoints before and after the fork.

Crypto in these tests: post-fork XMSS is real (leanXMSS, pruned test keys).
The late Heze envelope is signed and verified with real BLS. Other pre-fork
BLS signatures (blocks, votes) are stubbed, and recorded but not checked.
"""

import pytest

from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys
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


def replay(chain, node, recorder, deliver_late_envelope, from_slot=0, envelopes=False):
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
        if envelopes and slot >= F * S and slot in chain.committed:
            node.on_envelope(chain.envelope(slot), at_slot=slot)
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


# Checkpoint restart

FROZEN = 40
ADDRESS = b"\x40" * 20


def build_restart_chain():
    """
    A chain whose post-fork payloads are all delivered, in which frozen
    validator 40 registers with a post-fork 0x05 request at F+0, slot 3.
    """
    chain = Chain([32 * ETH] * N, fork_epoch=F)
    pre = chain.pre
    chain.state.validators[FROZEN].withdrawal_credentials = (
        pre.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    chain.register(sorted(REGISTERED))
    chain.full_payloads = True
    bls_pubkey = chain.state.validators[FROZEN].pubkey
    post = chain.post
    chain.requests_at[F * S + 3] = post.ExecutionRequests(
        validator_pq_registrations=[
            post.ValidatorPQRegistrationRequest(
                source_address=ADDRESS,
                validator_pubkey=bls_pubkey,
                pq_data=xmss_pubkeys[FROZEN] + get_vrf_root(FROZEN),
                sweep_threshold=0,
            )
        ]
    )
    chain.run((F + 5) * S, voters=lambda s: None if s < F * S else REGISTERED)
    return chain


def registration_bytes(state):
    return [
        bytes(r.encode_bytes())
        for r in state.validator_pq_registrations
        if int(r.validator_index) == FROZEN
    ]


def follow(chain, anchor_slot):
    """
    A node that starts from the block at ``anchor_slot`` (genesis when 0) and
    follows the rest of the chain. Return it, its finality per epoch, and
    its recorder.
    """
    if anchor_slot == 0:
        anchor_state, anchor_block = genesis_anchor(chain)
    else:
        anchor_block = next(b for b in chain.blocks if b.message.slot == anchor_slot).message
        anchor_state = chain.post_block_states[anchor_slot]
    recorder = Recorder()
    with recorder.active():
        node = CrossForkNode(chain, anchor_state, anchor_block)
        if anchor_slot >= F * S and anchor_slot in chain.committed:
            # A restarting node fetches the anchor's payload with it
            node.on_envelope(chain.envelope(anchor_slot), at_slot=anchor_slot)
        finality, head, _ = replay(
            chain,
            node,
            recorder,
            deliver_late_envelope=False,
            from_slot=anchor_slot,
            envelopes=True,
        )
    return node, finality, head, recorder


@freeze_only
@pytest.mark.parametrize("anchor", ["pre_fork_finalized", "post_fork_finalized"])
def test_checkpoint_restart_converges(anchor):
    with crypto(real_xmss=True):
        chain = build_restart_chain()
        # The registration is in the state from the block after the request
        assert registration_bytes(chain.post_block_states[F * S + 4])
        reference, ref_finality, ref_head, _ = follow(chain, 0)
        if anchor == "pre_fork_finalized":
            # Finalized at the fork: epoch F-2, a Heze checkpoint
            epoch = int(chain.pre_fork_state.finalized_checkpoint.epoch)
            assert epoch < F
        else:
            # The first post-fork checkpoint finalized after the registration
            epoch = F + 1
            assert int(chain.state.finalized_checkpoint.epoch) >= epoch
        anchor_slot = epoch * S
        node, finality, head, recorder = follow(chain, anchor_slot)

    # The restarted node reaches the same head and checkpoints
    assert head == ref_head == chain.blocks[-1].message.hash_tree_root()
    assert node.store.justified_checkpoint == reference.store.justified_checkpoint
    assert node.store.finalized_checkpoint == reference.store.finalized_checkpoint
    assert int(node.store.finalized_checkpoint.epoch) >= F + 3
    # Every block after the anchor has the same post-state on both nodes
    for signed in chain.blocks:
        if signed.message.slot > anchor_slot:
            root = signed.message.hash_tree_root()
            assert (
                node.store.block_states[root].hash_tree_root()
                == reference.store.block_states[root].hash_tree_root()
            )
    # The frozen validator's post-fork registration survives byte for byte
    head_state = node.store.block_states[head]
    expected = registration_bytes(chain.post_block_states[F * S + 4])
    assert registration_bytes(head_state) == expected
    assert registration_bytes(reference.store.block_states[ref_head]) == expected
    # and, once finalized, binds the validator to its registered key on both nodes
    assert not node.post.is_frozen_validator(head_state.validators[FROZEN])
    assert not node.post.is_legacy_pubkey(head_state.validators[FROZEN].pubkey)
    assert (
        reference.store.block_states[ref_head].validators[FROZEN] == head_state.validators[FROZEN]
    )
    # A node restarted after the fork never verifies BLS
    if anchor == "post_fork_finalized":
        assert recorder.of("bls") == []
    # Late epochs agree on finality
    for e in finality:
        if e >= epoch + 2:
            assert finality[e] == ref_finality[e], (e, finality[e], ref_finality[e])
