"""
Votes from before the upgrade and votes of the upgrade epoch while the
justified checkpoint is still before it. Layout in
helpers/pq/upgrade_siblings.py. The core validators with a committee in slots 37
and 38 vote for A; the others vote for B, which B2 justifies.

- exit: those A voters exit in the common prefix, so they sit in the
  justified state's core but not in the chain's core at F (phantoms). Their
  places go to the next validators in line.
- exitall: the whole core exits in the common prefix.
- withhold: everyone votes B, none votes A, and the proposer of F's first
  slot builds on A.
"""

from eth_consensus_specs.test.context import ForkMeta, never_bls, with_fork_metas, with_presets
from eth_consensus_specs.test.helpers.constants import HEZE, MINIMAL, PQ
from eth_consensus_specs.test.helpers.pq.upgrade_siblings import (
    add_block,
    branch,
    build_prefix,
    committee_members,
    core,
    F,
    F_SLOT,
    honest_f_on_b,
    pq_block,
    setup,
    siblings,
    tick,
    weight,
)

FORK_META = [ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=F)]


def chain_core(pre, post, state):
    """The chain's core at F with no exits: ties at 40 ETH across the cut are
    broken by the upgrade epoch's seed."""
    _, base, _ = build_prefix(pre, post, state.copy(), ())
    st = base.copy()
    pre.process_slots(st, F_SLOT)
    return core(post, post.upgrade_to_pq(st)), base


def late_core(pre, post, state):
    """Core validators with a committee in slot 37 or 38."""
    seated, base = chain_core(pre, post, state)
    return sorted((committee_members(pre, base, 37) | committee_members(pre, base, 38)) & seated)


def assert_lock_clears_at_second_slot(rows, phantom_weight):
    # F's first slot: the votes from before the upgrade still count, weighed by
    # the justified state, and the core voters of 37 and 38 all voted for A
    slot, head, w_a, w_b, _, _ = rows[0]
    assert (slot, head) == (F_SLOT, "A")
    assert w_a == phantom_weight
    # Later slots: only votes of the upgrade epoch count, weighed by the chain's core
    for slot, head, w_a, w_b, expected, _ in rows[1:]:
        assert head == "B", slot
        assert w_a == 0, slot
        assert w_b == expected > 0, slot


def ebs(state, indices):
    return sum(int(state.validators[i].effective_balance) for i in indices)


@with_fork_metas(FORK_META)
@with_presets([MINIMAL], reason="64 validators with a core of 32")
@never_bls
def test_upgrade_epoch_weights_exited_phantoms(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    pre, post = setup(spec, post_spec, state)
    voters = late_core(pre, post, state)
    run = siblings(pre, post, state, voters, voters)
    store = run["store"]
    tick(post, store, F_SLOT)
    justified_state = post.get_checkpoint_state(store, store.justified_checkpoint)
    phantoms = core(post, justified_state) - core(post, run["ch_b"])
    assert phantoms == set(voters) == run["a_voters"]
    newcomers = core(post, run["ch_b"]) - core(post, justified_state)
    assert len(newcomers) == len(voters)
    rows = honest_f_on_b(post, run)
    assert_lock_clears_at_second_slot(rows, ebs(justified_state, voters))
    # The newcomers' votes of the upgrade epoch count
    assert newcomers & rows[-1][5]


@with_fork_metas(FORK_META)
@with_presets([MINIMAL], reason="64 validators with a core of 32")
@never_bls
def test_upgrade_epoch_weights_whole_core_exits(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    pre, post = setup(spec, post_spec, state)
    voters = late_core(pre, post, state)
    seated, _ = chain_core(pre, post, state)
    run = siblings(pre, post, state, sorted(seated), voters)
    store = run["store"]
    tick(post, store, F_SLOT)
    justified_state = post.get_checkpoint_state(store, store.justified_checkpoint)
    assert core(post, run["ch_b"]).isdisjoint(seated)
    assert_lock_clears_at_second_slot(honest_f_on_b(post, run), ebs(justified_state, voters))


@with_fork_metas(FORK_META)
@with_presets([MINIMAL], reason="64 validators with a core of 32")
@never_bls
def test_upgrade_epoch_weights_withheld_block_at_first_slot(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    pre, post = setup(spec, post_spec, state)
    run = siblings(pre, post, state, (), (), withhold=True)
    store, ra, rb = run["store"], run["ra"], run["rb"]
    tick(post, store, F_SLOT)
    # The votes from before the upgrade still count in F's first slot
    head = post.get_head(store)
    assert branch(post, store, head.root, ra, rb) == "B"
    assert weight(post, store, rb) > 0
    assert post.get_proposer_head(store, head, F_SLOT) == head
    # The proposer of F's first slot builds on A
    c = pq_block(post, run["ch_a"].copy(), F_SLOT, b"C")
    rc = add_block(post, store, c)
    # C's dependent root is A, not the head's, so it gets no boost
    assert store.proposer_boost_root != rc
    assert weight(post, store, rc) == 0
    assert branch(post, store, post.get_head(store).root, ra, rb) == "B"
