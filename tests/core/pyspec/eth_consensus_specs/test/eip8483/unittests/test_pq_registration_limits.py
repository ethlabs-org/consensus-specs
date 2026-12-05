import pytest

from eth_consensus_specs.test.context import single_phase, spec_test, with_phases
from eth_consensus_specs.test.helpers.constants import EIP8483


def execution_requests(spec, validator_count, builder_count):
    return spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests(
            data=[spec.ValidatorPQRegistrationRequest()] * validator_count
        ),
        builder_pq_registrations=spec.BuilderPQRegistrationRequests(
            data=[spec.BuilderPQRegistrationRequest()] * builder_count
        ),
    )


@with_phases([EIP8483])
@spec_test
@single_phase
def test_pq_registration_request_limits(spec):
    assert spec.MAX_VALIDATOR_PQ_REGISTRATION_REQUESTS_PER_PAYLOAD == 1024
    assert spec.MAX_BUILDER_PQ_REGISTRATION_REQUESTS_PER_PAYLOAD == 1024

    # The old builder limit of 16 and the counts just above it are now accepted
    for builder_count in [16, 17, 1024]:
        spec.verify_execution_requests_limits(execution_requests(spec, 0, builder_count))
    with pytest.raises(spec.GossipReject, match="builder PQ registration"):
        spec.verify_execution_requests_limits(execution_requests(spec, 0, 1025))

    spec.verify_execution_requests_limits(execution_requests(spec, 1024, 0))
    with pytest.raises(spec.GossipReject, match="validator PQ registration"):
        spec.verify_execution_requests_limits(execution_requests(spec, 1025, 0))
