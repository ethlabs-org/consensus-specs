"""
Scenarios that run fork choice and fast confirmation across the upgrade. A
`Node` is one fork-choice store that runs Heze handlers before the first tick of the upgrade epoch F and
PQ handlers from then on, as a node that crosses the upgrade does. Each slot it
ticks, takes the previous slot's votes from gossip, runs fast confirmation, and
then takes the slot's block, recording every step in fork_choice format.
"""

from eth_utils import encode_hex

from eth_consensus_specs.test.context import get_copy_of_spec, spec_with_config_overrides
from eth_consensus_specs.test.helpers.attestations import (
    build_attestation_data,
    get_valid_attestations_at_slot,
)
from eth_consensus_specs.test.helpers.block import build_empty_block, sign_block
from eth_consensus_specs.test.helpers.fast_confirmation import output_fast_confirmation_checks
from eth_consensus_specs.test.helpers.fork_choice import (
    get_attestation_file_name,
    get_basic_store_checks,
    get_block_file_name,
    get_genesis_forkchoice_store_and_block,
)
from eth_consensus_specs.test.helpers.pq.attestations import get_single_attestations
from eth_consensus_specs.test.helpers.pq.fork import (
    enable_cross_fork_dispatch,
    register_xmss_pubkeys,
)

FORK_EPOCH = 5
# 64 validators, all registered: core 0-31, orbit 16 of 32-63
OVERRIDES = {"PQ_FORK_EPOCH": FORK_EPOCH, "CORE_SIZE": 32, "ORBIT_SIZE": 16}


def h(root):
    return encode_hex(root)[2:10]


def out(*parts):
    """Observations are recorded as checks, not printed."""


def attempt(fn):
    """Run fn; return (value, None) or (None, 'AssertionError ...')."""
    try:
        return fn(), None
    except AssertionError as error:
        return None, f"AssertionError {error!r}"[:120]


def config_part(post):
    """The per-case config.yaml part, as the other test generators emit overridden configs."""
    return "config", "cfg", spec_with_config_overrides(get_copy_of_spec(post), OVERRIDES)[1]


def prepare(spec, post_spec, state):
    post, _ = spec_with_config_overrides(get_copy_of_spec(post_spec), OVERRIDES)
    enable_cross_fork_dispatch(spec, post)
    register_xmss_pubkeys(spec, state)
    _, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    return post, anchor_block


class Chain:
    """One branch's state, Heze before the upgrade and PQ from it."""

    def __init__(self, spec, post, state):
        self.spec, self.post, self.state = spec, post, state
        self.fork_slot = spec.compute_start_slot_at_epoch(FORK_EPOCH)

    def copy(self):
        return Chain(self.spec, self.post, self.state.copy())

    def is_pq(self):
        return self.state.fork.current_version == self.post.config.PQ_FORK_VERSION

    def sp(self):
        return self.post if self.is_pq() else self.spec

    def advance(self, slot):
        """Process empty slots up to ``slot``, upgrading at F."""
        if not self.is_pq() and slot >= self.fork_slot:
            if self.state.slot < self.fork_slot:
                self.spec.process_slots(self.state, self.fork_slot)
            self.state = self.post.upgrade_to_pq(self.state)
        if self.state.slot < slot:
            self.sp().process_slots(self.state, slot)

    def block(self, slot, attestations=(), graffiti=b""):
        self.advance(slot)
        sp = self.sp()
        block = build_empty_block(sp, self.state, slot=slot)
        block.body.graffiti = graffiti.ljust(32, b"\x00")
        for attestation in attestations:
            block.body.attestations.append(attestation)
        sp.process_block(self.state, block)
        block.state_root = self.state.hash_tree_root()
        return sign_block(sp, self.state, block)

    def votes(self, slot, voters=None, root=None):
        """The votes of slot ``slot`` by ``voters`` (all if None) for ``root``
        (this chain's head if None), as on-chain attestations."""
        st = self.state
        if st.slot < slot:
            st = st.copy()
            self.sp().process_slots(st, slot)
        if self.is_pq():
            data = build_attestation_data(self.post, st, slot, 0, beacon_block_root=root)
            singles = []
            epoch = self.post.compute_epoch_at_slot(slot)
            for ci in range(self.post.get_committee_count_per_slot(st, epoch)):
                singles += get_single_attestations(
                    self.post, st, data, self.post.CommitteeIndex(ci), voters
                )
            return list(self.post.compute_block_attestations(st, singles, [])) if singles else []

        def fn(_slot, _index, committee):
            return committee if voters is None else {v for v in committee if v in voters}

        return get_valid_attestations_at_slot(
            st, self.spec, slot, participation_fn=fn, beacon_block_root=root
        )

    def core(self, epoch):
        return {int(i) for i in self.post.get_attesting_set(self.state, epoch).core}


