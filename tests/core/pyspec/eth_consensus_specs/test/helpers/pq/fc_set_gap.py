"""
Two Heze siblings at the end of the epoch before the upgrade, followed into
the upgrade epoch by one store (RC108, pq-cl
investigations/reviews/fc-set-gap-second.md).

64 validators compounding to one address: 0-19 at 48 ETH, 20-43 at 40 ETH,
44-63 at 32 ETH. CORE_SIZE 32, ORBIT_SIZE 16, F = 5 (slots 40-47), so the
core is 0-31 unless validators leave. Siblings A and B sit at slot 37 on the
block of slot 36; B2 at slot 39 on B carries B's votes and justifies F - 1 on
B. The justified checkpoint stays at F - 1 through F.
"""

from eth_consensus_specs.test.context import get_copy_of_spec, spec_with_config_overrides
from eth_consensus_specs.test.helpers.attestations import (
    build_attestation_data,
    get_valid_attestations_at_slot,
)
from eth_consensus_specs.test.helpers.block import build_empty_block, sign_block
from eth_consensus_specs.test.helpers.execution_payload import (
    build_signed_execution_payload_envelope,
    commit_bid_to_execution_payload,
)
from eth_consensus_specs.test.helpers.fork_choice import (
    add_execution_payload,
    get_genesis_forkchoice_store_and_block,
)
from eth_consensus_specs.test.helpers.pq.attestations import get_single_attestations
from eth_consensus_specs.test.helpers.pq.fork import register_xmss_pubkeys
from eth_consensus_specs.test.helpers.voluntary_exits import prepare_signed_exits

ETH = 10**9
F = 5
F_SLOT = 8 * F
ADDRESS = b"\x33" * 20


def tier_eb(i):
    return 48 if i < 20 else 40 if i < 44 else 32


def setup(spec, post_spec, state):
    post, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"PQ_FORK_EPOCH": F, "CORE_SIZE": 32, "ORBIT_SIZE": 16}
    )
    pre, _ = spec_with_config_overrides(
        get_copy_of_spec(spec), {"HEZE_FORK_EPOCH": 0, "SHARD_COMMITTEE_PERIOD": 0}
    )
    for i, v in enumerate(state.validators):
        v.withdrawal_credentials = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
        v.effective_balance = tier_eb(i) * ETH
        state.balances[i] = tier_eb(i) * ETH + ETH // 2
    register_xmss_pubkeys(spec, state, list(range(len(state.validators))))
    return pre, post


def pending(post, root):
    return post.ForkChoiceNode(root=root, payload_status=post.PAYLOAD_STATUS_PENDING)


def tick(spec, store, slot):
    spec.on_tick(store, spec.compute_time_at_slot_ms(store.genesis_time_ms, slot))


def add_block(spec, store, signed):
    spec.on_block(store, signed)
    for a in signed.message.body.attestations:
        spec.on_attestation(store, a, is_from_block=True)
    return signed.message.hash_tree_root()


def committee_members(spec, state, slot):
    st = state.copy()
    if st.slot < slot:
        spec.process_slots(st, slot)
    epoch = spec.compute_epoch_at_slot(slot)
    members = set()
    for c in range(int(spec.get_committee_count_per_slot(st, epoch))):
        members |= {int(i) for i in spec.get_beacon_committee(st, slot, c)}
    return members


def heze_votes(pre, state, root, slot, who):
    st = state.copy()
    if st.slot < slot:
        pre.process_slots(st, slot)
    allowed = set(who)
    return [
        a
        for a in get_valid_attestations_at_slot(
            st,
            pre,
            slot,
            participation_fn=lambda _s, _i, comm: set(comm) & allowed,
            beacon_block_root=root,
        )
        if any(a.aggregation_bits)
    ]


