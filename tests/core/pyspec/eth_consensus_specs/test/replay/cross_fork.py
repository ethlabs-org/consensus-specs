"""
A fork-choice node whose store spans the Heze -> Izar upgrade, and a recorder
of every BLS and XMSS verification.

The node keeps one store and dispatches by fork the way a client does: a
pre-fork block or envelope is handled by Heze code against its Heze state, a
post-fork one by Izar code, and the parent state of the first post-fork block
is upgraded when processing reaches the fork slot.
"""

import inspect
from contextlib import contextmanager

from eth_consensus_specs.test.context import get_copy_of_spec
from eth_consensus_specs.utils import bls, xmss

BLS_VERIFIERS = ("Verify", "AggregateVerify", "FastAggregateVerify")


class Recorder:
    """
    Every call to a BLS or XMSS verifier, with the spec function that made it
    and the label of the event being processed.
    """

    def __init__(self):
        self.calls = []
        self.label = None

    def wrap(self, module, name, kind):
        original = getattr(module, name)

        def wrapper(*args, **kw):
            caller = inspect.stack()[1]
            spec_module = caller.frame.f_globals.get("__name__", "")
            self.calls.append((self.label, kind, name, caller.function, spec_module))
            return original(*args, **kw)

        return original, wrapper

    @contextmanager
    def active(self):
        patches = [(bls, n, "bls") for n in BLS_VERIFIERS] + [(xmss, "Verify", "xmss")]
        saved = []
        for module, name, kind in patches:
            original, wrapper = self.wrap(module, name, kind)
            saved.append((module, name, original))
            setattr(module, name, wrapper)
        try:
            yield self
        finally:
            for module, name, original in saved:
                setattr(module, name, original)

    def of(self, kind, labels=None):
        return [c for c in self.calls if c[1] == kind and (labels is None or c[0] in labels)]


def _upgrade_in_place(state, upgraded):
    """Make ``state`` the upgraded state, keeping its identity."""
    state.__class__ = type(upgraded)
    state.__dict__.clear()
    state.__dict__.update(upgraded.__dict__)
    object.__setattr__(state, "__pydantic_fields_set__", set(upgraded.__pydantic_fields_set__))
    object.__setattr__(state, "_root_memo", None)
    object.__setattr__(state, "_version", 0)


class CrossForkNode:
    """
    A node that follows ``chain``'s blocks from an anchor, across the fork.
    """

    def __init__(self, chain, anchor_state, anchor_block):
        self.chain = chain
        pre, post = chain.pre, chain.post
        self.pre = pre
        self.post = post = get_copy_of_spec(post)
        fork_slot = chain.fork_slot

        izar_process_slots = post.process_slots
        izar_state_transition = post.state_transition
        izar_verify_envelope = post.verify_execution_payload_envelope

        def process_slots(state, slot):
            if isinstance(state, pre.BeaconState):
                if slot < fork_slot:
                    pre.process_slots(state, slot)
                    return
                if state.slot < fork_slot:
                    pre.process_slots(state, fork_slot)
                _upgrade_in_place(state, chain.upgrade(state.copy()))
                if state.slot < slot:
                    izar_process_slots(state, slot)
                return
            izar_process_slots(state, slot)

        def state_transition(state, signed_block, validate_result=True):
            if signed_block.message.slot < fork_slot:
                pre.state_transition(state, signed_block, validate_result)
                return
            izar_state_transition(state, signed_block, validate_result)

        # The execution layer is out of scope: payloads are synthetic, so the
        # engine accepts them. Consensus checks, signatures included, all run.
        engine = pre.NoopExecutionEngine()

        def verify_execution_payload_envelope(state, signed_envelope, execution_engine):
            # An envelope is verified by the code of its block's fork
            if isinstance(state, pre.BeaconState):
                pre.verify_execution_payload_envelope(state, signed_envelope, engine)
                return
            izar_verify_envelope(state, signed_envelope, engine)

        post.process_slots = process_slots
        post.state_transition = state_transition
        post.verify_execution_payload_envelope = verify_execution_payload_envelope

        anchor_spec = chain.spec_of(anchor_state)
        store = anchor_spec.get_forkchoice_store(anchor_state, anchor_block)
        if anchor_spec is pre:
            # One store for the whole run, in the post-fork type
            fields = {name: getattr(store, name) for name in store.__dataclass_fields__}
            store = post.Store(**fields)
        self.store = store

    def spec_for_slot(self, slot):
        return self.pre if slot < self.chain.fork_slot else self.post

    def tick(self, slot):
        spec = self.spec_for_slot(slot)
        time_ms = spec.compute_time_at_slot_ms(self.store.genesis_time_ms, slot)
        if time_ms > self.store.time_ms:
            spec.on_tick(self.store, time_ms)

    def on_block(self, signed_block):
        slot = signed_block.message.slot
        self.tick(slot)
        self.spec_for_slot(slot).on_block(self.store, signed_block)

    def on_envelope(self, signed_envelope, at_slot):
        """Deliver an envelope when the node's clock reads ``at_slot``."""
        self.tick(at_slot)
        self.spec_for_slot(at_slot).on_execution_payload_envelope(self.store, signed_envelope)

    def head(self):
        node = self.post.get_head(self.store)
        return node.root if hasattr(node, "root") else node