class Node:
    def __init__(self, scenario, name, spec, post, anchor_state, anchor_block, pre_tag, fcr=True):
        self.scenario, self.name = scenario, name
        self.spec, self.post = spec, post
        self.pre_tag = pre_tag
        self.store = post.get_forkchoice_store(anchor_state.copy(), anchor_block)
        self.fcr = spec.get_fast_confirmation_store(self.store) if fcr else None
        self.fork_slot = spec.compute_start_slot_at_epoch(FORK_EPOCH)
        self.steps = []
        self.parts = [("anchor_state", anchor_state.copy()), ("anchor_block", anchor_block)]
        self.confirmed = []  # (slot, root) of every confirmed root seen
        self.emit_fcr = fcr

    # -- helpers
    def slot(self):
        return int(self.spec.get_current_slot(self.store))

    def sp(self):
        return self.post if self.slot() >= self.fork_slot else self.spec

    def log(self, key, value):
        out(self.scenario, self.name, self.slot(), key, value)

    def head(self):
        return self.sp().get_head(self.store)

    def pending(self, root=None):
        return self.sp().ForkChoiceNode(
            root=root or self.head().root, payload_status=self.sp().PAYLOAD_STATUS_PENDING
        )

    # -- steps
    def tick(self, slot, offset_ms=0):
        sp = self.post if slot >= self.fork_slot else self.spec
        time_ms = sp.compute_time_at_slot_ms(self.store.genesis_time_ms, slot) + offset_ms
        sp.on_tick(self.store, time_ms)
        self.steps.append({"tick": int(sp.milliseconds_to_seconds(time_ms))})

    def attest(self, attestation):
        sp = self.sp()
        if sp is self.post and not isinstance(attestation, self.post.Attestation):
            # A step after the first tick of F is a PQ object, even for an
            # earlier slot (fork_choice format note)
            attestation = self.post.Attestation(
                aggregation_bits=attestation.aggregation_bits,
                data=attestation.data,
                committee_bits=attestation.committee_bits,
                signature=self.post.XMSSSignatures(
                    data=b"\x00"
                    * (
                        sum(1 for bit in attestation.aggregation_bits if bit)
                        * self.post.XMSS_SIGNATURE_SIZE
                    )
                ),
            )
        name = get_attestation_file_name(attestation)
        self.parts.append((name, attestation))
        _, err = attempt(lambda: sp.on_attestation(self.store, attestation, is_from_block=False))
        step = {"attestation": name}
        if err:
            step["valid"] = False
        self.steps.append(step)
        return err is None

    def add_block(self, signed, pre):
        if pre:
            self.pre_tag(signed)
        sp = self.sp()
        name = get_block_file_name(signed)
        self.parts.append((name, signed))
        _, err = attempt(lambda: sp.on_block(self.store, signed))
        step = {"block": name}
        if err:
            step["valid"] = False
            self.log("on_block", f"{signed.message.slot} {err}")
        self.steps.append(step)
        if err is None:
            # An on_block step implies receiving the block's attestations; a
            # rejected one is ignored, as the fork_choice format expects of a test runner
            rejected = 0
            for attestation in signed.message.body.attestations:
                _, e = attempt(
                    lambda a=attestation: sp.on_attestation(self.store, a, is_from_block=True)
                )
                rejected += e is not None
            if rejected:
                self.log("block_attestations_rejected", f"{signed.message.slot} {rejected}")
        return err is None

    def checks(self, extra=None):
        checks = get_basic_store_checks(self.sp(), self.store)
        if extra:
            checks.update(extra)
        self.steps.append({"checks": checks})

    def fast_confirm(self):
        """Run on_fast_confirmation and record what it did."""
        sp = self.sp()
        _, err = attempt(lambda: sp.on_fast_confirmation(self.fcr))
        if err:
            self.log("fcr", err)
            self.fcr_failed = True
            return
        root = self.fcr.confirmed_root
        self.confirmed.append((self.slot(), root))
        self.log("confirmed", f"{int(self.store.blocks[root].slot)} {h(root)}")
        if self.emit_fcr:
            output_fast_confirmation_checks(sp, self.fcr, self.steps)

    def state_line(self):
        head = self.head()
        s = self.store
        self.log(
            "store",
            f"head {int(s.blocks[head.root].slot)} {h(head.root)} "
            f"J {int(s.justified_checkpoint.epoch)} Fin {int(s.finalized_checkpoint.epoch)} "
            f"UJ {int(s.unrealized_justified_checkpoint.epoch)} "
            f"boost {h(s.proposer_boost_root)}",
        )

    def ffg_line(self):
        sp = self.sp()
        for name in (
            "compute_honest_ffg_support_for_current_target",
            "will_no_conflicting_checkpoint_be_justified",
            "will_current_target_be_justified",
        ):
            value, err = attempt(lambda n=name: getattr(sp, n)(self.store))
            self.log(name, err or (int(value) if not isinstance(value, bool) else value))

    def reorged_confirmations(self):
        """Confirmed roots that are not ancestors of the current head."""
        head = self.pending()
        bad = []
        for slot, root in self.confirmed:
            if not self.sp().is_ancestor(self.store, head, self.pending(root)):
                bad.append((slot, h(root)))
        return sorted(set(bad))

    def artefacts(self):
        return self.parts + [("steps", self.steps)]


