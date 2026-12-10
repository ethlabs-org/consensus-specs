"""
The proposer of the last slot before the upgrade sends two timely blocks. The proposer of the
upgrade epoch's first slot builds on the head, as get_proposer_head returns it
there, and its block is boosted and becomes the head. Variants by the order of
the equivocating blocks' roots: ground, the equivocator grinds one root to
start with 0xff; luck, the honest block of the upgrade epoch F has the highest
root.
"""

from eth_utils import encode_hex

from eth_consensus_specs.test.context import ForkMeta, never_bls, with_fork_metas, with_presets
from eth_consensus_specs.test.helpers.constants import HEZE, MINIMAL, PQ
from eth_consensus_specs.test.helpers.pq.upgrade_scenarios import (
    attempt,
    Chain,
    config_part,
    FORK_EPOCH,
    h,
    Node,
    prepare,
)

FORK_META = [ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=FORK_EPOCH)]
LAST_SLOT = 8 * (
    FORK_EPOCH + 3
)  # first slot of F + 3: the justified and finalized checkpoints settle for F + 2


def out(*parts):
    """Observations are recorded as checks, not printed."""


class FNode(Node):
    def log(self, key, value):
        out(self.scenario, self.name, self.slot(), key, value)


class World:
    """Every block's post-state and the attestation pool, shared by views."""

    def __init__(self, spec, post, state, anchor_block):
        self.spec, self.post = spec, post
        self.fork_slot = int(spec.compute_start_slot_at_epoch(FORK_EPOCH))
        root = anchor_block.hash_tree_root()
        self.chains = {root: Chain(spec, post, state.copy())}
        self.included = {root: set()}
        self.blocks = {root: anchor_block}
        self.signed = {}
        self.pool = []

    def proposer(self, parent_root, slot):
        c = self.chains[parent_root].copy()
        c.advance(slot)
        return int(c.sp().get_beacon_proposer_index(c.state))

    def _includable(self, parent_root, slot):
        c = self.chains[parent_root].copy()
        c.advance(slot)
        sp, st = c.sp(), c.state
        cur = int(sp.get_current_epoch(st))
        chosen = []
        for a in sorted(self.pool, key=lambda a: -int(a.data.slot)):
            t = int(a.data.target.epoch)
            if bytes(a.hash_tree_root()) in self.included[parent_root]:
                continue
            if (slot < self.fork_slot) != (t < FORK_EPOCH):
                continue  # a PQ block cannot include a target before F
            if int(a.data.slot) >= slot or t not in (cur, cur - 1):
                continue
            src = st.current_justified_checkpoint if t == cur else st.previous_justified_checkpoint
            if a.data.source != src:
                continue
            if int(sp.compute_start_slot_at_epoch(t)) >= int(st.slot):
                continue
            if a.data.target.root != sp.get_block_root(st, t):
                continue
            chosen.append(a)
        limit = int(getattr(sp, "MAX_ATTESTATIONS_ELECTRA", 8))
        return chosen[:limit]

    def build(self, parent_root, slot, graffiti=b"", grind=None):
        """A block of ``slot`` on ``parent_root``; ``grind(root)`` keeps
        changing the graffiti until it returns True."""
        atts = self._includable(parent_root, slot)
        n = 0
        while True:
            g = graffiti + (b"%d" % n if grind else b"")
            c = self.chains[parent_root].copy()
            signed, err = attempt(lambda c=c, atts=atts, g=g: c.block(slot, atts, graffiti=g))
            if err:  # fall back to an empty block
                atts = []
                continue
            root = signed.message.hash_tree_root()
            if grind is None or grind(root):
                break
            n += 1
        self.chains[root] = c
        self.blocks[root] = signed.message
        self.signed[root] = signed
        self.included[root] = self.included[parent_root] | {bytes(a.hash_tree_root()) for a in atts}
        return signed, n

    def votes(self, head_root, slot, voters):
        if not voters:
            return []
        c = self.chains[head_root].copy()
        c.advance(slot)  # upgrades a Heze head's state at F, as a voter's client does
        atts = c.votes(slot, voters, head_root)
        self.pool += atts
        return atts

    def canonical(self, head_root):
        roots, r = [], head_root
        while r in self.blocks and int(self.blocks[r].slot) > 0:
            roots.append(r)
            r = self.blocks[r].parent_root
        return roots


def node_line(n, tag=""):
    s = n.store
    head = n.head()
    n.log(
        "store" + tag,
        f"head {int(s.blocks[head.root].slot)} {h(head.root)} "
        f"justified {int(s.justified_checkpoint.epoch)} finalized {int(s.finalized_checkpoint.epoch)} "
        f"UJ {int(s.unrealized_justified_checkpoint.epoch)} boost {h(s.proposer_boost_root)}",
    )


