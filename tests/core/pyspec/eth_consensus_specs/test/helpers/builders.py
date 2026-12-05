"""Helper functions for builder registry management in tests."""

from eth_consensus_specs.test.helpers.forks import is_post_pq
from eth_consensus_specs.test.helpers.registry import append_builder, get_builders


def get_builder_payment_quorum(spec, state, payment_index=0):
    """
    Return the quorum that the pending payment at ``payment_index`` of the
    previous-epoch half must reach when the current epoch ends. From PQ on, the
    quorum depends on the payment's slot.
    """
    if not is_post_pq(spec):
        return spec.get_builder_payment_quorum_threshold(state)
    start_slot = spec.compute_start_slot_at_epoch(spec.get_current_epoch(state) - 1)
    return spec.get_builder_payment_quorum_threshold(state, spec.Slot(start_slot + payment_index))


def add_builder_to_registry(
    spec,
    state,
    builder_index,
    pubkey=None,
    execution_address=None,
    balance=None,
    deposit_epoch=None,
    withdrawable_epoch=None,
):
    """
    Add or update a builder in state.builders registry.

    Args:
        spec: The spec object
        state: The beacon state to modify
        builder_index: The index for the builder in the registry
        pubkey: Builder's public key (default: derived from builder_index)
        execution_address: Builder's execution layer address (default: derived from builder_index)
        balance: Builder's balance in Gwei (default: spec.MIN_DEPOSIT_AMOUNT)
        deposit_epoch: Epoch when builder deposited (default: 0)
        withdrawable_epoch: Epoch when builder can withdraw (default: spec.FAR_FUTURE_EPOCH)
    """
    # Grow registry if needed
    while len(state.builders) <= builder_index:
        append_builder(spec, state, spec.Builder())

    # Set builder properties. The default pubkey has the length of the fork's
    # pubkey type, BLS before PQ and XMSS from PQ onwards.
    pubkey_length = len(state.builders[builder_index].pubkey)
    state.builders[builder_index].pubkey = (
        pubkey if pubkey is not None else builder_index.to_bytes(pubkey_length, "little")
    )
    builder = get_builders(spec, state)[builder_index]
    builder.execution_address = (
        execution_address if execution_address is not None else builder_index.to_bytes(20, "little")
    )
    builder.balance = balance if balance is not None else spec.MIN_DEPOSIT_AMOUNT
    builder.deposit_epoch = deposit_epoch if deposit_epoch is not None else 0
    builder.withdrawable_epoch = (
        withdrawable_epoch if withdrawable_epoch is not None else spec.FAR_FUTURE_EPOCH
    )
    builder.version = 0