def heze_block(pre, state, slot, graffiti=b"", atts=(), carry=None, ops=None):
    """A Heze block at ``slot`` on ``state``, on the parent's delivered payload
    when ``carry`` is (requests, block hash). Returns (signed, requests, block hash)."""
    block = build_empty_block(pre, state, slot)
    if state.slot < slot:
        pre.process_slots(state, slot)
    if carry is not None:
        block.body.parent_execution_requests = carry[0]
        block.body.signed_execution_payload_bid.message.parent_block_hash = carry[1]
    block.body.graffiti = graffiti.ljust(32, b"\x00")
    if ops is not None:
        ops(pre, state, block)
    for a in atts:
        block.body.attestations.append(a)
    requests = pre.ExecutionRequests()
    bid = block.body.signed_execution_payload_bid.message
    bid.execution_requests_root = pre.hash_tree_root(requests)
    commit_bid_to_execution_payload(pre, state, block, requests)
    pre.process_block(state, block)
    block.state_root = state.hash_tree_root()
    return sign_block(pre, state, block), requests, bid.block_hash


def pq_block(post, state, slot, graffiti=b""):
    """A PQ block at ``slot`` on ``state``, or None when the proposer of
    ``slot`` (still drawn from a Heze state's lookahead) has exited."""
    st = state.copy()
    if st.slot < slot:
        post.process_slots(st, slot)
    proposer = st.validators[post.get_beacon_proposer_index(st)]
    if proposer.exit_epoch <= post.compute_epoch_at_slot(slot):
        return None
    block = build_empty_block(post, state, slot)
    block.body.graffiti = graffiti.ljust(32, b"\x00")
    if state.slot < slot:
        post.process_slots(state, slot)
    post.process_block(state, block)
    block.state_root = state.hash_tree_root()
    return sign_block(post, state, block)


def pq_votes(post, store, root, slot):
    """Aggregates of every committee member of ``slot`` voting for ``root``,
    and the set of those voters."""
    st = store.block_states[root].copy()
    if st.slot < slot:
        post.process_slots(st, slot)
    data = build_attestation_data(post, st, slot, 0, beacon_block_root=root)
    epoch = post.compute_epoch_at_slot(slot)
    singles = []
    for c in range(int(post.get_committee_count_per_slot(st, epoch))):
        singles += get_single_attestations(post, st, data, post.CommitteeIndex(c))
    voters = {int(s.attester_index) for s in singles}
    return list(post.compute_block_attestations(st, singles)), voters


def weight(post, store, root):
    """Vote weight of ``root`` and its descendants, without proposer boost."""
    justified_state = store.checkpoint_states[store.justified_checkpoint]
    return int(post.get_attestation_score(store, pending(post, root), justified_state))


def build_prefix(pre, post, state, exiting):
    """Heze blocks in slots 1-36 with full payloads and every vote of the slot
    before; ``exiting`` leave by voluntary exits in the blocks of 33 and 34.
    Returns the store, the state after 36, and the last payload's carry."""
    _, anchor = get_genesis_forkchoice_store_and_block(pre, state)
    store = post.get_forkchoice_store(state.copy(), anchor)
    st = state.copy()
    carry = None
    snaps = {}
    exits = sorted(exiting)
    for slot in range(1, 37):
        atts = []
        if slot - 1 in snaps:
            prev = slot - 1
            atts = heze_votes(pre, snaps[prev], None, prev, committee_members(pre, st, prev))
        ops = None
        if slot in (33, 34) and exits:
            chunk = exits[:16] if slot == 33 else exits[16:]

            def ops(p, s, b, chunk=chunk):
                for e in prepare_signed_exits(p, s, chunk):
                    b.body.voluntary_exits.append(e)

        signed, requests, block_hash = heze_block(pre, st, slot, atts=atts, carry=carry, ops=ops)
        tick(pre, store, slot)
        root = add_block(pre, store, signed)
        env = build_signed_execution_payload_envelope(
            pre, st, root, signed, execution_requests=requests
        )
        list(add_execution_payload(pre, store, env, []))
        carry = (requests, block_hash)
        snaps[slot] = st.copy()
    return store, st, carry


