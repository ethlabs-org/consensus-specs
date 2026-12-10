"""
Late siblings of the honest tail of the epoch before the upgrade (RC128,
RC136; pq-cl investigations/reviews/f-weights-trial.md and
f-weights-second.md, whose harness this is).

Minimal preset, 64 validators at 32..71 ETH, CORE_SIZE 32, ORBIT_SIZE 16,
F = 5. Slots 1..36 are a common prefix with every vote on time and in blocks.
The attacker proposes 37 and 38 and builds B37 and B38 on 36, withheld. The
honest chain skips 37 and 38 (their voters vote for 36), and A39 on 36 carries
the votes of 36..38, so F-1 is justified on A. B37 and B38 are released at F's
first slot, after its first tick; F0 is built on the head and boosted. From
slot 41 each proposer builds on the head and its slot's committee votes for
it.
"""

from contextlib import contextmanager

from eth_consensus_specs.test.context import get_copy_of_spec, spec_with_config_overrides
from eth_consensus_specs.test.helpers.attestations import get_valid_attestation
from eth_consensus_specs.test.helpers.block import build_empty_block, sign_block
from eth_consensus_specs.test.helpers.execution_payload import (
    build_signed_execution_payload_envelope,
    commit_bid_to_execution_payload,
)
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store_and_block
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.fork import get_registration_pq_data, register_xmss_pubkeys

ETH = 10**9
F = 5
FS = 40  # first slot of F
N = 64


def default_ebs():
    # 32..71 ETH, spread so that the core (the 32 largest) mixes indices
    return {i: 32 + (i * 29) % 40 for i in range(N)}


def addr(owner):
    return bytes([0xAA, owner]) + b"\x00" * 18


