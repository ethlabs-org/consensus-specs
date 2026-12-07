from eth_consensus_specs.test.context import spec_state_test, with_phases, with_presets
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.pq.voting import get_smallest_two_thirds, set_participation
from eth_consensus_specs.test.helpers.state import next_epoch


def prepare_voters(spec, state):
    """
    Advance to an epoch late enough for justification, and return the voters
    of the previous and the current epoch, each half of the active validators.
    """
    for _ in range(3):
        next_epoch(spec, state)
    previous_voters = spec.get_voting_validator_indices(state, spec.get_previous_epoch(state))
    current_voters = spec.get_voting_validator_indices(state, spec.get_current_epoch(state))
    active = spec.get_active_validator_indices(state, spec.get_current_epoch(state))
    assert 2 * len(current_voters) == len(active)
    return previous_voters, current_voters


def run_justification(spec, state, previous_participants, current_participants):
    target = [spec.TIMELY_TARGET_FLAG_INDEX]
    set_participation(
        spec,
        state,
        spec.get_previous_epoch(state),
        dict.fromkeys(previous_participants, target),
    )
    set_participation(
        spec,
        state,
        spec.get_current_epoch(state),
        dict.fromkeys(current_participants, target),
    )
    yield from run_epoch_processing_with(spec, state, "process_justification_and_finalization")


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
def test_current_epoch_justified_by_two_thirds_of_voters(spec, state):
    """
    Two thirds of the stake of the epoch's voters justify it, although it is
    only a third of the active stake.
    """
    _, current_voters = prepare_voters(spec, state)
    participants = get_smallest_two_thirds(spec, state, current_voters)
    current_epoch = spec.get_current_epoch(state)

    yield from run_justification(spec, state, [], participants)

    assert state.current_justified_checkpoint.epoch == current_epoch
    assert state.justification_bits[0]


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
def test_current_epoch_not_justified_below_two_thirds_of_voters(spec, state):
    """
    One voter short of two thirds of the voters' stake does not justify the
    epoch, even when every validator that does not vote has the target flag.
    """
    _, current_voters = prepare_voters(spec, state)
    participants = get_smallest_two_thirds(spec, state, current_voters)[:-1]
    others = set(spec.get_active_validator_indices(state, spec.get_current_epoch(state)))
    others -= current_voters
    pre_justified = state.current_justified_checkpoint.copy()

    yield from run_justification(spec, state, [], participants + sorted(others))

    assert state.current_justified_checkpoint == pre_justified
    assert not state.justification_bits[0]


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
def test_each_epoch_weighed_against_its_own_voters(spec, state):
    """
    The voters of the current epoch that do not vote in the previous one have
    twice the stake, so the two epochs' voting stakes differ. Two thirds of
    each epoch's own voting stake justifies each, which it would not if either
    were weighed against the other epoch's voters.
    """
    previous_voters, current_voters = prepare_voters(spec, state)
    for index in current_voters - previous_voters:
        state.validators[index].effective_balance = 2 * spec.MAX_EFFECTIVE_BALANCE
    previous_participants = get_smallest_two_thirds(spec, state, previous_voters)
    current_participants = get_smallest_two_thirds(spec, state, current_voters)

    def balance(indices):
        return sum(int(state.validators[index].effective_balance) for index in indices)

    previous_total, current_total = balance(previous_voters), balance(current_voters)
    assert 3 * balance(previous_participants) < 2 * current_total
    assert previous_total < current_total

    current_epoch = spec.get_current_epoch(state)

    yield from run_justification(spec, state, previous_participants, current_participants)

    assert state.justification_bits[1]
    assert state.justification_bits[0]
    assert state.current_justified_checkpoint.epoch == current_epoch


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
def test_current_epoch_not_justified_by_two_thirds_of_previous_voters(spec, state):
    """
    The current epoch's voters have more stake than the previous epoch's.
    Current votes worth two thirds of the previous voters' stake, but less than
    two thirds of the current voters' stake, do not justify the current epoch.
    """
    previous_voters, current_voters = prepare_voters(spec, state)
    for index in current_voters - previous_voters:
        state.validators[index].effective_balance = 2 * spec.MAX_EFFECTIVE_BALANCE

    def balance(indices):
        return sum(int(state.validators[index].effective_balance) for index in indices)

    previous_total, current_total = balance(previous_voters), balance(current_voters)
    participants = []
    for index in sorted(current_voters):
        if 3 * balance(participants) >= 2 * previous_total:
            break
        participants.append(index)
    assert 3 * balance(participants) >= 2 * previous_total
    assert 3 * balance(participants) < 2 * current_total
    pre_justified = state.current_justified_checkpoint.copy()

    yield from run_justification(spec, state, [], participants)

    assert not state.justification_bits[0]
    assert state.current_justified_checkpoint == pre_justified