def siblings(pre, post, state, exiting, a_voters_pool, withhold=False):
    """
    The common prefix, then A and B at 37. The committee members of 37 and 38
    in ``a_voters_pool`` vote A, the others B (all vote B with ``withhold``). B2 at 39 on B carries B's votes.
    Returns a dict with the store, roots and the chain's states at F.
    """
    store, base, carry = build_prefix(pre, post, state, exiting)
    att36 = heze_votes(pre, base, None, 36, committee_members(pre, base, 36))
    sa, sb = base.copy(), base.copy()
    ba, _, _ = heze_block(pre, sa, 37, b"A", att36, carry=carry)
    bb, _, _ = heze_block(pre, sb, 37, b"B", att36, carry=carry)
    tick(pre, store, 37)
    ra = add_block(pre, store, ba)
    rb = add_block(pre, store, bb)
    a_voters, b_votes = set(), []
    for slot in (37, 38):
        tick(pre, store, slot + 1)
        members = committee_members(pre, sb, slot)
        to_a = set() if withhold else members & set(a_voters_pool)
        a_voters |= to_a
        for root, st, who in ((ra, sa, to_a), (rb, sb, members - to_a)):
            if who:
                votes = heze_votes(pre, st, root, slot, who)
                for a in votes:
                    pre.on_attestation(store, a, is_from_block=False)
                if root == rb:
                    b_votes += votes
    b2, _, _ = heze_block(pre, sb, 39, b"B2", b_votes)
    add_block(pre, store, b2)

    def at_f(st):
        st = st.copy()
        pre.process_slots(st, F_SLOT)
        return post.upgrade_to_pq(st)

    return {
        "store": store,
        "ra": ra,
        "rb": rb,
        "a_voters": a_voters,
        "ch_a": at_f(sa),
        "ch_b": at_f(sb),
    }


def branch(post, store, root, ra, rb):
    for name, r in (("A", ra), ("B", rb)):
        if r in store.blocks and post.is_ancestor(store, pending(post, root), pending(post, r)):
            return name
    return root


def core(post, state, epoch=F):
    return {int(i) for i in post.get_attesting_set(state, epoch).core}


def honest_f_on_b(post, run):
    """
    The upgrade epoch on B: at each slot a block on B's tip (when its proposer
    can propose), then every committee member of the slot votes for the tip,
    and the votes reach the store at the next slot. Returns per-slot rows
    (slot, head branch, weight of A, weight of B, expected weight of B from
    the votes of the upgrade epoch so far by validators in both the chain's
    core and the justified core, at their justified balances, and those
    voters).
    """
    store, ra, rb, ch = run["store"], run["ra"], run["rb"], run["ch_b"]
    st, tip = ch.copy(), rb
    chain_core = core(post, ch)
    voted, pend, rows = set(), [], []
    for s in range(F_SLOT, F_SLOT + 8):
        tick(post, store, s)
        for a in pend:
            post.on_attestation(store, a, is_from_block=False)
        signed = pq_block(post, st, s, b"Bf")
        if signed is not None:
            tip = add_block(post, store, signed)
        # Counted: voters in both the chain's core and the justified core, at
        # their justified effective balances
        justified_state = store.checkpoint_states[store.justified_checkpoint]
        counted = voted & chain_core & core(post, justified_state)
        expected = sum(
            int(justified_state.validators[i].effective_balance)
            for i in counted
            if not ch.validators[i].slashed and not justified_state.validators[i].slashed
        )
        head = post.get_head(store).root
        rows.append(
            (
                s,
                branch(post, store, head, ra, rb),
                weight(post, store, ra),
                weight(post, store, rb),
                expected,
                counted,
            )
        )
        pend, who = pq_votes(post, store, tip, s)
        voted |= who
    return rows