class World:
    """Specs, a store and every block built, with its post-state."""

    def __init__(self, spec, post_spec, state, ebs=None, unregistered=(), owner=None):
        # The chain is Heze from genesis: without this, Heze takes every
        # parent payload as one from before its fork and refuses its
        # registration requests
        pre, _ = spec_with_config_overrides(
            get_copy_of_spec(spec), {"GLOAS_FORK_EPOCH": 0, "HEZE_FORK_EPOCH": 0}
        )
        self.pre = spec = pre
        post = get_copy_of_spec(post_spec)
        post, _ = spec_with_config_overrides(
            post, {"PQ_FORK_EPOCH": F, "CORE_SIZE": 32, "ORBIT_SIZE": 16}
        )
        # PQ's fork choice processes blocks from before the upgrade by Heze
        post.heze = pre
        self.post = post
        ebs = ebs or default_ebs()
        owner = owner or {}
        for i, v in enumerate(state.validators):
            v.withdrawal_credentials = (
                spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + addr(owner.get(i, i))
            )
            v.effective_balance = ebs[i] * ETH
            state.balances[i] = ebs[i] * ETH
        register_xmss_pubkeys(spec, state, [i for i in range(N) if i not in set(unregistered)])
        _, anchor = get_genesis_forkchoice_store_and_block(spec, state)
        self.anchor_root = anchor.hash_tree_root()
        self.genesis = state.copy()
        self.store = post.get_forkchoice_store(state, anchor)
        self.states = {self.anchor_root: state.copy()}
        self.blocks = {}
        self.envelopes = {}
        self.names = {self.anchor_root: "genesis"}
        self.anchor = anchor
        self.L = None  # a store that sees nothing before F

    def start_late_importer(self):
        """L: a store anchored at genesis that is off until F's first tick, then
        imports every block made so far (with no votes from before F)."""
        post = self.post
        self.L = post.get_forkchoice_store(self.genesis.copy(), self.anchor)
        post.on_tick(self.L, self.store.time_ms)
        for root, signed in sorted(self.blocks.items(), key=lambda kv: kv[1].message.slot):
            if root in self.store.blocks:
                post.on_block(self.L, signed)
                if root in self.envelopes and root in self.store.payloads:
                    post.on_execution_payload_envelope(self.L, self.envelopes[root])

    def head_L(self):
        return self.name(self.post.get_head(self.L).root) if self.L is not None else None

    # ---- time ------------------------------------------------------------
    def spec_at(self, slot):
        return self.post if slot >= FS else self.pre

    def tick(self, slot, ms=0):
        spec = self.spec_at(slot)
        t = spec.compute_time_at_slot_ms(self.store.genesis_time_ms, slot) + ms
        if t > self.store.time_ms:
            spec.on_tick(self.store, t)
        if self.L is not None and t > self.L.time_ms:
            self.post.on_tick(self.L, t)

    def late_ms(self):
        return int(self.post.get_attestation_due_ms()) + 1

    # ---- states ----------------------------------------------------------
    def state_at(self, root, slot):
        """The chain state of ``root`` processed to ``slot``, PQ from F on."""
        st = self.states[root].copy()
        if slot >= FS and st.fork.current_version != self.post.config.PQ_FORK_VERSION:
            st = self.post.upgrade_state_for_fork_choice(st)
        if st.slot < slot:
            self.spec_at(slot).process_slots(st, slot)
        return st

    # ---- blocks ----------------------------------------------------------
    def build(
        self,
        name,
        parent,
        slot,
        atts=(),
        graffiti=b"",
        requests=None,
        parent_requests=None,
        mutate=None,
    ):
        spec = self.spec_at(slot)
        st = self.states[parent].copy()
        if slot >= FS and st.fork.current_version != self.post.config.PQ_FORK_VERSION:
            st = self.post.upgrade_state_for_fork_choice(st)
        block = build_empty_block(spec, st, slot)
        block.body.graffiti = graffiti.ljust(32, b"\x00")
        if parent_requests is not None:
            bid = block.body.signed_execution_payload_bid.message
            bid.parent_block_hash = st.latest_execution_payload_bid.block_hash
            block.body.parent_execution_requests = parent_requests
        for a in atts:
            block.body.attestations.append(a)
        if mutate is not None:
            mutate(spec, st, block)
        if requests is not None:
            block.body.signed_execution_payload_bid.message.execution_requests_root = (
                spec.hash_tree_root(requests)
            )
            commit_bid_to_execution_payload(spec, st, block, execution_requests=requests)
        if st.slot < slot:
            spec.process_slots(st, slot)
        spec.process_block(st, block)
        block.state_root = st.hash_tree_root()
        signed = sign_block(spec, st, block)
        root = block.hash_tree_root()
        self.states[root] = st
        self.blocks[root] = signed
        self.names[root] = name
        if requests is not None:
            self.envelopes[root] = build_signed_execution_payload_envelope(
                spec, st, root, signed, execution_requests=requests
            )
        return root

    def import_block(self, root):
        signed = self.blocks[root]
        if get_current_slot(self) < FS:
            self.pre.on_block(self.store, signed)
        else:
            self.post.on_block(self.store, signed)
            if self.L is not None:
                self.post.on_block(self.L, signed)

    def import_envelope(self, root):
        spec = self.pre if get_current_slot(self) < FS else self.post
        spec.on_execution_payload_envelope(self.store, self.envelopes[root])
        if self.L is not None:
            self.post.on_execution_payload_envelope(self.L, self.envelopes[root])

    # ---- votes -----------------------------------------------------------
    def committees(self, root, slot):
        st = self.state_at(root, slot)
        spec = self.spec_at(slot)
        epoch = spec.compute_epoch_at_slot(slot)
        return [
            list(spec.get_beacon_committee(st, slot, c))
            for c in range(spec.get_committee_count_per_slot(st, epoch))
        ]

    def attestations(self, root, slot, members=None):
        """The attestations of ``slot`` for ``root``, by ``root``'s chain committees."""
        st = self.state_at(root, slot)
        spec = self.spec_at(slot)
        epoch = spec.compute_epoch_at_slot(slot)
        atts = []
        for c in range(spec.get_committee_count_per_slot(st, epoch)):
            comm = set(spec.get_beacon_committee(st, slot, c))
            part = comm if members is None else comm & set(members)
            if not part:
                continue
            atts.append(
                get_valid_attestation(
                    spec,
                    st,
                    slot=slot,
                    index=c,
                    beacon_block_root=root,
                    filter_participant_set=lambda s, part=part: s & part,
                    signed=False,
                )
            )
        return atts

    def deliver(self, atts, from_block=False):
        for a in atts:
            spec = self.post if a.data.target.epoch >= F else self.pre
            spec.on_attestation(self.store, a, is_from_block=from_block)
            if self.L is not None and a.data.target.epoch >= F:
                self.post.on_attestation(self.L, a, is_from_block=from_block)

    # ---- views -----------------------------------------------------------
    def head(self):
        return self.spec_at(get_current_slot(self)).get_head(self.store)

    def name(self, root):
        return self.names.get(root, root.hex()[:8])

    def weight(self, root):
        spec = self.spec_at(get_current_slot(self))
        node = spec.ForkChoiceNode(root=root, payload_status=spec.PAYLOAD_STATUS_PENDING)
        return int(spec.get_weight(self.store, node)) // ETH

    def score(self, root):
        spec = self.spec_at(get_current_slot(self))
        node = spec.ForkChoiceNode(root=root, payload_status=spec.PAYLOAD_STATUS_PENDING)
        js = self.store.checkpoint_states[self.store.justified_checkpoint]
        return spec.get_attestation_score(self.store, node, js) / ETH

    @contextmanager
    def chain_view(self, chain_root):
        """RC108's chain view: the justified checkpoint state replaced by the
        chain's own checkpoint state of F (the state of ``chain_root``'s
        ancestor at F's start)."""
        post = self.post
        cp = post.Checkpoint(epoch=F, root=post.get_checkpoint_block(self.store, chain_root, F))
        post.store_target_checkpoint_state(self.store, cp)
        key = self.store.justified_checkpoint
        saved = self.store.checkpoint_states[key]
        self.store.checkpoint_states[key] = self.store.checkpoint_states[cp]
        try:
            yield
        finally:
            self.store.checkpoint_states[key] = saved


