from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_phases,
)
from eth_consensus_specs.test.helpers.attestations import (
    next_epoch_with_attestations,
    state_transition_with_full_block,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.pq.inactive_set import (
    ADDRESS,
    free_places,
    move_to_inactive_set,
    set_fork_in_past,
)

CAP = 60


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_inactive_set_paid_and_refilled_over_epochs(spec, state):
    """
    Blocks with full attestations over several epochs after the fork: the
    inactive set is paid every epoch, two validators exit, and the two largest
    registered validators in the inactive set fill their places.
    """
    set_fork_in_past(spec, state)
    inactive = [1, 2, 3, 4]
    for index in inactive:
        move_to_inactive_set(spec, state, index, registered=index != 4)
    state.validators[3].effective_balance = 40 * spec.EFFECTIVE_BALANCE_INCREMENT
    state.balances[3] = 40 * spec.EFFECTIVE_BALANCE_INCREMENT
    free_places(spec, state, [10, 11])
    # Advance to the start of an epoch for the attestation helper
    spec.process_slots(state, state.slot + spec.SLOTS_PER_EPOCH - state.slot % spec.SLOTS_PER_EPOCH)
    pre_balances = [int(balance) for balance in state.balances]

    yield "pre", state
    blocks = []
    for _ in range(4):
        _, new_blocks, state = next_epoch_with_attestations(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=True
        )
        blocks += new_blocks
    yield "blocks", blocks
    yield "post", state

    current_epoch = spec.get_current_epoch(state)
    for index in inactive:
        assert int(state.balances[index]) > pre_balances[index]
    # 3 (40 ETH) and then 1 (lower index) fill the two places; 4 never does
    assert state.validators[3].activation_epoch < spec.FAR_FUTURE_EPOCH
    assert state.validators[1].activation_epoch < spec.FAR_FUTURE_EPOCH
    assert state.validators[2].activation_epoch == spec.FAR_FUTURE_EPOCH
    assert state.validators[4].activation_epoch == spec.FAR_FUTURE_EPOCH
    assert len(spec.get_active_validator_indices(state, current_epoch)) <= CAP


@with_phases([PQ])
@spec_state_test
def test_inactive_set_full_exit_then_attestations_same_epoch(spec, state):
    """
    A full exit from the inactive set, then attestations in later blocks of the
    same epoch: the inactive-set total, and so the base reward behind the
    proposer reward, stays the same until the epoch ends.
    """
    inactive = [1, 2]
    for index in inactive:
        move_to_inactive_set(spec, state, index, registered=False)
    spec.process_slots(state, state.slot + spec.SLOTS_PER_EPOCH)
    pre_total = spec.get_total_inactive_set_balance(state)
    pre_per_increment = spec.get_base_reward_per_increment(state)
    requests = spec.ExecutionRequests(
        withdrawals=spec.WithdrawalRequests.of(
            spec.WithdrawalRequest(
                source_address=ADDRESS,
                validator_pubkey=spec.Bytes48(
                    spec.XMSS_DEPOSIT_PREFIX + state.validators[1].pubkey
                ),
                amount=spec.FULL_EXIT_REQUEST_AMOUNT,
            )
        )
    )

    yield "pre", state
    blocks = []
    # The parent's payload carries the full exit request
    block = build_empty_block_for_next_slot(spec, state)
    bid = block.body.signed_execution_payload_bid.message
    bid.execution_requests_root = spec.hash_tree_root(requests)
    bid.block_hash = spec.Hash32(b"\x42" * 32)
    blocks.append(
        state_transition_with_full_block(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=False, block=block
        )
    )
    # The next block processes it, with attestations
    block = build_empty_block_for_next_slot(spec, state)
    block.body.signed_execution_payload_bid.message.parent_block_hash = (
        state.latest_execution_payload_bid.block_hash
    )
    block.body.parent_execution_requests = requests
    blocks.append(
        state_transition_with_full_block(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=False, block=block
        )
    )
    current_epoch = spec.get_current_epoch(state)
    assert state.validators[1].exit_epoch == current_epoch + 1
    # A later block of the same epoch, with attestations
    blocks.append(
        state_transition_with_full_block(spec, state, fill_cur_epoch=True, fill_prev_epoch=False)
    )
    assert spec.get_current_epoch(state) == current_epoch
    assert spec.is_in_inactive_set(state.validators[1], current_epoch)
    assert spec.get_total_inactive_set_balance(state) == pre_total
    assert spec.get_base_reward_per_increment(state) == pre_per_increment
    yield "blocks", blocks
    yield "post", state
