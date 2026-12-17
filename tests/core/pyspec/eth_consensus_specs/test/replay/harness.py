"""
Independent replay harness for the switch off BLS: a Heze chain upgraded to
the post-quantum fork and run for several epochs.

The harness drives the specs directly. It builds its own blocks, votes and
signatures, and dispatches by fork the way a client does, so it does not rely
on the PQ test helpers that the spec under test ships with. It reads only
spec functions, the shared test keys, and genesis.

Targets (``REPLAY_TARGET``):

- ``izar``: Heze -> Izar. The bare Izar spec, the base of a minimal Izar.
- ``pq``: Heze -> Izar -> PQ at the same epoch, as upstream pq-orbit ships.

Profiles (``REPLAY_PROFILE``) fix what happens to a validator that did not
register:

- ``exit`` (upstream): exited at the fork, withdrawable after a delay.
- ``freeze`` (V-early): not exited, not slashed, balance kept, no duties.

Crypto: ``xmss.xmss_active`` and ``bls.bls_active`` decide whether signatures
are real. ``crypto(real_xmss=True)`` makes post-fork XMSS real and keeps
pre-fork BLS stubbed. VRF proofs are always real hashes.
"""

import os
from contextlib import contextmanager

from eth_consensus_specs.test.context import (
    fork_epochs_at_genesis,
    get_copy_of_spec,
    spec_with_config_overrides,
)
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR, MINIMAL, PQ
from eth_consensus_specs.test.helpers.execution_payload import (
    build_empty_execution_payload,
    build_empty_post_gloas_execution_payload_bid,
    compute_el_block_hash_for_envelope,
)
from eth_consensus_specs.test.helpers.genesis import create_genesis_state
from eth_consensus_specs.test.helpers.keys import (
    get_vrf_proof,
    get_vrf_root,
    privkeys,
    xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.signatures import (
    get_xmss_privkey,
    XMSS_TEST_LEAF_INDEX,
)
from eth_consensus_specs.test.helpers.specs import spec_targets
from eth_consensus_specs.utils import bls, xmss

TARGET = os.environ.get("REPLAY_TARGET", "izar")
PROFILE = os.environ.get("REPLAY_PROFILE", "exit")
# The fork function and spec name of the post-fork spec, overridable for a
# draft that renames them
POST_FORK = {"izar": IZAR, "pq": PQ}.get(TARGET, TARGET)
FORK_EPOCH_KEYS = [
    k.strip()
    for k in os.environ.get("REPLAY_FORK_EPOCH_KEYS", "IZAR_FORK_EPOCH,PQ_FORK_EPOCH").split(",")
]

ADDRESS = b"\x22" * 20


@contextmanager
def crypto(real_xmss=False, real_bls=False):
    old = (bls.bls_active, xmss.xmss_active)
    bls.bls_active, xmss.xmss_active = real_bls, real_xmss
    try:
        yield
    finally:
        bls.bls_active, xmss.xmss_active = old


def make_specs(fork_epoch, extra_config=None):
    overrides = dict(fork_epochs_at_genesis(HEZE))
    for key in FORK_EPOCH_KEYS:
        overrides[key] = fork_epoch
    overrides.update(extra_config or {})
    targets = spec_targets[MINIMAL]

    def copy(name):
        spec, _ = spec_with_config_overrides(get_copy_of_spec(targets[name]), overrides)
        return spec

    pre = copy(HEZE)
    izar = copy(IZAR)
    post = izar if POST_FORK == IZAR else copy(POST_FORK)
    return pre, izar, post


class Chain:
    """
    One node's view of a chain across the fork: a state, the blocks it
    applied, and the votes waiting for a block.
    """

    def __init__(self, balances, fork_epoch=4, extra_config=None, credentials=None):
        self.pre, self.izar, self.post = make_specs(fork_epoch, extra_config)
        self.fork_epoch = fork_epoch
        self.fork_slot = fork_epoch * self.pre.SLOTS_PER_EPOCH
        self.state = create_genesis_state(self.pre, balances, self.pre.MIN_ACTIVATION_BALANCE)
        self.genesis_state = None
        if credentials:
            for index, cred in credentials.items():
                self.state.validators[index].withdrawal_credentials = cred
        self.blocks = []
        self.block_root_at = {}
        self.pending_votes = []
        self.pre_fork_state = None
        self.upgraded_state = None
        self.rejected = []
        # Full payloads after the fork: requests to commit at a slot, and the
        # requests each full payload committed to
        self.full_payloads = False
        # Slots before the fork whose payload is delivered, and slots whose
        # block takes a full parent as empty
        self.full_pre_fork = set()
        self.empty_parent_at = set()
        self.requests_at = {}
        self.committed = {}
        self.post_block_states = {}
        self.payloads = {}

    def payload_for(self, spec, work, block):
        """
        The execution payload of ``block``'s envelope, built on the block's
        post-state, with its block hash computed by the EL helper.
        """
        post = work.copy()
        spec.process_block(post, block)
        bid = post.latest_execution_payload_bid
        payload = build_empty_execution_payload(spec, post)
        payload.parent_hash = post.latest_block_hash
        payload.gas_limit = bid.gas_limit
        payload.prev_randao = bid.prev_randao
        payload.withdrawals = post.payload_expected_withdrawals
        envelope = spec.ExecutionPayloadEnvelope(
            payload=payload,
            execution_requests=self.committed[int(block.slot)],
            builder_index=bid.builder_index,
            parent_beacon_block_root=block.parent_root,
        )
        payload.block_hash = compute_el_block_hash_for_envelope(spec, envelope)
        return payload

    def is_full(self, spec, slot):
        if spec is self.pre:
            return int(slot) in self.full_pre_fork
        return bool(self.full_payloads)

    def builds_on_full(self, slot):
        return int(slot) not in self.empty_parent_at

    def envelope(self, slot):
        """
        The signed execution payload envelope of the block at ``slot``, built
        against that block's post-state and signed by its proposer: with BLS
        before the fork, with XMSS after it.
        """
        signed_block = next(b for b in self.blocks if b.message.slot == slot)
        block = signed_block.message
        state = self.post_block_states[int(slot)]
        spec = self.spec_of(state)
        bid = state.latest_execution_payload_bid
        payload = self.payloads[int(slot)]
        assert payload.block_hash == bid.block_hash
        envelope = spec.ExecutionPayloadEnvelope(
            payload=payload,
            execution_requests=self.committed[int(slot)],
            builder_index=bid.builder_index,
            beacon_block_root=block.hash_tree_root(),
            parent_beacon_block_root=block.parent_root,
        )
        root = spec.compute_signing_root(
            envelope, spec.get_domain(state, spec.DOMAIN_BEACON_BUILDER)
        )
        proposer = int(block.proposer_index)
        if spec is self.pre:
            signature = bls.Sign(privkeys[proposer], root)
        else:
            signature = xmss_signature(spec, proposer, root)
        return spec.SignedExecutionPayloadEnvelope(message=envelope, signature=signature)

    # Fork dispatch

    @property
    def is_pre(self):
        return isinstance(self.state, self.pre.BeaconState)

    def spec_of(self, state):
        return self.pre if isinstance(state, self.pre.BeaconState) else self.post

    @property
    def spec(self):
        return self.spec_of(self.state)

    def upgrade(self, state):
        state = self.izar.upgrade_to_izar(state)
        if POST_FORK != IZAR:
            state = getattr(self.post, f"upgrade_to_{POST_FORK}")(state)
        return state

    def advance(self, state, slot):
        """
        Return ``state`` processed to ``slot``, upgraded at the fork slot, and
        the states just before and after the upgrade if it happened.
        """
        before = after = None
        if state.slot >= slot:
            return state, before, after
        if isinstance(state, self.pre.BeaconState) and slot >= self.fork_slot:
            if state.slot < self.fork_slot:
                self.pre.process_slots(state, self.fork_slot)
            before = state.copy()
            state = self.upgrade(state)
            after = state.copy()
        if state.slot < slot:
            self.spec_of(state).process_slots(state, slot)
        return state, before, after

    def process_slots(self, slot):
        self.state, before, after = self.advance(self.state, slot)
        if before is not None:
            self.pre_fork_state, self.upgraded_state = before, after

    # Registration (Heze)

    def register(self, indices, slot=0, sweep_threshold=0, target=None):
        for index in indices:
            self.state.validator_pq_registrations.append(
                self.pre.ValidatorPQRegistration(
                    validator_index=index,
                    pq_data=xmss_pubkeys[index] + get_vrf_root(index),
                    target_index=index if target is None else target,
                    sweep_threshold=sweep_threshold,
                    slot=slot,
                )
            )

    # Votes

    def head_root(self, state=None):
        state = self.state if state is None else state
        header = state.latest_block_header.copy()
        if header.state_root == b"\x00" * 32:
            header.state_root = state.hash_tree_root()
        return header.hash_tree_root()

    def vote_data(self, slot):
        spec, state = self.spec, self.state
        epoch = spec.compute_epoch_at_slot(slot)
        start = spec.compute_start_slot_at_epoch(epoch)
        head = self.head_root()
        target_root = head if slot == start else spec.get_block_root(state, epoch)
        return spec.AttestationData(
            slot=slot,
            index=0,
            beacon_block_root=head,
            source=state.current_justified_checkpoint,
            target=spec.Checkpoint(epoch=epoch, root=target_root),
        )

    def queue_votes(self, voters):
        """
        Every member of a committee of the current slot that is in ``voters``
        votes for the head.
        """
        if voters is not None and len(voters) == 0:
            return
        spec, state = self.spec, self.state
        data = self.vote_data(state.slot)
        count = spec.get_committee_count_per_slot(state, spec.get_current_epoch(state))
        for committee_index in range(count):
            committee = list(spec.get_beacon_committee(state, state.slot, committee_index))
            members = [i for i in committee if voters is None or i in voters]
            if members:
                self.pending_votes.append((data, committee_index, committee, members))

    def materialize_votes(self, spec, state, forge=None):
        """
        Turn the pending votes that ``state`` can still include into the
        block's attestations under ``spec``.
        """
        epoch = spec.get_current_epoch(state)
        prev = spec.get_previous_epoch(state)
        votes = [
            v
            for v in self.pending_votes
            if v[0].target.epoch in (epoch, prev)
            and v[0].slot + spec.MIN_ATTESTATION_INCLUSION_DELAY <= state.slot
        ]
        # Newest first, within the block limit
        votes = sorted(votes, key=lambda v: -int(v[0].slot))
        if spec is self.post:
            # After the fork no attestation with a target before it is included
            votes = [v for v in votes if v[0].target.epoch >= self.fork_epoch]
            # After the fork only a validator that holds its XMSS key can sign
            votes = [(d, ci, c, [i for i in m if can_sign(state, i)]) for d, ci, c, m in votes]
            votes = [v for v in votes if v[3]]
        if spec is not self.post or POST_FORK == IZAR:
            out = []
            for data, committee_index, committee, members in votes[: spec.MAX_ATTESTATIONS_ELECTRA]:
                att = spec.Attestation(
                    aggregation_bits=spec.AggregationBits(data=[i in members for i in committee]),
                    data=data,
                )
                att.committee_bits[committee_index] = True
                if spec is self.pre:
                    att.signature = spec.BLSSignature(spec.G2_POINT_AT_INFINITY)
                elif has_attestation_signatures(spec):
                    # One XMSS signature per attester, in index order
                    domain = spec.get_domain(state, spec.DOMAIN_BEACON_ATTESTER, data.target.epoch)
                    root = spec.compute_signing_root(data, domain)
                    sigs = []
                    for index in sorted(members):
                        sig = xmss_signature(spec, index, root)
                        if forge and index in forge:
                            sig = forge[index](spec, sig)
                        sigs.append(sig)
                    att.signature = spec.XMSSSignatures(data=sigs)
                out.append(att)
            return out
        singles = []
        for data, committee_index, _committee, members in votes:
            domain = spec.get_domain(state, spec.DOMAIN_BEACON_ATTESTER, data.target.epoch)
            root = spec.compute_signing_root(data, domain)
            for index in members:
                sig = xmss_signature(spec, index, root)
                if forge and index in forge:
                    sig = forge[index](spec, sig)
                singles.append(
                    spec.SingleAttestation(
                        committee_index=committee_index,
                        attester_index=index,
                        data=data,
                        signature=sig,
                    )
                )
        return spec.compute_block_attestations(state, singles, [])

    # Blocks

    def build_block(self, slot, mutate=None, forge=None):
        work, _, _ = self.advance(self.state.copy(), slot)
        spec = self.spec_of(work)
        proposer = spec.get_beacon_proposer_index(work)
        if work.validators[proposer].slashed:
            # A slashed proposer cannot propose: the slot is missed
            return None
        block = spec.BeaconBlock(
            slot=slot,
            proposer_index=proposer,
            parent_root=work.latest_block_header.hash_tree_root(),
        )
        if spec is self.pre:
            if bls.bls_active:
                domain = spec.get_domain(work, spec.DOMAIN_RANDAO)
                block.body.randao_reveal = bls.Sign(
                    privkeys[proposer],
                    spec.compute_signing_root(spec.get_current_epoch(work), domain),
                )
            block.body.sync_aggregate.sync_committee_signature = spec.G2_POINT_AT_INFINITY
        else:
            block.body.randao_reveal = spec.VRFProof(data=get_vrf_proof(proposer, slot))
        bid = build_empty_post_gloas_execution_payload_bid(spec, work)
        # Build on the parent's payload when it was delivered and this block
        # takes it as full. A pre-fork parent's requests are empty, so a
        # post-fork child sends its own empty type.
        parent_bid = work.latest_execution_payload_bid
        parent_slot = int(parent_bid.slot)
        if parent_slot in self.committed and self.builds_on_full(slot):
            bid.parent_block_hash = parent_bid.block_hash
            block.body.parent_execution_requests = convert_requests(
                spec, self.committed[parent_slot]
            )
        if self.is_full(spec, slot):
            # Commit to this slot's requests
            requests = self.requests_at.pop(int(slot), spec.ExecutionRequests())
            bid.execution_requests_root = spec.hash_tree_root(requests)
            self.committed[int(slot)] = requests
            full_slot = int(slot)
        else:
            full_slot = None
        signature = (
            spec.BLSSignature(spec.G2_POINT_AT_INFINITY)
            if spec is self.pre
            else spec.XMSSSignature()
        )
        block.body.signed_execution_payload_bid = spec.SignedExecutionPayloadBid(
            message=bid, signature=signature
        )
        for att in self.materialize_votes(spec, work, forge):
            block.body.attestations.append(att)
        if mutate:
            mutate(spec, work, block)
        if full_slot is not None:
            # Commit the bid to the EL block hash of the payload its envelope
            # will carry, computed with the RLP/keccak helper
            payload = self.payload_for(spec, work, block)
            bid.block_hash = payload.block_hash
            self.payloads[full_slot] = payload
        post = work.copy()
        spec.process_block(post, block)
        block.state_root = post.hash_tree_root()
        return self.sign(spec, work, block)

    def sign(self, spec, state, block, signer=None):
        signer = block.proposer_index if signer is None else signer
        domain = spec.get_domain(
            state, spec.DOMAIN_BEACON_PROPOSER, spec.compute_epoch_at_slot(block.slot)
        )
        root = spec.compute_signing_root(block, domain)
        if spec is self.pre:
            sig = bls.Sign(privkeys[signer], root) if bls.bls_active else spec.BLSSignature()
        else:
            sig = xmss_signature(spec, signer, root)
        return spec.SignedBeaconBlock(message=block, signature=sig)

    def apply(self, signed):
        """
        The state transition, with dispatch at the fork: slots, the block
        signature, the block, then the state root.
        """
        block = signed.message
        if self.genesis_state is None and self.state.slot == 0:
            # The anchor a node starts from: genesis with everything written
            # into it before the first block
            self.genesis_state = self.state.copy()
        self.process_slots(block.slot)
        spec = self.spec
        assert spec.verify_block_signature(self.state, signed)
        spec.process_block(self.state, block)
        assert block.state_root == self.state.hash_tree_root()
        self.blocks.append(signed)
        self.block_root_at[int(block.slot)] = block.hash_tree_root()
        self.post_block_states[int(block.slot)] = self.state.copy()
        included = {
            (int(a.data.slot), bytes(a.data.hash_tree_root())) for a in block.body.attestations
        }
        self.pending_votes = [
            v
            for v in self.pending_votes
            if v[0].target.epoch + 1 >= spec.get_current_epoch(self.state)
            and (int(v[0].slot), bytes(v[0].hash_tree_root())) not in included
        ]

    def run(self, to_slot, produce=None, voters=None, on_slot=None):
        """
        Advance to ``to_slot``: votes in every slot from ``voters`` (all when
        ``None``), and a block in every slot that ``produce`` accepts.
        ``voters`` may be a function of the slot.
        """
        while self.state.slot < to_slot:
            v = voters(self.state.slot) if callable(voters) else voters
            if self.state.slot > 0 or self.blocks:
                self.queue_votes(v)
            slot = self.state.slot + 1
            signed = self.build_block(slot) if produce is None or produce(slot) else None
            if signed is not None:
                self.apply(signed)
            else:
                self.process_slots(slot)
            if on_slot:
                on_slot(self)


def convert_requests(spec, requests):
    """
    ``requests`` as ``spec``'s ``ExecutionRequests``: a full Heze parent's
    requests reach the first Izar block in the Izar type, field by field.
    """
    if isinstance(requests, spec.ExecutionRequests):
        return requests
    out = spec.ExecutionRequests()
    for name in type(requests).model_fields:
        if name in spec.ExecutionRequests.model_fields:
            field_type = type(getattr(out, name))
            value = spec.ssz_deserialize(field_type, spec.ssz_serialize(getattr(requests, name)))
            setattr(out, name, value)
    return out


def has_attestation_signatures(spec):
    return "signature" in getattr(spec.Attestation, "model_fields", {}) or hasattr(
        spec.Attestation(), "signature"
    )


def can_sign(state, index):
    """
    Whether the test holds the XMSS key that validator ``index`` has in the
    post-fork ``state``. A key derived from a BLS public key has no holder.
    """
    return validator_xmss_key(state.validators[index]) == bytes(xmss_pubkeys[index])


def validator_xmss_key(validator):
    """
    The XMSS public key in a post-fork validator record, in either layout: a
    40-byte XMSS key (the draft's Izar Validator), or a phase0 Validator whose
    48-byte key is the 8-byte zero prefix and the XMSS key. A frozen phase0
    record keeps its BLS key, which holds no XMSS key.
    """
    pubkey = bytes(validator.pubkey)
    if len(pubkey) == 40:
        return pubkey
    return pubkey[8:] if pubkey[:8] == b"\x00" * 8 else None


def validator_execution_address(spec, validator):
    """The execution address of a post-fork validator record, in either layout."""
    if hasattr(spec, "get_validator_execution_address"):
        return bytes(spec.get_validator_execution_address(validator))
    return bytes(validator.execution_address)


def xmss_signature(spec, index, root):
    return spec.XMSSSignature(
        xmss.Sign(get_xmss_privkey(privkeys[index]), XMSS_TEST_LEAF_INDEX, root)
    )


def duty_holders(chain, epoch):
    """
    Every validator with a duty in ``epoch`` on the post-fork state: proposers,
    committee members and PTC members.
    """
    spec, state = chain.spec, chain.state.copy()
    epoch = spec.Epoch(epoch)
    start = spec.compute_start_slot_at_epoch(epoch)
    proposers, attesters, ptc = set(), set(), set()
    for offset in range(spec.SLOTS_PER_EPOCH):
        slot = spec.Slot(start + offset)
        count = spec.get_committee_count_per_slot(state, epoch)
        for ci in range(count):
            attesters |= {
                int(i) for i in spec.get_beacon_committee(state, slot, spec.CommitteeIndex(ci))
            }
        ptc |= {int(i) for i in spec.get_ptc(state, slot)}
    proposers |= {int(i) for i in spec.get_beacon_proposer_indices(state, epoch)}
    return proposers, attesters, ptc
