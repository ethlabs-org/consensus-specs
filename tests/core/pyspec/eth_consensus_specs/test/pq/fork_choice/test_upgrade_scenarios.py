"""
Scenarios 2-4 of RC65 (pq-cl investigations/reviews/fc-across-f-e2e.md): is_head_weak, get_proposer_head, proposer boost and a
late import run end to end across the upgrade (F = 5, minimal, BLS off).
fork_choice-format vector; where a proposer is asked, the checks carry
`get_proposer_head`.

- 2a: epoch F - 1 has no block; the head is in F - 2 at the end of F - 1
  and at F's first slots (the is_head_weak guard's case). Its vector's
  get_proposer_head check at F's first slot is what fails without the guard;
  the pytest run passes either way, since the harness records the assertion.
- 2b: the same calls with a block in every slot of F - 1.
- 3-k: the block of slot k is late and slot k's committee votes for its
  parent; the proposer of k + 1 asks get_proposer_head. Then a timely block
  of k + 1 on the parent (the reorg): does it get proposer boost, and is it
  the head?
- 3-eq: the proposer of F's last Heze slot equivocates; the proposer at F
  asks get_proposer_head, then builds on the parent.
- 4: node O sees every block on time; node L sees F - 1's last block only at
  slot F, after the upgrade tick and after its fast confirmation; node L2
  sees it only at slot 1 of F, after F's first block was refused. Only L
  emits a vector.
"""

from eth_utils import encode_hex

from eth_consensus_specs.test.context import (
    ForkMeta,
    never_bls,
    with_fork_metas,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import HEZE, MINIMAL, PQ
from eth_consensus_specs.test.helpers.pq.upgrade_scenarios import (
    attempt,
    Chain,
    FORK_EPOCH,
    h,
    Node,
    OVERRIDES,
    prepare,
    run_slots,
)

FORK_META = [ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=FORK_EPOCH)]
LATE_MS = 4000  # into the slot: after the attestation deadline (1.5 s on minimal)


def proposer_line(node, slot, emit=True, detail=False):
    """What a proposer of ``slot`` sees: is_head_weak and get_proposer_head."""
    sp, store = node.sp(), node.store
    head = node.head()
    head_slot = int(store.blocks[head.root].slot)
    weak, err = attempt(lambda: sp.is_head_weak(store, head.root))
    node.log("is_head_weak", f"head@{head_slot} " + (err or str(weak)))
    ph, err2 = attempt(lambda: sp.get_proposer_head(store, head, sp.Slot(slot)))
    if err2:
        node.log("get_proposer_head", err2)
    else:
        node.log(
            "get_proposer_head",
            "head" if ph.root == head.root else f"parent@{int(store.blocks[ph.root].slot)}",
        )
    if detail:
        parent_root = store.blocks[head.root].parent_root
        js = store.checkpoint_states[store.justified_checkpoint]
        parts = {
            "head_late": lambda: sp.is_head_late(store, head.root),
            "ffg_competitive": lambda: sp.is_ffg_competitive(store, head.root, parent_root),
            "finalization_ok": lambda: sp.is_finalization_ok(store, sp.Slot(slot)),
            "proposing_on_time": lambda: sp.is_proposing_on_time(store),
            "parent_strong": lambda: sp.is_parent_strong(store, head.root),
            "proposer_equivocation": lambda: sp.is_proposer_equivocation(store, head.root),
            "head_weight": lambda: int(sp.get_attestation_score(store, head, js)) // 10**9,
            "head_threshold": lambda: (
                int(sp.calculate_committee_fraction(js, sp.config.REORG_HEAD_WEIGHT_THRESHOLD))
                / 10**9
            ),
            "parent_weight": lambda: (
                int(sp.get_attestation_score(store, node.pending(parent_root), js)) // 10**9
            ),
            "parent_threshold": lambda: (
                int(sp.calculate_committee_fraction(js, sp.config.REORG_PARENT_WEIGHT_THRESHOLD))
                / 10**9
            ),
        }
        for key, fn in parts.items():
            value, e = attempt(fn)
            node.log(key, e or value)
    if emit:
        node.checks({} if err2 else {"get_proposer_head": encode_hex(ph.root)})
    return None if err2 else ph


