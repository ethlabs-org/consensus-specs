from eth_consensus_specs.test.context import single_phase, spec_test, with_phases
from eth_consensus_specs.test.helpers.constants import HEZE, PQ


@with_phases([HEZE, PQ])
@spec_test
@single_phase
def test_validator_pq_registration_predeploy_record(spec):
    registration = spec.ValidatorPQRegistrationRequest(
        source_address=b"\x11" * 20,
        validator_pubkey=b"\x22" * 48,
        pq_data=b"\x33" * 80,
        sweep_threshold=0x1234,
    )
    # A consolidation zeroes the first 32 bytes of its PQ data and puts the
    # target's public key in the last 48
    consolidation = spec.ValidatorPQRegistrationRequest(
        source_address=b"\x55" * 20,
        validator_pubkey=b"\x44" * 48,
        pq_data=b"\x00" * 32 + b"\x22" * 48,
        sweep_threshold=0,
    )
    requests = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests(
            data=[registration, consolidation]
        )
    )
    first = b"\x11" * 20 + b"\x22" * 48 + b"\x33" * 80 + b"\x34\x12"
    second = b"\x55" * 20 + b"\x44" * 48 + b"\x00" * 32 + b"\x22" * 48 + b"\x00\x00"
    assert len(first) == len(second) == 150
    encoded = [spec.VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE + first + second]
    assert spec.get_execution_requests_list(requests) == encoded
    assert spec.get_execution_requests(encoded) == requests
