"""
Review probes for the end of the upgrade epoch (area 3 of the PQ consensus
review). The upgrade path is Heze -> Izar -> PQ at one epoch, as #6044 does in
one Izar upgrade.
"""

from eth_consensus_specs.test.context import (
    expect_assertion_error,
    spec_test,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.attestations import (
    get_valid_attestation,
    state_transition_with_full_block,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.pq.attestations import state_transition_with_attestations
from eth_consensus_specs.test.helpers.pq.registrations import (
    register_builder_xmss_pubkeys,
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.pq.upgrade import upgrade_to_pq
from eth_consensus_specs.test.helpers.state import next_epoch


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
def test_review_registered_builder_payment_uses_attesting_set_quorum(spec, phases, state):
    """
    A pending payment of the last Heze epoch, for a builder that registered,
    is judged at the end of the upgrade epoch against the quorum of the new
    attesting set, while its weight was counted from Heze's committees. One
    below Heze's quorum is paid. The same payment of an unregistered builder
    is judged at the upgrade with Heze's quorum and is not paid.
    """
    post_spec = phases[PQ]
    half = len(state.validators) // 2
    register_xmss_pubkeys(spec, state, range(half))
    register_builder_xmss_pubkeys(spec, state, range(1, len(state.builders)))
    next_epoch(spec, state)
    heze_quorum = spec.get_builder_payment_quorum_threshold(state)
    weight = heze_quorum * 3 // 4
    registered = spec.BuilderPendingWithdrawal(
        fee_recipient=spec.ExecutionAddress(b"\x42" * 20),
        amount=spec.EFFECTIVE_BALANCE_INCREMENT,
        builder_index=1,
    )
    unregistered = spec.BuilderPendingWithdrawal(
        fee_recipient=spec.ExecutionAddress(b"\x43" * 20),
        amount=spec.EFFECTIVE_BALANCE_INCREMENT,
        builder_index=0,
    )
    state.builder_pending_payments[0] = spec.BuilderPendingPayment(
        weight=weight, withdrawal=registered
    )
    state.builder_pending_payments[1] = spec.BuilderPendingPayment(
        weight=weight, withdrawal=unregistered
    )

    post = upgrade_to_pq(post_spec, state)
    izar_quorum = post_spec.get_builder_payment_quorum_threshold(post)
    print("Heze quorum", heze_quorum, "Izar quorum", izar_quorum, "weight", weight)
    assert izar_quorum <= weight < heze_quorum
    assert post.builder_pending_payments[1] == post_spec.BuilderPendingPayment()
    assert unregistered not in post.builder_pending_withdrawals

    before = len(post.builder_pending_withdrawals)
    post_spec.process_slots(post, post.slot + post_spec.SLOTS_PER_EPOCH)
    assert registered in list(post.builder_pending_withdrawals)[before:]


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
def test_review_fork_epoch_justification(spec, phases, state):
    """
    Full participation across the upgrade. A block of the upgrade epoch that
    includes a vote of the last Heze slot is invalid, since the epoch before
    the upgrade has an empty attesting set. With full participation the
    upgrade epoch is justified at its end and F-1 finalized.
    """
    post_spec = phases[PQ]
    register_xmss_pubkeys(spec, state)
    fork_epoch = 3
    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    while state.slot < fork_slot - 1:
        state_transition_with_full_block(spec, state, fill_cur_epoch=True, fill_prev_epoch=True)
    last_vote = get_valid_attestation(spec, state, slot=state.slot, signed=False)
    assert last_vote.data.target.epoch == fork_epoch - 1
    print("at F-1 end (Heze): justified", state.current_justified_checkpoint.epoch)
    spec.process_slots(state, fork_slot)
    print(
        "after Heze end of F-1: justified",
        state.current_justified_checkpoint.epoch,
        "finalized",
        state.finalized_checkpoint.epoch,
    )
    state = upgrade_to_pq(post_spec, state)

    # A block of F that carries the last F-1 slot's vote is invalid
    probe = state.copy()
    block = build_empty_block_for_next_slot(post_spec, probe)
    attestation = post_spec.Attestation(
        aggregation_bits=last_vote.aggregation_bits,
        data=last_vote.data,
        committee_bits=last_vote.committee_bits,
        signature=post_spec.XMSSSignatures(
            data=[post_spec.XMSSSignature()] * sum(1 for bit in last_vote.aggregation_bits if bit)
        ),
    )
    block.body.attestations.append(attestation)
    post_spec.process_slots(probe, block.slot)
    assert len(post_spec.get_active_validator_indices(probe, fork_epoch - 1)) == 0
    expect_assertion_error(lambda: post_spec.process_block(probe, block))
    import traceback
    try:
        post_spec.process_attestation(probe, attestation, probe.slot - 1)
    except AssertionError:
        print("process_attestation fails at:", [l for l in traceback.format_exc().splitlines() if "assert " in l])

    # Full participation through F
    while state.slot < fork_slot + post_spec.SLOTS_PER_EPOCH - 1:
        state_transition_with_attestations(
            post_spec, state, fill_cur_epoch=True, fill_prev_epoch=False
        )
    post_spec.process_slots(state, fork_slot + post_spec.SLOTS_PER_EPOCH)
    print(
        "after end of F: justified",
        state.current_justified_checkpoint.epoch,
        "finalized",
        state.finalized_checkpoint.epoch,
        "bits",
        list(state.justification_bits),
    )
    assert state.current_justified_checkpoint.epoch == fork_epoch
    yield "post", state
