"""
Scenario 1 of RC65 (pq-cl investigations/reviews/fc-across-f-e2e.md): fast
confirmation run end to end from genesis through F + 2 (F = 5, minimal, BLS
off). Each test yields a fast_confirmation-format vector (fork_choice steps plus checks of the fast
confirmation store after each on_fast_confirmation call).

- 1a: full participation, a block every slot.
- 1b: RC49 P4 on a chain: full participation before F, no votes from F on.
- 1c: from F on only the chain's core votes; the orbit is offline.
- 1d: from F on the core votes for the chain and 12 orbit validators (25% of
  the attesting set's stake) vote for a sibling branch built on the last Heze
  block; checks whether a block confirmed while fork choice counts only the
  core is reorged once justification reaches F.
"""

from eth_consensus_specs.test.context import (
    ForkMeta,
    never_bls,
    with_fork_metas,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import HEZE, MINIMAL, PQ
from eth_consensus_specs.test.helpers.pq.upgrade_scenarios import (
    Chain,
    FORK_EPOCH,
    h,
    Node,
    OVERRIDES,
    prepare,
    run_slots,
)

LAST_SLOT = 8 * (FORK_EPOCH + 3) - 1  # last slot of F + 2


def fcr_scenario(label, spec, post_spec, state, pre_tag, voters_fn, rival=None):
    post, anchor_block = prepare(spec, post_spec, state)
    chain = Chain(spec, post, state.copy())
    node = Node(label, "node", spec, post, state, anchor_block, pre_tag)
    fork_slot = int(spec.compute_start_slot_at_epoch(FORK_EPOCH))

    def hook(slot, phase, n, signed=None):
        if phase == "before_fcr" and fork_slot <= slot < fork_slot + 16:
            n.ffg_line()
        if rival and phase == "after":
            rival(slot, n)

    run_slots(
        [node], chain, 1, LAST_SLOT, voters_fn=voters_fn, hook=hook, log_from=8 * (FORK_EPOCH - 2)
    )
    node.tick(LAST_SLOT + 1)
    node.fast_confirm()
    node.state_line()
    assert node.reorged_confirmations() == []
    yield "config_overrides", "meta", OVERRIDES
    yield from node.artefacts()


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=FORK_EPOCH)])
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_fcr_1a_full(state, fork_epoch, spec, post_spec, pre_tag, post_tag):
    yield from fcr_scenario("1a", spec, post_spec, state, pre_tag, lambda s: None)


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=FORK_EPOCH)])
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_fcr_1b_no_votes_from_f(state, fork_epoch, spec, post_spec, pre_tag, post_tag):
    fork_slot = spec.compute_start_slot_at_epoch(FORK_EPOCH)
    yield from fcr_scenario(
        "1b", spec, post_spec, state, pre_tag, lambda s: None if s < fork_slot else set()
    )


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=FORK_EPOCH)])
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_fcr_1c_core_only_from_f(state, fork_epoch, spec, post_spec, pre_tag, post_tag):
    fork_slot = spec.compute_start_slot_at_epoch(FORK_EPOCH)
    core = set(range(32))  # every balance is 32 ETH, so ties seat 0-31
    yield from fcr_scenario(
        "1c", spec, post_spec, state, pre_tag, lambda s: None if s < fork_slot else core
    )


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=FORK_EPOCH)])
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_fcr_1d_orbit_rival(state, fork_epoch, spec, post_spec, pre_tag, post_tag):
    """
    From F on, 12 orbit validators of each epoch vote for a sibling branch R
    (one block at slot F + 1 on the last Heze block, delivered on time); every
    other validator votes for the chain. 12 x 32 ETH is 25% of the attesting
    set's 1,536 ETH.
    """
    fork_slot = int(spec.compute_start_slot_at_epoch(FORK_EPOCH))
    state_box = {}

    def voters_fn(slot):
        if slot < fork_slot:
            return None
        chain_state = state_box["chain"]
        epoch = spec.compute_epoch_at_slot(slot)
        orbit = sorted(
            int(i) for i in state_box["post"].get_attesting_set(chain_state.state, epoch).orbit
        )
        state_box["rivals"] = set(orbit[:12])
        return set(range(64)) - state_box["rivals"]

    def rival(slot, node):
        if slot < fork_slot:
            if slot == fork_slot - 1:
                state_box["rchain"] = state_box["chain"].copy()
            return
        rchain = state_box["rchain"]
        if slot == fork_slot + 1:
            signed = rchain.block(slot, graffiti=b"rival")
            node.add_block(signed, pre=False)
            state_box["rroot"] = signed.message.hash_tree_root()
            node.log("rival_block", h(state_box["rroot"]))
        if slot > fork_slot + 1:
            rchain.advance(slot)
            for attestation in rchain.votes(slot, state_box["rivals"]):
                state_box.setdefault("rpending", []).append(attestation)
        # deliver the rival votes of earlier slots at the next slot
        for attestation in state_box.pop("rready", []):
            node.attest(attestation)
        state_box["rready"] = state_box.pop("rpending", [])

    # fcr_scenario builds the chain; reach into it through the closure
    post, anchor_block = prepare(spec, post_spec, state)
    chain = Chain(spec, post, state.copy())
    state_box["chain"], state_box["post"] = chain, post
    node = Node("1d", "node", spec, post, state, anchor_block, pre_tag)

    def hook(slot, phase, n, signed=None):
        if phase == "before_fcr" and fork_slot <= slot < fork_slot + 16:
            n.ffg_line()
            if "rroot" in state_box:
                for name, root in (("chain_head", n.head().root), ("rival", state_box["rroot"])):
                    n.log(f"weight_{name}", int(post.get_weight(n.store, n.pending(root))))
        if phase == "after":
            rival(slot, n)

    run_slots(
        [node], chain, 1, LAST_SLOT, voters_fn=voters_fn, hook=hook, log_from=8 * (FORK_EPOCH - 2)
    )
    node.tick(LAST_SLOT + 1)
    node.fast_confirm()
    node.state_line()
    assert node.reorged_confirmations() == []
    yield "config_overrides", "meta", OVERRIDES
    yield from node.artefacts()
