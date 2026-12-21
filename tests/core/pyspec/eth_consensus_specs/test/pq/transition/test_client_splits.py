"""
Blocks across the Heze to Izar upgrade on which client implementations split.

The vectors are those of a single Izar upgrade, see ``helpers/pq/izar.py``.
"""

from eth_consensus_specs.test.context import (
    always_bls,
    expect_assertion_error,
    ForkMeta,
    get_copy_of_spec,
    with_fork_metas,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import (
    build_attestation_data,
    get_attestation_signature,
    state_transition_with_full_block,
)
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_valid_attester_slashing_by_indices,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block,
    build_empty_block_for_next_slot,
    sign_block,
)
from eth_consensus_specs.test.helpers.constants import HEZE, MINIMAL, PQ
from eth_consensus_specs.test.helpers.fork_transition import (
    _state_transition_and_sign_block_at_slot,
    state_transition_across_slots,
)
from eth_consensus_specs.test.helpers.gloas.bid import build_signed_bid
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.pq.attestations import state_transition_with_attestations
from eth_consensus_specs.test.helpers.pq.izar import get_izar_transition_specs
from eth_consensus_specs.test.helpers.pq.registrations import (
    register_builder_xmss_pubkeys,
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.pq.slashings import get_double_vote_slashing
from eth_consensus_specs.test.helpers.pq.upgrade import upgrade_to_pq
from eth_consensus_specs.test.helpers.state import (
    advance_past_shard_committee_period,
    state_transition_and_sign_block,
)
from eth_consensus_specs.test.helpers.voluntary_exits import prepare_signed_exits


def upgrade_at_fork_slot(spec, post_spec, state, fork_epoch):
    spec.process_slots(state, spec.compute_start_slot_at_epoch(fork_epoch))
    return upgrade_to_pq(post_spec, state)


def run_first_block_with_vote_before_fork(
    spec, post_spec, state, fork_epoch, pre_tag, post_tag, get_vote, make_lenient
):
    """
    The first block of the upgrade epoch carries the attestation that
    ``get_vote`` makes from the vote data of the last Heze slot and the first
    committee that Heze drew for it. The block's state root is that of a client
    that has the bug ``make_lenient`` gives a copy of the spec, so the
    attestation is the only reason to reject the block.
    """
    spec, post_spec, config = get_izar_transition_specs(spec, post_spec, fork_epoch)
    register_xmss_pubkeys(spec, state)
    yield "config", "cfg", config
    yield "pre", state

    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    blocks = [pre_tag(block) for block in state_transition_across_slots(spec, state, fork_slot - 1)]
    slot = state.slot
    data = build_attestation_data(spec, state, slot, 0)
    assert data.target.epoch == fork_epoch - 1
    committee = list(spec.get_beacon_committee(state, slot, spec.CommitteeIndex(0)))

    state = upgrade_at_fork_slot(spec, post_spec, state, fork_epoch)
    assert len(post_spec.get_active_validator_indices(state, fork_epoch - 1)) == 0
    data = post_spec.AttestationData.decode_bytes(data.encode_bytes())
    block = build_empty_block(post_spec, state)
    # Without the attestation the block is valid
    post_spec.process_block(state.copy(), block.copy())
    block.body.attestations.append(get_vote(post_spec, state, data, committee))

    lenient_spec = get_copy_of_spec(post_spec)
    make_lenient(lenient_spec, slot, committee)
    lenient_state = state.copy()
    lenient_spec.process_block(lenient_state, block)
    block.state_root = lenient_state.hash_tree_root()

    expect_assertion_error(lambda: post_spec.process_block(state, block))
    blocks.append(post_tag(sign_block(post_spec, state, block)))
    yield "blocks", blocks
    yield "post", None


def first_committee_bits(spec):
    return spec.CommitteeBits(data=[i == 0 for i in range(spec.MAX_COMMITTEES_PER_SLOT)])


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=2)])
@always_bls
def test_invalid_client_split_vote_of_heze_committee_before_fork(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Nimbus accepts a vote with a target before the upgrade, signed by the committee Heze drew.
    """

    def get_vote(spec, state, data, committee):
        signatures = [
            get_attestation_signature(spec, state, data, privkeys[index])
            for index in sorted(committee)
        ]
        return spec.Attestation(
            aggregation_bits=spec.AggregationBits(data=[True] * len(committee)),
            data=data,
            signature=spec.XMSSSignatures(data=signatures),
            committee_bits=first_committee_bits(spec),
        )

    def make_lenient(spec, vote_slot, committee):
        get_beacon_committee = spec.get_beacon_committee
        spec.get_beacon_committee = lambda state, slot, index: (
            committee
            if slot == vote_slot and index == 0
            else get_beacon_committee(state, slot, index)
        )

    yield from run_first_block_with_vote_before_fork(
        spec, post_spec, state, fork_epoch, pre_tag, post_tag, get_vote, make_lenient
    )


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=2)])
@always_bls
def test_invalid_client_split_vote_of_empty_committee_before_fork(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Nimbus accepts a vote with a target before the upgrade, where every committee is empty.
    """

    def get_vote(spec, state, data, committee):
        return spec.Attestation(data=data, committee_bits=first_committee_bits(spec))

    def make_lenient(spec, vote_slot, committee):
        # With no attesters, a client that accepts the vote changes no state
        spec.process_attestation = lambda state, attestation, parent_slot: None

    yield from run_first_block_with_vote_before_fork(
        spec, post_spec, state, fork_epoch, pre_tag, post_tag, get_vote, make_lenient
    )


def get_draws(spec, state, fork_epoch):
    """
    The proposers, payload timeliness committees and beacon committees of the
    upgrade epoch.
    """
    start_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    slots = [spec.Slot(start_slot + i) for i in range(spec.SLOTS_PER_EPOCH)]
    committee_count = spec.get_committee_count_per_slot(state, fork_epoch)
    return (
        list(state.proposer_lookahead)[: spec.SLOTS_PER_EPOCH],
        [list(spec.get_ptc(state, slot)) for slot in slots],
        [
            list(spec.get_beacon_committee(state, slot, spec.CommitteeIndex(index)))
            for slot in slots
            for index in range(committee_count)
        ],
    )


def run_candidates_change_in_last_heze_block(
    spec, post_spec, config, state, fork_epoch, pre_tag, post_tag, add_operation
):
    """
    ``add_operation`` adds to the last Heze block an operation against the
    given validators, the first two proposers that the upgrade epoch would have
    without it. Blocks with the votes of every committee fill the upgrade epoch,
    and the post-state, at its last slot, still holds its proposers, payload
    timeliness committees and attesting set, and those of the next epoch.
    """
    yield "config", "cfg", config
    yield "pre", state

    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    blocks = [pre_tag(block) for block in state_transition_across_slots(spec, state, fork_slot - 2)]

    stale_state = state.copy()
    state_transition_and_sign_block(
        spec, stale_state, build_empty_block_for_next_slot(spec, stale_state)
    )
    stale_state = upgrade_at_fork_slot(spec, post_spec, stale_state, fork_epoch)
    stale_draws = get_draws(post_spec, stale_state, fork_epoch)
    removed = sorted(set(stale_state.proposer_lookahead[:2]))

    block = build_empty_block_for_next_slot(spec, state)
    add_operation(spec, state, block, removed)
    blocks.append(pre_tag(state_transition_and_sign_block(spec, state, block)))
    assert state.slot == fork_slot - 1

    state = upgrade_at_fork_slot(spec, post_spec, state, fork_epoch)
    candidates = post_spec.get_attesting_candidates(state, fork_epoch)
    assert set(post_spec.get_attesting_candidates(stale_state, fork_epoch)) - set(candidates) == (
        set(removed)
    )
    draws = get_draws(post_spec, state, fork_epoch)
    for draw, stale_draw in zip(draws, stale_draws, strict=True):
        assert draw != stale_draw

    blocks.append(post_tag(_state_transition_and_sign_block_at_slot(post_spec, state)))
    while state.slot < fork_slot + post_spec.SLOTS_PER_EPOCH - 1:
        signed_block = state_transition_with_attestations(
            post_spec, state, fill_cur_epoch=True, fill_prev_epoch=False
        )
        assert len(signed_block.message.body.attestations) > 0
        blocks.append(post_tag(signed_block))
    assert get_draws(post_spec, state, fork_epoch) == draws

    yield "blocks", blocks
    yield "post", state


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=2)])
@with_presets([MINIMAL], reason="too slow")
@always_bls
def test_client_split_slashing_in_last_heze_block(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Prysm and Nimbus keep committees cached before a slashing in the last Heze block.
    """

    def add_operation(spec, state, block, indices):
        block.body.attester_slashings.append(
            get_valid_attester_slashing_by_indices(
                spec, state, indices, signed_1=True, signed_2=True
            )
        )

    spec, post_spec, config = get_izar_transition_specs(spec, post_spec, fork_epoch)
    register_xmss_pubkeys(spec, state)
    yield from run_candidates_change_in_last_heze_block(
        spec, post_spec, config, state, fork_epoch, pre_tag, post_tag, add_operation
    )


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=66)])
@with_presets([MINIMAL], reason="too slow")
@always_bls
def test_client_split_exit_in_last_heze_block(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Prysm and Nimbus keep committees cached before an exit in the last Heze block.
    """

    # The exit removes the PQ registration, so the upgrade exits the validator
    def add_operation(spec, state, block, indices):
        for signed_exit in prepare_signed_exits(spec, state, indices):
            block.body.voluntary_exits.append(signed_exit)

    spec, post_spec, config = get_izar_transition_specs(spec, post_spec, fork_epoch)
    register_xmss_pubkeys(spec, state)
    advance_past_shard_committee_period(spec, state)
    yield from run_candidates_change_in_last_heze_block(
        spec, post_spec, config, state, fork_epoch, pre_tag, post_tag, add_operation
    )


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=4)])
@with_presets([MINIMAL], reason="too slow")
@always_bls
def test_client_split_builder_bid_in_first_izar_block(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Lodestar rejects a first Izar block that carries a builder's bid.
    """
    spec, post_spec, config = get_izar_transition_specs(spec, post_spec, fork_epoch)
    register_xmss_pubkeys(spec, state)
    register_builder_xmss_pubkeys(spec, state)
    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    # Finalize past the deposit epoch of the builder, so that it is active
    while state.slot < fork_slot - 2:
        state_transition_with_full_block(spec, state, fill_cur_epoch=True, fill_prev_epoch=True)
    yield "config", "cfg", config
    yield "pre", state

    blocks = [
        pre_tag(
            state_transition_with_full_block(spec, state, fill_cur_epoch=True, fill_prev_epoch=True)
        )
    ]
    state = upgrade_at_fork_slot(spec, post_spec, state, fork_epoch)
    builder_index = post_spec.BuilderIndex(0)
    assert post_spec.is_active_builder(state, builder_index)

    block = build_empty_block(post_spec, state)
    block.body.signed_execution_payload_bid = build_signed_bid(
        post_spec,
        state,
        builder_index,
        slot=state.slot,
        parent_block_hash=state.latest_block_hash,
        parent_block_root=block.parent_root,
        value=post_spec.Gwei(10**9),
    )
    post_spec.process_block(state, block)
    block.state_root = state.hash_tree_root()
    blocks.append(post_tag(sign_block(post_spec, state, block)))

    payment = state.builder_pending_payments[post_spec.SLOTS_PER_EPOCH]
    assert payment.withdrawal.amount == 10**9
    assert payment.withdrawal.builder_index == builder_index
    yield "blocks", blocks
    yield "post", state


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=2)])
@with_presets([MINIMAL], reason="too slow")
@always_bls
def test_client_split_slashing_of_voter_before_fork(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Lodestar underflows its previous target balance on a slashing of a voter of the last Heze epoch.
    """
    spec, post_spec, config = get_izar_transition_specs(spec, post_spec, fork_epoch)
    register_xmss_pubkeys(spec, state)
    yield "config", "cfg", config
    yield "pre", state

    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    blocks = []
    while state.slot < fork_slot - 1:
        signed_block = state_transition_with_full_block(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=True
        )
        blocks.append(pre_tag(signed_block))
    state = upgrade_at_fork_slot(spec, post_spec, state, fork_epoch)

    # The upgrade keeps the participation of the last Heze epoch, but no
    # validator is in the attesting set of that epoch
    voters = [
        index
        for index, flags in enumerate(state.previous_epoch_participation)
        if post_spec.has_flag(flags, post_spec.TIMELY_TARGET_FLAG_INDEX)
    ]
    assert len(post_spec.get_active_validator_indices(state, fork_epoch - 1)) == 0
    # The slashed validator proposes no block here
    index = next(index for index in voters if index not in state.proposer_lookahead)
    parent_root = build_empty_block(post_spec, state).parent_root
    slashing = get_double_vote_slashing(
        post_spec,
        state,
        index,
        slot=state.slot,
        source=state.current_justified_checkpoint,
        target=post_spec.Checkpoint(epoch=fork_epoch, root=parent_root),
        block_root=parent_root,
    )
    signed_block = _state_transition_and_sign_block_at_slot(
        post_spec, state, operation_dict={"attester_slashings": [slashing]}
    )
    blocks.append(post_tag(signed_block))
    assert state.validators[index].slashed

    # The balances that the slashing changed are read at the end of the epoch
    for _ in range(post_spec.SLOTS_PER_EPOCH):
        signed_block = state_transition_with_attestations(
            post_spec, state, fill_cur_epoch=True, fill_prev_epoch=False
        )
        blocks.append(post_tag(signed_block))
    assert state.current_justified_checkpoint.epoch == fork_epoch
    yield "blocks", blocks
    yield "post", state
