from eth_consensus_specs.test.context import (
    expect_assertion_error,
    spec_state_test,
    with_phases,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.deposits import prepare_deposit_request
from eth_consensus_specs.test.helpers.keys import privkeys, pubkeys, xmss_builder_pubkeys
from eth_consensus_specs.test.helpers.preregistrations import (
    build_pq_builder_preregistration_request,
    build_pq_validator_preregistration_request,
    builder_preregistration_withdrawal_credentials,
    preregistration_withdrawal_credentials,
)
from eth_consensus_specs.test.helpers.withdrawals import set_parent_block_full

FRESH_INDEX = len(privkeys) - 1


def run_parent_execution_payload_processing(spec, state, requests, valid=True):
    """
    Commit ``requests`` to a full parent and process them through the next
    block.
    """
    set_parent_block_full(spec, state)
    state.latest_execution_payload_bid.execution_requests_root = spec.hash_tree_root(requests)

    block = build_empty_block_for_next_slot(spec, state)
    block.body.parent_execution_requests = requests
    spec.process_slots(state, block.slot)

    yield "pre", state
    yield "block", block

    if not valid:
        expect_assertion_error(lambda: spec.process_parent_execution_payload(state, block))
        yield "post", None
        return

    spec.process_parent_execution_payload(state, block)
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_parent_payload_validator_preregistration_stored(spec, state):
    request = build_pq_validator_preregistration_request(
        spec, FRESH_INDEX, preregistration_withdrawal_credentials(spec)
    )
    requests = spec.ExecutionRequests(
        validator_preregistrations=spec.ValidatorPreregistrationRequests(data=[request]),
    )

    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert len(state.validator_preregistrations) == 1
    assert state.validator_preregistrations[0].pubkey == request.pubkey
    assert (
        state.validator_preregistrations[0].expiry_epoch
        == spec.get_current_epoch(state) + spec.PREREGISTRATION_EXPIRY_EPOCHS
    )


@with_phases([PQ])
@spec_state_test
def test_parent_payload_deposit_first_for_same_pubkey(spec, state):
    deposit_request = prepare_deposit_request(
        spec,
        len(state.validators),
        spec.MIN_ACTIVATION_BALANCE,
        pubkey=pubkeys[FRESH_INDEX],
        privkey=privkeys[FRESH_INDEX],
        withdrawal_credentials=preregistration_withdrawal_credentials(spec, b"\x77"),
    )
    preregistration_request = build_pq_validator_preregistration_request(
        spec, FRESH_INDEX, preregistration_withdrawal_credentials(spec)
    )
    requests = spec.ExecutionRequests(
        deposits=spec.DepositRequests(data=[deposit_request]),
        validator_preregistrations=spec.ValidatorPreregistrationRequests(
            data=[preregistration_request]
        ),
    )
    pre_pending_deposits = len(state.pending_deposits)

    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert len(state.pending_deposits) == pre_pending_deposits + 1
    assert len(state.validator_preregistrations) == 0


@with_phases([PQ])
@spec_state_test
def test_max_validator_preregistration_requests(spec, state):
    requests = spec.ExecutionRequests(
        validator_preregistrations=spec.ValidatorPreregistrationRequests(
            data=[spec.ValidatorPreregistrationRequest()]
            * spec.MAX_VALIDATOR_PREREGISTRATION_REQUESTS_PER_PAYLOAD
        ),
    )

    yield from run_parent_execution_payload_processing(spec, state, requests)


@with_phases([PQ])
@spec_state_test
def test_invalid_too_many_validator_preregistration_requests(spec, state):
    requests = spec.ExecutionRequests(
        validator_preregistrations=spec.ValidatorPreregistrationRequests(
            data=[spec.ValidatorPreregistrationRequest()]
            * (spec.MAX_VALIDATOR_PREREGISTRATION_REQUESTS_PER_PAYLOAD + 1)
        ),
    )

    yield from run_parent_execution_payload_processing(spec, state, requests, valid=False)


@with_phases([PQ])
@spec_state_test
def test_parent_payload_builder_preregistration_stored(spec, state):
    request = build_pq_builder_preregistration_request(
        spec, len(xmss_builder_pubkeys) - 1, builder_preregistration_withdrawal_credentials(spec)
    )
    requests = spec.ExecutionRequests(
        builder_preregistrations=spec.BuilderPreregistrationRequests(data=[request]),
    )

    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert len(state.builder_preregistrations) == 1
    assert state.builder_preregistrations[0].pubkey == request.pubkey
    assert (
        state.builder_preregistrations[0].expiry_epoch
        == spec.get_current_epoch(state) + spec.PREREGISTRATION_EXPIRY_EPOCHS
    )


@with_phases([PQ])
@spec_state_test
def test_max_builder_preregistration_requests(spec, state):
    requests = spec.ExecutionRequests(
        builder_preregistrations=spec.BuilderPreregistrationRequests(
            data=[spec.BuilderPreregistrationRequest()]
            * spec.MAX_BUILDER_PREREGISTRATION_REQUESTS_PER_PAYLOAD
        ),
    )

    yield from run_parent_execution_payload_processing(spec, state, requests)


@with_phases([PQ])
@spec_state_test
def test_invalid_too_many_builder_preregistration_requests(spec, state):
    requests = spec.ExecutionRequests(
        builder_preregistrations=spec.BuilderPreregistrationRequests(
            data=[spec.BuilderPreregistrationRequest()]
            * (spec.MAX_BUILDER_PREREGISTRATION_REQUESTS_PER_PAYLOAD + 1)
        ),
    )

    yield from run_parent_execution_payload_processing(spec, state, requests, valid=False)


@with_phases([PQ])
@spec_state_test
def test_parent_payload_voluntary_exit_request(spec, state):
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    validator_index = 0
    requests = spec.ExecutionRequests(
        voluntary_exits=spec.VoluntaryExitRequests(
            data=[spec.VoluntaryExitRequest(pubkey=state.validators[validator_index].pubkey)]
        ),
    )

    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert state.validators[validator_index].exit_epoch < spec.FAR_FUTURE_EPOCH


@with_phases([PQ])
@spec_state_test
def test_max_voluntary_exit_requests(spec, state):
    requests = spec.ExecutionRequests(
        voluntary_exits=spec.VoluntaryExitRequests(
            data=[spec.VoluntaryExitRequest()] * spec.MAX_VOLUNTARY_EXIT_REQUESTS_PER_PAYLOAD
        ),
    )

    yield from run_parent_execution_payload_processing(spec, state, requests)


@with_phases([PQ])
@spec_state_test
def test_invalid_too_many_voluntary_exit_requests(spec, state):
    requests = spec.ExecutionRequests(
        voluntary_exits=spec.VoluntaryExitRequests(
            data=[spec.VoluntaryExitRequest()] * (spec.MAX_VOLUNTARY_EXIT_REQUESTS_PER_PAYLOAD + 1)
        ),
    )

    yield from run_parent_execution_payload_processing(spec, state, requests, valid=False)


# How a full post-fork parent's PQ registration request lists are treated.
# "accept" is the behaviour of the spec (and of upstream pq 0ee8a0e2f): the
# lists are bounded by their limits but neither required empty nor applied.
# "reject" is the alternative under discussion: nonempty lists are invalid
# after the fork. Only the selected expectation is checked.
POST_FORK_REGISTRATION_POLICY = "accept"


def post_fork_registration_requests(spec, validator_count, builder_count):
    """
    Execution requests of a full post-fork parent that carry ``validator_count``
    validator and ``builder_count`` builder PQ registration requests.
    """
    validator_request = spec.ValidatorPQRegistrationRequest(
        source_address=spec.ExecutionAddress(b"\x11" * 20),
        validator_pubkey=spec.BLSPubkey(b"\x22" * 48),
        pq_data=spec.Bytes64(b"\x33" * 64),
    )
    builder_request = spec.BuilderPQRegistrationRequest(
        source_address=spec.ExecutionAddress(b"\x44" * 20),
        builder_pubkey=spec.BLSPubkey(b"\x55" * 48),
        pq_data=spec.Bytes32(b"\x66" * 32),
    )
    return spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests(
            data=[validator_request] * validator_count
        ),
        builder_pq_registrations=spec.BuilderPQRegistrationRequests(
            data=[builder_request] * builder_count
        ),
    )


