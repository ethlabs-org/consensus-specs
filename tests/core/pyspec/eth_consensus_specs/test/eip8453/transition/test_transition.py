from eth_consensus_specs.test.context import (
    ForkMeta,
    get_copy_of_spec,
    spec_with_config_overrides,
    with_fork_metas,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block,
    build_empty_block_for_next_slot,
    sign_block,
)
from eth_consensus_specs.test.helpers.constants import EIP8453, PQ
from eth_consensus_specs.test.helpers.deposits import prepare_deposit_request
from eth_consensus_specs.test.helpers.fork_transition import state_transition_across_slots
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.preregistrations import (
    build_pq_validator_preregistration_request,
    preregistration_withdrawal_credentials,
)
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block

FRESH_INDEX = len(privkeys) - 1


@with_fork_metas([ForkMeta(pre_fork_name=PQ, post_fork_name=EIP8453, fork_epoch=2)])
def test_transition_full_last_pre_fork_payload(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that the first EIP-8453 block can build on the full payload of the
    last PQ block and apply its execution requests, which have the same type
    on both sides of the fork.
    """
    # The chain starts in PQ, so PQ is active from genesis on both sides of the
    # fork, and PQ blocks are not checked as blocks on pre-PQ parents
    spec, _ = spec_with_config_overrides(
        get_copy_of_spec(spec), {"PQ_FORK_EPOCH": spec.GENESIS_EPOCH}
    )
    post_spec, output_config = spec_with_config_overrides(
        get_copy_of_spec(post_spec),
        {"PQ_FORK_EPOCH": spec.GENESIS_EPOCH, "EIP8453_FORK_EPOCH": fork_epoch},
    )
    deposit = prepare_deposit_request(spec, len(state.validators), spec.MIN_ACTIVATION_BALANCE)
    preregistration = build_pq_validator_preregistration_request(
        spec, FRESH_INDEX, preregistration_withdrawal_credentials(spec)
    )
    requests = spec.ExecutionRequests(
        deposits=spec.DepositRequests.of(deposit),
        validator_preregistrations=spec.ValidatorPreregistrationRequests.of(preregistration),
    )
    # Consumers replay with this config, which holds both fork epochs
    yield "config", "cfg", output_config
    yield "pre", state

    # Build blocks up to the last pre-fork slot, whose bid commits to ``requests``
    last_pre_fork_slot = spec.Uint64(fork_epoch) * spec.SLOTS_PER_EPOCH - 1
    blocks = [
        pre_tag(block)
        for block in state_transition_across_slots(spec, state, last_pre_fork_slot - 1)
    ]
    block = build_empty_block_for_next_slot(spec, state)
    bid = block.body.signed_execution_payload_bid.message
    bid.execution_requests_root = spec.hash_tree_root(requests)
    bid.block_hash = spec.Hash32(b"\x42" * 32)
    blocks.append(pre_tag(state_transition_and_sign_block(spec, state, block)))
    assert state.slot == last_pre_fork_slot

    spec.process_slots(state, state.slot + 1)
    state = post_spec.upgrade_to_eip8453(state)

    # The first EIP-8453 block builds on the full parent and carries its requests
    block = build_empty_block(post_spec, state, slot=state.slot)
    block.body.signed_execution_payload_bid.message.parent_block_hash = (
        state.latest_execution_payload_bid.block_hash
    )
    block.body.parent_execution_requests = post_spec.ssz_deserialize(
        post_spec.ExecutionRequests, spec.ssz_serialize(requests)
    )
    pre_pending_deposits_len = len(state.pending_deposits)
    pre_preregistrations_len = len(state.validator_preregistrations)
    post_spec.process_block(state, block)
    block.state_root = state.hash_tree_root()
    blocks.append(post_tag(sign_block(post_spec, state, block)))

    assert state.latest_block_hash == post_spec.Hash32(b"\x42" * 32)
    assert len(state.pending_deposits) == pre_pending_deposits_len + 1
    assert state.pending_deposits[-1].amount == spec.MIN_ACTIVATION_BALANCE
    assert len(state.validator_preregistrations) == pre_preregistrations_len + 1
    assert state.validator_preregistrations[-1].pubkey == preregistration.pubkey

    yield "blocks", blocks
    yield "post", state
