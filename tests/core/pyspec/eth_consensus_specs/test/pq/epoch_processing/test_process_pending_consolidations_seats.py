from eth_consensus_specs.test.context import spec_state_test, with_phases, with_presets
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.state import next_epoch
from eth_consensus_specs.test.helpers.withdrawals import (
    set_compounding_withdrawal_credential,
    set_eth1_withdrawal_credential_with_balance,
)

SLOW_MAINNET = "seat draws are slow with the mainnet seat count"


def request_consolidation(spec, state, source_index, target_index):
    address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=address)
    set_compounding_withdrawal_credential(spec, state, target_index)
    spec.process_consolidation_request(
        state,
        spec.ConsolidationRequest(
            source_address=address,
            source_pubkey=spec.Bytes48(
                spec.XMSS_DEPOSIT_PREFIX + state.validators[source_index].pubkey
            ),
            target_pubkey=spec.Bytes48(
                spec.XMSS_DEPOSIT_PREFIX + state.validators[target_index].pubkey
            ),
        ),
    )


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_seated_source_postponed_and_queue_continues(spec, state):
    """
    A seated source is accepted and queued first, but its exit is postponed
    while it is seated, so it is not withdrawable when the source queued after
    it is. That consolidation goes ahead, and the seated one stays queued.
    """
    next_epoch(spec, state)
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    next_epoch(spec, state)
    current_epoch = spec.get_current_epoch(state)
    seats = spec.get_seats(state, spec.compute_activation_exit_epoch(current_epoch) + 1)
    seated = seats[0]
    others = [
        index
        for index in spec.get_active_validator_indices(state, current_epoch)
        if index not in seats
    ]
    unseated, seated_target, unseated_target = others[:3]

    request_consolidation(spec, state, seated, seated_target)
    request_consolidation(spec, state, unseated, unseated_target)
    assert [pending.source_index for pending in state.pending_consolidations] == [
        seated,
        unseated,
    ]
    seated_exit = state.validators[seated].exit_epoch
    seated_withdrawable = state.validators[seated].withdrawable_epoch
    next_epoch(spec, state)
    # The seated source's exit moved by one epoch, with its withdrawable epoch
    assert state.validators[seated].exit_epoch == seated_exit + 1
    assert state.validators[seated].withdrawable_epoch == seated_withdrawable + 1

    # Move the unseated source to withdrawable, as if its delay had passed
    state.validators[unseated].withdrawable_epoch = spec.get_current_epoch(state)
    source_balance = state.validators[unseated].effective_balance
    source_total = state.balances[unseated]
    target_balance = state.balances[unseated_target]

    yield from run_epoch_processing_with(spec, state, "process_pending_consolidations")

    assert state.balances[unseated_target] == target_balance + source_balance
    assert state.balances[unseated] == source_total - source_balance
    assert len(state.pending_consolidations) == 1
    assert state.pending_consolidations[0].source_index == seated
    assert state.pending_consolidations[0].target_index == seated_target


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_postponed_consolidations_keep_order_and_drop_slashed(spec, state):
    """
    Sources that are not yet withdrawable keep their order at the back, a
    slashed source is dropped, and withdrawable sources are applied wherever
    they sit in the queue.
    """
    current_epoch = spec.get_current_epoch(state)
    next_epoch_ = current_epoch + 1
    sources = [0, 1, 2, 3, 4]
    targets = [10, 11, 12, 13, 14]
    withdrawable = [next_epoch_ + 5, next_epoch_, next_epoch_ + 7, None, next_epoch_]
    for source, epoch in zip(sources, withdrawable, strict=True):
        validator = state.validators[source]
        validator.exit_epoch = current_epoch
        if epoch is None:
            validator.slashed = True
            validator.withdrawable_epoch = next_epoch_ + 100
        else:
            validator.withdrawable_epoch = epoch
    state.pending_consolidations = spec.PendingConsolidations(
        data=[
            spec.PendingConsolidation(source_index=source, target_index=target)
            for source, target in zip(sources, targets, strict=True)
        ]
    )
    target_balances = [state.balances[target] for target in targets]

    yield "pre", state
    spec.process_pending_consolidations(state)
    yield "post", state

    assert [pending.source_index for pending in state.pending_consolidations] == [0, 2]
    for position in (1, 4):
        assert state.balances[targets[position]] > target_balances[position]
    for position in (0, 2, 3):
        assert state.balances[targets[position]] == target_balances[position]


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_chained_consolidation_past_postponed_source(spec, state):
    """
    With A -> B postponed and B -> C withdrawable, B -> C goes first and A -> B
    stays queued, to be applied to the exited B later, whose withdrawal sweep
    pays it out.
    """
    current_epoch = spec.get_current_epoch(state)
    source_a, source_b, target_c = 0, 1, 2
    for index in (source_a, source_b):
        state.validators[index].exit_epoch = current_epoch
    state.validators[source_a].withdrawable_epoch = current_epoch + 10
    state.validators[source_b].withdrawable_epoch = current_epoch + 1
    state.pending_consolidations = spec.PendingConsolidations(
        data=[
            spec.PendingConsolidation(source_index=source_a, target_index=source_b),
            spec.PendingConsolidation(source_index=source_b, target_index=target_c),
        ]
    )
    # Balance above the effective balance stays with B, for the sweep
    state.balances[source_b] += spec.EFFECTIVE_BALANCE_INCREMENT
    moved = state.validators[source_b].effective_balance
    target_balance = state.balances[target_c]
    source_b_balance = state.balances[source_b]

    yield "pre", state
    spec.process_pending_consolidations(state)
    yield "post", state

    assert state.balances[target_c] == target_balance + moved
    assert state.balances[source_b] == source_b_balance - moved == spec.EFFECTIVE_BALANCE_INCREMENT
    assert [pending.source_index for pending in state.pending_consolidations] == [source_a]