def ask_proposer(n, slot):
    sp = n.sp()
    head = n.head()
    ph, err = attempt(lambda: sp.get_proposer_head(n.store, head, sp.Slot(slot)))
    if err:
        n.log("get_proposer_head", err)
        return head.root
    if ph.root != head.root:
        n.log("get_proposer_head", f"parent@{int(n.store.blocks[ph.root].slot)} {h(ph.root)}")
    return ph.root


def summary(label, n, world, honest, last_slot):
    head = n.head().root
    canon = world.canonical(head)
    canon_slots = sorted(int(world.blocks[r].slot) for r in canon)
    orphans = sorted(
        (int(b.slot), h(r), "honest" if int(b.proposer_index) in honest else "adversary")
        for r, b in world.blocks.items()
        if r not in canon and int(b.slot) > 0 and r in n.store.blocks
    )
    fs = world.fork_slot
    empty = [s for s in range(fs - 8, min(last_slot, fs + 24)) if s not in canon_slots]
    n.log("canonical_missing_slots", empty)
    n.log("orphaned_blocks", orphans)


def equivocation_before_upgrade(label, spec, post_spec, state, pre_tag, mode):
    post, anchor_block = prepare(spec, post_spec, state)
    world = World(spec, post, state, anchor_block)
    fs = world.fork_slot
    eq_slot = fs - 1
    n = FNode(label, "N", spec, post, state, anchor_block, pre_tag, fcr=False)
    validators = set(range(len(state.validators)))
    pending = []
    honest = validators
    for slot in range(1, LAST_SLOT + 1):
        n.tick(slot)
        for a in pending:
            n.attest(a)
        if slot >= eq_slot:
            node_line(n)
        if slot == eq_slot:
            parent = n.head().root
            adv = world.proposer(parent, slot)
            honest = validators - {adv}
            grind_a = (lambda r: bytes(r)[0] == 0xFF) if mode == "ground" else None
            a, tries = world.build(parent, slot, b"39a", grind_a)
            b, _ = world.build(parent, slot, b"39b")
            n.add_block(a, pre=True)
            n.add_block(b, pre=True)
            ra, rb = a.message.hash_tree_root(), b.message.hash_tree_root()
            n.log("equivocation", f"proposer {adv} 39a {h(ra)} 39b {h(rb)} grind_tries {tries}")
            n.checks()
        else:
            if slot == eq_slot + 1:
                n.log(
                    "is_proposer_equivocation",
                    n.sp().is_proposer_equivocation(n.store, n.head().root),
                )
            head_root = n.head().root
            parent = ask_proposer(n, slot) if slot >= fs - 2 else head_root
            if slot == fs:
                assert parent == head_root
            if slot == fs:
                # What the proposer of F asked, checked before its block arrives
                n.checks({"get_proposer_head": encode_hex(parent)})
            grind = None
            if mode == "luck" and slot == fs:
                top = max(bytes(r) for r, b in world.blocks.items() if int(b.slot) == eq_slot)
                grind = lambda r, top=top: bytes(r) > top  # noqa: E731
            signed, _ = world.build(parent, slot, b"honest", grind)
            n.add_block(signed, pre=slot < fs)
            if slot == fs:
                root = signed.message.hash_tree_root()
                # The proposer of F builds on the head, and its block is boosted
                assert parent == n.store.blocks[root].parent_root
                assert n.store.proposer_boost_root == root
                assert n.head().root == root
                n.log(
                    "block_F",
                    f"{h(root)} parent {int(world.blocks[parent].slot)} "
                    f"boosted {n.store.proposer_boost_root == root} "
                    f"head {n.head().root == root}",
                )
        if slot >= eq_slot:
            node_line(n, "_after_block")
        if eq_slot <= slot <= fs + 9 or slot % 8 == 0:
            n.checks()
        pending = world.votes(n.head().root, slot, honest)
    summary(label, n, world, honest, LAST_SLOT)
    n.checks()
    yield config_part(post)
    yield from n.artefacts()


def _equivocation_before_upgrade(mode):
    @with_fork_metas(FORK_META)
    @with_presets([MINIMAL], reason="too slow")
    @never_bls
    def test(state, fork_epoch, spec, post_spec, pre_tag, post_tag):
        yield from equivocation_before_upgrade(mode, spec, post_spec, state, pre_tag, mode)

    return test


test_equivocation_before_upgrade_ground = _equivocation_before_upgrade("ground")
test_equivocation_before_upgrade_luck = _equivocation_before_upgrade("luck")
