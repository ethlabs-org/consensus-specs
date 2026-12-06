from eth_consensus_specs.test.context import (
    default_activation_threshold,
    single_phase,
    spec_test,
    with_custom_state,
    with_matching_spec_config,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.fork_choice import (
    add_payload_attestation_message,
    add_payload_vote_checks,
    output_head_check,
)
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.signatures import get_payload_attestation_message_signature
from eth_consensus_specs.test.helpers.payload_attestation import (
    ptc_size_balances,
    setup_verified_parent_with_distinct_ptc,
)


def timely_threshold(spec, store, block_root):
    """The number of "yes" votes that a timely payload must exceed."""
    return (
        len(store.payload_timeliness_vote[block_root]) // spec.PAYLOAD_TIMELY_THRESHOLD_DENOMINATOR
    )


def send_vote(spec, store, block_root, block_state, position, test_steps, payload_present):
    data = spec.PayloadAttestationData(
        beacon_block_root=block_root,
        slot=block_state.slot,
        payload_present=payload_present,
        blob_data_available=True,
    )
    ptc_message = spec.PayloadAttestationMessage(
        validator_index=spec.ValidatorIndex(position), data=data
    )
    ptc_message.signature = get_payload_attestation_message_signature(
        spec, block_state, ptc_message, privkeys[position]
    )
    yield from add_payload_attestation_message(spec, store, ptc_message, test_steps)


@with_phases([PQ])
@spec_test
@with_custom_state(balances_fn=ptc_size_balances, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
def test_equivocating_member_counts_as_absent(spec, state):
    """
    A member that votes "no" and then "yes" is cleared, so the "yes" votes of
    the others stay at the threshold. Keeping the later vote would put them
    above it.
    """
    store, block_root, block_state, test_steps = yield from setup_verified_parent_with_distinct_ptc(
        spec, state
    )

    yield from send_vote(spec, store, block_root, block_state, 0, test_steps, payload_present=False)
    for position in range(timely_threshold(spec, store, block_root) + 1):
        yield from send_vote(
            spec, store, block_root, block_state, position, test_steps, payload_present=True
        )

    assert store.payload_timeliness_vote[block_root][0] is None
    assert store.payload_data_availability_vote[block_root][0] is None
    assert not spec.payload_timeliness(store, block_root, timely=True)
    add_payload_vote_checks(store, block_root, test_steps)
    output_head_check(spec, store, test_steps)
    yield "steps", test_steps


@with_phases([PQ])
@spec_test
@with_custom_state(balances_fn=ptc_size_balances, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
def test_equivocation_order_does_not_matter(spec, state):
    """
    A member that votes "yes" and then "no" is cleared as well, and a repeated
    vote does not count as a second one.
    """
    store, block_root, block_state, test_steps = yield from setup_verified_parent_with_distinct_ptc(
        spec, state
    )

    for position in range(timely_threshold(spec, store, block_root) + 1):
        yield from send_vote(
            spec, store, block_root, block_state, position, test_steps, payload_present=True
        )
    yield from send_vote(spec, store, block_root, block_state, 1, test_steps, payload_present=True)
    assert spec.payload_timeliness(store, block_root, timely=True)

    yield from send_vote(spec, store, block_root, block_state, 0, test_steps, payload_present=False)

    assert store.payload_timeliness_vote[block_root][0] is None
    assert store.payload_timeliness_vote[block_root][1]
    assert not spec.payload_timeliness(store, block_root, timely=True)
    assert not spec.payload_timeliness(store, block_root, timely=False)
    add_payload_vote_checks(store, block_root, test_steps)
    output_head_check(spec, store, test_steps)
    yield "steps", test_steps
