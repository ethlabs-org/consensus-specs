from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.pq.attesting_set import set_previous_participation
from eth_consensus_specs.test.helpers.state import next_epoch


def split_attesting_sets(spec, state):
    """
    Advance past the first two epochs, then make three quarters of the
    validators the core of the previous and current epochs, and the rest their
    orbit.
    """
    for _ in range(3):
        next_epoch(spec, state)
    indices = list(range(len(state.validators)))
    core, orbit = indices[: len(indices) * 3 // 4], indices[len(indices) * 3 // 4 :]
    for epoch in (spec.get_previous_epoch(state), spec.get_current_epoch(state)):
        state.attesting_sets[epoch % spec.ATTESTING_SET_EPOCHS] = spec.AttestingSet(
            epoch=epoch,
            core=spec.AttestingSetIndices(data=core),
            orbit=spec.AttestingSetIndices(data=orbit),
            orbit_candidate_count=spec.Uint64(len(orbit)),
        )
    return core, orbit


def balance(state, indices):
    return sum(int(state.validators[index].effective_balance) for index in indices)


def largest_minority(state, core):
    """
    The longest prefix of ``core`` with less than two thirds of its stake.
    """
    voters = []
    for index in core:
        if 3 * balance(state, voters + [index]) >= 2 * balance(state, core):
            return voters
        voters.append(index)
    raise AssertionError("the whole core is below two thirds of itself")


def smallest_supermajority(state, core):
    voters = largest_minority(state, core)
    return voters + [core[len(voters)]]


def run_justification(spec, state, voters):
    previous_epoch = spec.get_previous_epoch(state)
    set_previous_participation(spec, state, voters)
    yield from run_epoch_processing_with(spec, state, "process_justification_and_finalization")
    return state.current_justified_checkpoint.epoch == previous_epoch


@with_phases([PQ])
@spec_state_test
def test_orbit_target_votes_do_not_justify(spec, state):
    """
    Just under two thirds of the core and the whole orbit vote for the target:
    two thirds of the attesting set, but not of the core, so nothing justifies.
    """
    core, orbit = split_attesting_sets(spec, state)
    voters = largest_minority(state, core) + orbit
    assert 3 * balance(state, voters) >= 2 * balance(state, core + orbit)
    justified = yield from run_justification(spec, state, voters)
    assert not justified


@with_phases([PQ])
@spec_state_test
def test_core_justifies_without_orbit(spec, state):
    """
    Two thirds of the core vote for the target and the orbit does not: less than
    two thirds of the attesting set, but the target justifies.
    """
    core, orbit = split_attesting_sets(spec, state)
    voters = smallest_supermajority(state, core)
    assert 3 * balance(state, voters) < 2 * balance(state, core + orbit)
    justified = yield from run_justification(spec, state, voters)
    assert justified