def get_current_slot(world):
    return int(world.pre.get_current_slot(world.store))


def core_of(post, st, epoch=F):
    return {int(i) for i in post.get_attesting_set(st, epoch).core}


def orbit_of(post, st, epoch=F):
    return {int(i) for i in post.get_attesting_set(st, epoch).orbit}


def eb(st, i):
    return int(st.validators[i].effective_balance) // ETH


# ---- the shared layout -------------------------------------------------------


def build_prefix(w, upto=36, requests_at=None, mutate_at=None):
    """Blocks 1..upto with every vote on time and included in the next block.
    ``requests_at[slot]``: that block's payload carries the requests and the
    next block builds on it full. ``mutate_at[slot]``: a change to the block
    body, such as a slashing."""
    requests_at = dict(requests_at or {})
    mutate_at = mutate_at or {}
    parent = w.anchor_root
    prev_atts = []
    for slot in range(1, upto + 1):
        w.tick(slot)
        w.deliver(prev_atts)
        if callable(requests_at.get(slot)):
            # registration requests: a function of the spec and the parent state
            requests_at[slot] = make_requests(w.pre, requests_at[slot](w.pre, w.states[parent]))
        root = w.build(
            f"h{slot}",
            parent,
            slot,
            atts=prev_atts,
            requests=requests_at.get(slot),
            parent_requests=requests_at.get(slot - 1),
            mutate=mutate_at.get(slot),
        )
        w.import_block(root)
        if root in w.envelopes:
            w.import_envelope(root)
        prev_atts = w.attestations(root, slot)
        parent = root
    return parent, prev_atts


def honest_tail(w, parent, atts, fork, a_requests=None):
    """The honest chain skips fork + 1 and fork + 2 (their voters vote for
    ``parent``) and builds A blocks from fork + 3 to F's last slot before it,
    the first carrying every pending vote and, in its payload, ``a_requests``,
    which the next applies. Returns the first A block, the last, and the last
    slot's votes, delivered at F's first tick by the caller."""
    incl, pending = list(atts), atts
    for slot in (fork + 1, fork + 2):
        w.tick(slot)
        w.deliver(pending)
        pending = w.attestations(parent, slot)
        incl += pending
    first, tip, parent_requests = None, parent, None
    for slot in range(fork + 3, FS):
        w.tick(slot)
        w.deliver(pending)
        requests = a_requests if slot == fork + 3 else None
        root = w.build(
            f"A{slot}", tip, slot, atts=incl, requests=requests, parent_requests=parent_requests
        )
        w.import_block(root)
        if root in w.envelopes:
            w.import_envelope(root)
        first = first or root
        parent_requests = requests
        pending = w.attestations(root, slot)
        incl, tip = pending, root
    return first, tip, pending


def make_requests(spec, registrations=()):
    return spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests(data=list(registrations))
    )


def release_b(w, b37, b38):
    w.import_block(b37)
    if b37 in w.envelopes:
        w.import_envelope(b37)
    w.import_block(b38)