# ---------------------------------------------------------------- scenario 2


def guard_scenario(label, spec, post_spec, state, pre_tag, last_block_before):
    post, anchor_block = prepare(spec, post_spec, state)
    chain = Chain(spec, post, state.copy())
    node = Node(label, "node", spec, post, state, anchor_block, pre_tag, fcr=True)
    node.emit_fcr = False
    fork_slot = int(spec.compute_start_slot_at_epoch(FORK_EPOCH))
    blocks = set(range(1, last_block_before + 1)) | set(range(fork_slot, fork_slot + 8))

    def hook(slot, phase, n, signed=None):
        if phase == "before_fcr" and fork_slot - 2 <= slot <= fork_slot + 2:
            proposer_line(n, slot)

    run_slots(
        [node], chain, 1, fork_slot + 3, block_slots=blocks, hook=hook, log_from=fork_slot - 2
    )
    yield "config_overrides", "meta", OVERRIDES
    yield from node.artefacts()


@with_fork_metas(FORK_META)
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_2a_empty_f_minus_1(state, fork_epoch, spec, post_spec, pre_tag, post_tag):
    last = spec.compute_start_slot_at_epoch(FORK_EPOCH - 2) + 5
    yield from guard_scenario("2a", spec, post_spec, state, pre_tag, last)


@with_fork_metas(FORK_META)
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_2b_full_f_minus_1(state, fork_epoch, spec, post_spec, pre_tag, post_tag):
    last = spec.compute_start_slot_at_epoch(FORK_EPOCH) - 1
    yield from guard_scenario("2b", spec, post_spec, state, pre_tag, last)


# ---------------------------------------------------------------- scenario 3


def late_head_scenario(label, spec, post_spec, state, pre_tag, k, equivocate=False):
    """
    Block k is late (or, with ``equivocate``, its proposer sends two timely
    blocks) and slot k's committee votes for its parent. At k + 1 the
    proposer asks get_proposer_head, then a timely block on the parent
    arrives.
    """
    post, anchor_block = prepare(spec, post_spec, state)
    chain = Chain(spec, post, state.copy())
    node = Node(label, "node", spec, post, state, anchor_block, pre_tag, fcr=False)
    fork_slot = int(spec.compute_start_slot_at_epoch(FORK_EPOCH))
    box = {}

    def hook(slot, phase, n, signed=None):
        if phase == "after" and slot == k - 1:
            box["pre"] = chain.copy()
            box["parent"] = n.head().root
        if phase == "block" and slot == k:
            if equivocate:
                n.add_block(signed, pre=slot < fork_slot)
                twin = box["pre"].copy().block(k, graffiti=b"twin")
                n.add_block(twin, pre=slot < fork_slot)
                n.log(
                    "equivocation",
                    f"{h(signed.message.hash_tree_root())} {h(twin.message.hash_tree_root())}",
                )
            else:
                n.tick(k, offset_ms=LATE_MS)
                n.add_block(signed, pre=slot < fork_slot)
            return False

    run_slots(
        [node],
        chain,
        1,
        k,
        hook=hook,
        log_from=k,
        vote_root_fn=lambda s: box["parent"] if s == k else None,
    )
    node.tick(k + 1)
    for attestation in chain.votes(k, None, box["parent"]):
        node.attest(attestation)
    node.state_line()
    proposer_line(node, k + 1, detail=True)
    # The proposer of k + 1 builds on the parent anyway, on time
    reorg = box["pre"].block(k + 1, graffiti=b"reorg")
    node.add_block(reorg, pre=k + 1 < fork_slot)
    root = reorg.message.hash_tree_root()
    node.log("reorg_block_boosted", node.store.proposer_boost_root == root)
    node.log("reorg_block_is_head", node.head().root == root)
    node.state_line()
    node.checks()
    yield "config_overrides", "meta", OVERRIDES
    yield from node.artefacts()