def run_slots(
    nodes,
    chain,
    first,
    last,
    voters_fn=lambda s: None,
    block_slots=None,
    hook=None,
    log_from=None,
    vote_root_fn=lambda s: None,
):
    """
    Drive one chain and the nodes that follow it from ``first`` to ``last``.
    Each slot: tick, gossip the previous slot's votes, fast confirmation,
    then the slot's block (with those votes), then this slot's votes.
    ``hook(slot, phase)`` may deliver extra steps per node.
    """
    pending = []
    log_from = first if log_from is None else log_from
    for slot in range(first, last + 1):
        for node in nodes:
            node.tick(slot)
            for attestation in pending:
                node.attest(attestation)
            if hook:
                hook(slot, "before_fcr", node)
            if node.fcr is not None:
                node.fast_confirm()
            if slot >= log_from:
                node.state_line()
        if block_slots is None or slot in block_slots:
            # A PQ block cannot include a vote whose target is before F
            includable = [
                a for a in pending if (slot < chain.fork_slot) == (a.data.target.epoch < FORK_EPOCH)
            ]
            signed = chain.block(slot, includable)
            for node in nodes:
                if hook and hook(slot, "block", node, signed) is False:
                    continue
                node.add_block(signed, pre=slot < chain.fork_slot)
        else:
            chain.advance(slot)
        voters = voters_fn(slot)
        pending = chain.votes(slot, voters, vote_root_fn(slot)) if voters != set() else []
        if hook:
            for node in nodes:
                hook(slot, "after", node)
    return pending