def run_post_fork_registration_lists(spec, state, validator_count, builder_count):
    """
    Process a full post-fork parent whose lists are within their limits, and
    check the selected policy.
    """
    assert (
        spec.compute_epoch_at_slot(state.latest_execution_payload_bid.slot)
        >= spec.config.PQ_FORK_EPOCH
    )
    assert 0 < validator_count <= spec.MAX_VALIDATOR_PQ_REGISTRATION_REQUESTS_PER_PAYLOAD
    assert 0 < builder_count <= spec.MAX_BUILDER_PQ_REGISTRATION_REQUESTS_PER_PAYLOAD
    requests = post_fork_registration_requests(spec, validator_count, builder_count)
    pre_validators = state.validators.copy()
    pre_builders = state.builders.copy()
    pre_validator_preregistrations = state.validator_preregistrations.copy()
    pre_builder_preregistrations = state.builder_preregistrations.copy()

    if POST_FORK_REGISTRATION_POLICY == "reject":
        yield from run_parent_execution_payload_processing(spec, state, requests, valid=False)
        return

    yield from run_parent_execution_payload_processing(spec, state, requests)
    # The registrations are not applied
    assert state.validators == pre_validators
    assert state.builders == pre_builders
    assert state.validator_preregistrations == pre_validator_preregistrations
    assert state.builder_preregistrations == pre_builder_preregistrations


@with_phases([PQ])
@spec_state_test
def test_post_fork_parent_pq_registration_lists(spec, state):
    yield from run_post_fork_registration_lists(spec, state, 2, 3)


@with_phases([PQ])
@spec_state_test
def test_post_fork_parent_pq_registration_lists_at_limits(spec, state):
    yield from run_post_fork_registration_lists(
        spec,
        state,
        spec.MAX_VALIDATOR_PQ_REGISTRATION_REQUESTS_PER_PAYLOAD,
        spec.MAX_BUILDER_PQ_REGISTRATION_REQUESTS_PER_PAYLOAD,
    )


@with_phases([PQ])
@spec_state_test
def test_invalid_post_fork_parent_too_many_validator_pq_registrations(spec, state):
    requests = post_fork_registration_requests(
        spec, spec.MAX_VALIDATOR_PQ_REGISTRATION_REQUESTS_PER_PAYLOAD + 1, 1
    )

    yield from run_parent_execution_payload_processing(spec, state, requests, valid=False)


@with_phases([PQ])
@spec_state_test
def test_invalid_post_fork_parent_too_many_builder_pq_registrations(spec, state):
    requests = post_fork_registration_requests(
        spec, 1, spec.MAX_BUILDER_PQ_REGISTRATION_REQUESTS_PER_PAYLOAD + 1
    )

    yield from run_parent_execution_payload_processing(spec, state, requests, valid=False)