def _late(k_offset, equivocate=False):
    @with_fork_metas(FORK_META)
    @with_presets([MINIMAL], reason="too slow")
    @never_bls
    def test(state, fork_epoch, spec, post_spec, pre_tag, post_tag):
        k = int(spec.compute_start_slot_at_epoch(FORK_EPOCH)) + k_offset
        label = f"3-{'eq' if equivocate else 'k'}{k_offset:+d}"
        yield from late_head_scenario(label, spec, post_spec, state, pre_tag, k, equivocate)

    return test


# k relative to F's first slot; the proposer asks at k + 1
test_3_late_k_minus_2 = _late(-2)  # asks at F - 1's last slot (Heze)
test_3_late_k_minus_1 = _late(-1)  # asks at F's first slot
test_3_late_k_0 = _late(0)  # asks at F + 1 slot
test_3_late_k_1 = _late(1)
test_3_late_k_7 = _late(7)  # asks at F + 1's first slot (J reaches F)
test_3_late_k_8 = _late(8)
test_3_late_k_9 = _late(9)
test_3_equivocation_k_minus_1 = _late(-1, equivocate=True)


# ---------------------------------------------------------------- scenario 4


@with_fork_metas(FORK_META)
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_4_late_import(state, fork_epoch, spec, post_spec, pre_tag, post_tag):
    post, anchor_block = prepare(spec, post_spec, state)
    chain = Chain(spec, post, state.copy())
    fork_slot = int(spec.compute_start_slot_at_epoch(FORK_EPOCH))
    last_heze = fork_slot - 1

    def no_tag(x):
        return x

    o = Node("4", "O", spec, post, state, anchor_block, no_tag)
    late = Node("4", "L", spec, post, state, anchor_block, pre_tag)
    late.emit_fcr = False
    late2 = Node("4", "L2", spec, post, state, anchor_block, no_tag)
    box = {}

    def hook(slot, phase, n, signed=None):
        if phase == "before_fcr" and slot in (fork_slot, fork_slot + 1):
            proposer_line(n, slot, emit=n is late)
        elif phase == "before_fcr" and n is late and slot >= fork_slot - 16:
            # Head, justified and finalized every slot from F - 2, so the
            # vector pins justification reaching F after the late import
            n.checks()
        if phase != "block":
            return None
        if slot == last_heze and n is not o:
            box["late"] = signed
            return False
        if slot == fork_slot and n is late:
            n.add_block(box["late"], pre=True)
        if slot == fork_slot and n is late2:
            n.add_block(signed, pre=False)  # parent unknown: refused
            box["f"] = signed
            return False
        if slot == fork_slot + 1 and n is late2:
            n.add_block(box["late"], pre=True)
            n.add_block(box["f"], pre=False)
        return None

    run_slots([o, late, late2], chain, 1, fork_slot + 12, hook=hook, log_from=fork_slot - 2)
    for n in (late, late2):
        same_cp = all(
            n.store.checkpoint_states.get(cp) is not None
            and n.store.checkpoint_states[cp].hash_tree_root() == st.hash_tree_root()
            for cp, st in o.store.checkpoint_states.items()
            if cp in n.store.checkpoint_states
        )
        missing = [
            int(cp.epoch) for cp in o.store.checkpoint_states if cp not in n.store.checkpoint_states
        ]
        same_uj = all(
            n.store.unrealized_justifications.get(r) == uj
            for r, uj in o.store.unrealized_justifications.items()
        )
        n.log("same_checkpoint_states_as_O", f"{same_cp} missing_epochs={missing}")
        n.log("same_unrealized_justifications_as_O", same_uj)
        n.log(
            "same_block_states_as_O",
            all(
                n.store.block_states[r].hash_tree_root() == s.hash_tree_root()
                for r, s in o.store.block_states.items()
            ),
        )
        assert n.reorged_confirmations() == []
    assert o.reorged_confirmations() == []
    yield "config_overrides", "meta", OVERRIDES
    yield from late.artefacts()