# ---- requests ------------------------------------------------------------------


def consolidation_entries(spec, state, target, sources):
    """Heze registrations of consolidation entries: each source names ``target``."""
    tpk = state.validators[target].pubkey
    return [
        spec.ValidatorPQRegistrationRequest(
            source_address=bytes(state.validators[s].withdrawal_credentials[12:]),
            validator_pubkey=state.validators[s].pubkey,
            pq_data=spec.PQ_CONSOLIDATION_PREFIX + bytes(tpk),
        )
        for s in sources
    ]


def key_registrations(spec, state, indices):
    return [
        spec.ValidatorPQRegistrationRequest(
            source_address=bytes(state.validators[i].withdrawal_credentials[12:]),
            validator_pubkey=state.validators[i].pubkey,
            pq_data=get_registration_pq_data(xmss_pubkeys[i], get_vrf_root(i)),
        )
        for i in indices
    ]


# ---- ancestry ------------------------------------------------------------------


def ancestors(w, root):
    out_ = set()
    while root in w.store.blocks:
        out_.add(root)
        parent = w.store.blocks[root].parent_root
        if parent == root:
            break
        root = parent
    return out_


def branch(w, root, a39, b37):
    seen = ancestors(w, root)
    return "A" if a39 in seen else ("B" if b37 in seen else "common")


def orphaned(w, head_root, since_slot=37):
    seen = ancestors(w, head_root)
    return sorted(
        w.name(r) for r, b in w.store.blocks.items() if b.slot >= since_slot and r not in seen
    )


def run_late_sibling(
    spec,
    post_spec,
    state,
    pick_attackers,
    ebs=None,
    unregistered=(),
    owner=None,
    b37_requests=None,
    requests_at=None,
    end_slot=48,
    fork=36,
    a_requests=None,
):
    """
    Run the layout. ``pick_attackers(info)`` names the members of slot 40's
    committees (on B's chain) that vote for B38; the other members of slot
    40's committees vote for F0. Returns the world, the roots of A39, B37 and
    F0, and the branch ("A" or "B") of the head after each slot's block, by
    slot.
    """
    w = World(spec, post_spec, state, ebs=ebs, unregistered=unregistered, owner=owner)
    p36, atts36 = build_prefix(w, upto=fork, requests_at=requests_at)
    honest_requests = None
    if a_requests is not None:
        honest_requests = make_requests(spec, a_requests(spec, w.states[p36]))
    a39, _, v39 = honest_tail(w, p36, atts36, fork, honest_requests)
    requests = None
    if b37_requests is not None:
        requests = make_requests(spec, b37_requests(spec, w.states[p36]))
    b37 = w.build("B37", p36, fork + 1, requests=requests)
    b38 = w.build("B38", b37, fork + 2, parent_requests=requests)
    w.tick(FS)
    w.deliver(v39)
    release_b(w, b37, b38)
    f0 = w.build("F0", w.head().root, FS)
    w.import_block(f0)
    post = w.post
    info = {
        "comm_a": sorted(i for c in w.committees(f0, FS) for i in c),
        "comm_b": sorted(i for c in w.committees(b38, FS) for i in c),
        "core_a": core_of(post, w.state_at(f0, FS)),
        "core_b": core_of(post, w.state_at(b38, FS)),
        "core_j": core_of(post, w.store.checkpoint_states[w.store.justified_checkpoint]),
        "sb": w.state_at(b38, FS),
    }
    attackers = set(pick_attackers(info))
    assert attackers <= set(info["comm_b"])
    honest = [i for i in info["comm_a"] if i not in attackers]
    votes = w.attestations(b38, FS, members=attackers) + w.attestations(f0, FS, members=honest)
    heads = {FS: branch(w, w.head().root, a39, b37)}
    w.tick(FS + 1)
    w.deliver(votes)
    pending = []
    for slot in range(FS + 1, end_slot):
        w.tick(slot)
        w.deliver(pending)
        head = w.head().root
        st = w.state_at(head, slot)
        proposer = post.get_beacon_proposer_index(st)
        if post.get_validator_xmss_pubkey(st, proposer) != post.XMSSPubkey():
            head = w.build(f"F{slot - FS}", head, slot)
            w.import_block(head)
            head = w.head().root
        heads[slot] = branch(w, head, a39, b37)
        pending = w.attestations(head, slot)
    return w, (a39, b37, f0), heads, info
