"""
Late siblings of the honest tail before the upgrade, under the rule that an
upgrade-epoch vote counts if its validator is in its target state's core, at
its effective balance in the justified state, with the proposer boost and the
reorg thresholds taken from the same voters (RC128's proposal; RC136, RC143).
Layout in helpers/pq/upgrade_branches.py.

- merge: B's first block consolidates validators 0 and 2 into 17 on B only, and
  17 votes for B at slot 40. Its weight is its justified balance: no effect.
- displacement: the fork is at 34, and the honest chain's own first block
  after it registers 32 validators at 64 ETH, which displace J-core members
  from A's core but not from B's. One J-core validator in B's slot 40 votes
  for B. A still counts its slot-40 core, the registrants included, at their
  justified balances, and keeps the head.
- registrant: validators 56..63 at 300 ETH register only on B, and 59 votes
  for B. It counts at its justified balance, 300 ETH, and moves the head: the
  route this rule leaves open.
"""

from eth_consensus_specs.test.context import ForkMeta, never_bls, with_fork_metas, with_presets
from eth_consensus_specs.test.helpers.constants import HEZE, MINIMAL, PQ
from eth_consensus_specs.test.helpers.pq.upgrade_branches import (
    consolidation_entries,
    default_ebs,
    F,
    FS,
    key_registrations,
    run_late_sibling,
)

FORK_META = [ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=F)]

# Every validator outside the genesis core shares one withdrawal address, so a
# consolidation entry can merge any of them into any other
GENESIS_CORE = sorted(range(64), key=lambda i: (-default_ebs()[i], i))[:32]
OUTSIDE = sorted(set(range(64)) - set(GENESIS_CORE))
OWNER = dict.fromkeys(OUTSIDE, OUTSIDE[0])
SIBLING_REGISTRANTS = range(56, 64)
HONEST_REGISTRANTS = range(32, 64)


@with_fork_metas(FORK_META)
@with_presets([MINIMAL], reason="layout")
@never_bls
def test_merge_on_sibling_only_does_not_move_head(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    _, _, heads, info = run_late_sibling(
        spec,
        post_spec,
        state,
        lambda info: [17],
        owner=OWNER,
        b37_requests=lambda s, st: consolidation_entries(s, st, 17, [0, 2]),
    )
    assert 17 in info["core_b"]
    assert all(head == "A" for head in heads.values()), heads


def j_core_voter_on_b(info):
    voters = sorted(set(info["comm_b"]) & info["core_b"] & info["core_j"])
    assert voters
    return voters[:1]


@with_fork_metas(FORK_META)
@with_presets([MINIMAL], reason="layout")
@never_bls
def test_honest_registrations_do_not_cost_honest_head(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    ebs = {**default_ebs(), **dict.fromkeys(HONEST_REGISTRANTS, 64)}
    _, _, heads, info = run_late_sibling(
        spec,
        post_spec,
        state,
        j_core_voter_on_b,
        ebs=ebs,
        unregistered=HONEST_REGISTRANTS,
        fork=34,
        a_requests=lambda s, st: key_registrations(s, st, HONEST_REGISTRANTS),
    )
    # The honest registrations displaced J-core members of A's slot 40 there
    slot40_j_core = set(info["comm_a"]) & info["core_j"]
    assert slot40_j_core - info["core_a"]
    assert all(head == "A" for head in heads.values()), heads


@with_fork_metas(FORK_META)
@with_presets([MINIMAL], reason="layout")
@never_bls
def test_registrant_on_sibling_only_counts_at_justified_balance(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    ebs = {**default_ebs(), **dict.fromkeys(SIBLING_REGISTRANTS, 300)}
    _, _, heads, info = run_late_sibling(
        spec,
        post_spec,
        state,
        lambda info: [59],
        ebs=ebs,
        unregistered=SIBLING_REGISTRANTS,
        b37_requests=lambda s, st: key_registrations(s, st, SIBLING_REGISTRANTS),
    )
    assert 59 in info["core_b"]
    assert 59 not in info["core_j"]
    # The remaining route: a sibling-only registrant counts at its balance in
    # the justified state, where it is a validator outside the core
    assert heads[FS + 1] == "B", heads
