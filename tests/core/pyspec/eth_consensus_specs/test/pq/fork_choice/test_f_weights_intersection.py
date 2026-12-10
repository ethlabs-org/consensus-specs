"""
Late siblings of the honest tail before the upgrade, under the rule that an
upgrade-epoch vote counts only for a validator in both the justified core and
its target state's core, at its justified effective balance (RC128, RC136).
Layout in helpers/pq/upgrade_branches.py. Each case checks the head's branch
after every slot's block of the upgrade epoch.

- merge: B37's payload consolidates validators 0 and 2 into 17 on B only, and
  17 votes for B38 at slot 40.
- registrant: validators 56..63 at 300 ETH register only in B37's payload, and
  59 votes for B38.
- registered after J: 56..63 register in the common prefix after the justified
  block, so they are in the chain's core at F but not in the justified core.
  Their votes do not count, and the honest head still wins.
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
REGISTRANTS = range(56, 64)
REGISTRANT_EBS = {**default_ebs(), **dict.fromkeys(REGISTRANTS, 300)}


def assert_honest_head(heads):
    for slot, head in heads.items():
        assert head == "A", (slot, heads)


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
    # 17 holds the merged stake on B only, and is outside the justified core
    assert 17 in info["core_b"]
    assert 17 not in info["core_j"]
    assert_honest_head(heads)


@with_fork_metas(FORK_META)
@with_presets([MINIMAL], reason="layout")
@never_bls
def test_registrant_on_sibling_only_does_not_move_head(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    _, _, heads, info = run_late_sibling(
        spec,
        post_spec,
        state,
        lambda info: [59],
        ebs=REGISTRANT_EBS,
        unregistered=REGISTRANTS,
        b37_requests=lambda s, st: key_registrations(s, st, REGISTRANTS),
    )
    assert 59 in info["core_b"]
    assert 59 not in info["core_j"]
    assert_honest_head(heads)


@with_fork_metas(FORK_META)
@with_presets([MINIMAL], reason="layout")
@never_bls
def test_core_registered_after_justified_block_not_counted(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    w, (_, _, f0), heads, info = run_late_sibling(
        spec,
        post_spec,
        state,
        lambda info: [],
        ebs=REGISTRANT_EBS,
        unregistered=REGISTRANTS,
        requests_at={34: lambda s, st: key_registrations(s, st, REGISTRANTS)},
        end_slot=FS + 2,
    )
    late = set(REGISTRANTS) & info["core_a"]
    assert late
    assert not late & info["core_j"]
    assert late & set(info["comm_a"])
    assert_honest_head(heads)
    # At slot 41, after slot 40's votes, F0 weighs only the voters in both
    # cores, at their justified balances
    post, store = w.post, w.store
    justified_state = store.checkpoint_states[store.justified_checkpoint]
    counted = set(info["comm_a"]) & info["core_a"] & info["core_j"]
    expected = sum(int(justified_state.validators[i].effective_balance) for i in counted)
    node = post.ForkChoiceNode(root=f0, payload_status=post.PAYLOAD_STATUS_PENDING)
    assert int(post.get_attestation_score(store, node, justified_state)) == expected
