import hashlib

from eth_consensus_specs.test.context import spec_configured_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.pq.reserve import (
    remove_attester_record,
    set_previous_participation,
)
from eth_consensus_specs.test.helpers.state import next_epoch

ORBIT = {"ORBIT_SIZE": 4}
CANDIDATES = list(range(1, 13))
UNREGISTERED = [13, 14]


def setup_reserve(spec, state):
    """
    Leave ``CANDIDATES`` as registered validators of the reserve and
    ``UNREGISTERED`` as unregistered ones; everyone else stays in the core.
    Start after the genesis epoch, since a candidate's eligibility epoch must
    be before the epoch it is drawn for.
    """
    next_epoch(spec, state)
    for index in CANDIDATES + UNREGISTERED:
        remove_attester_record(spec, state, index)
    state.validator_pq_registrations = spec.ValidatorPQRegistrations(
        data=[
            registration
            for registration in state.validator_pq_registrations
            if registration.validator_index not in UNREGISTERED
        ]
    )


def candidate_count(spec, state, epoch):
    """
    The registered validators of the reserve at ``epoch``: seat refills may have
    moved some of ``CANDIDATES`` into the core since the setup.
    """
    return len([index for index in CANDIDATES if not spec.is_core_validator(state, index, epoch)])


def flag_deltas(spec, state):
    return [
        spec.get_flag_index_deltas(state, flag)
        for flag in range(len(spec.PARTICIPATION_FLAG_WEIGHTS))
    ]


@with_phases([PQ])
@spec_configured_state_test(ORBIT)
def test_orbit_is_drawn_from_registered_reserve(spec, state):
    setup_reserve(spec, state)
    epoch = spec.get_current_epoch(state)

    assert list(spec.get_orbit_candidate_indices(state, epoch)) == CANDIDATES
    orbit = list(spec.get_orbit_indices(state, epoch))
    assert len(orbit) == spec.config.ORBIT_SIZE
    assert orbit == sorted(set(orbit))
    assert set(orbit) <= set(CANDIDATES)
    # The orbit attests with the core, and is not in the reserve at its epoch
    core = [
        index for index in range(len(state.validators)) if index not in CANDIDATES + UNREGISTERED
    ]
    assert list(spec.get_active_validator_indices(state, epoch)) == sorted(core + orbit)
    for index in CANDIDATES:
        assert spec.is_attesting_validator(state, index, epoch) == (index in orbit)
        assert spec.is_reserve_validator(state, index, epoch) == (index not in orbit)
        assert not spec.is_core_validator(state, index, epoch)


@with_phases([PQ])
@spec_configured_state_test(ORBIT)
def test_orbit_draw_ignores_effective_balance(spec, state):
    """
    Over many seeds every candidate is drawn about equally often, whether it
    holds 32 ETH or 64 times that.
    """
    setup_reserve(spec, state)
    large = CANDIDATES[: len(CANDIDATES) // 2]
    for index in large:
        state.validators[index].effective_balance = 2048 * spec.EFFECTIVE_BALANCE_INCREMENT
    epoch = spec.get_current_epoch(state)
    mix_index = (
        epoch + spec.EPOCHS_PER_HISTORICAL_VECTOR - spec.MIN_SEED_LOOKAHEAD - 1
    ) % spec.EPOCHS_PER_HISTORICAL_VECTOR
    draws = 300
    counts = dict.fromkeys(CANDIDATES, 0)
    for seed in range(draws):
        state.randao_mixes[mix_index] = hashlib.sha256(seed.to_bytes(8, "little")).digest()
        for index in spec.get_orbit_indices(state, epoch):
            counts[index] += 1
    expected = draws * int(spec.config.ORBIT_SIZE) / len(CANDIDATES)
    for index in CANDIDATES:
        assert 0.7 * expected < counts[index] < 1.3 * expected
    large_share = sum(counts[index] for index in large) / sum(counts.values())
    assert 0.4 < large_share < 0.6


@with_phases([PQ])
@spec_configured_state_test(ORBIT)
def test_orbit_in_committees(spec, state):
    setup_reserve(spec, state)
    epoch = spec.get_current_epoch(state)
    orbit = set(spec.get_orbit_indices(state, epoch))
    members = set()
    for slot in range(
        spec.compute_start_slot_at_epoch(epoch), spec.compute_start_slot_at_epoch(epoch + 1)
    ):
        for committee_index in range(spec.get_committee_count_per_slot(state, epoch)):
            members.update(
                spec.get_beacon_committee(
                    state, spec.Slot(slot), spec.CommitteeIndex(committee_index)
                )
            )
    for index in CANDIDATES + UNREGISTERED:
        assert (index in members) == (index in orbit)


@with_phases([PQ])
@spec_configured_state_test(ORBIT)
def test_orbit_flag_rewards_and_penalties_scaled(spec, state):
    setup_reserve(spec, state)
    next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    orbit = list(spec.get_orbit_indices(state, previous_epoch))
    hit, miss = orbit[0], orbit[1]
    idle = next(index for index in CANDIDATES if index not in orbit)
    core = 0
    participants = set(spec.get_active_validator_indices(state, previous_epoch)) - {miss}
    set_previous_participation(spec, state, participants)
    assert state.validators[hit].effective_balance == state.validators[core].effective_balance

    deltas = flag_deltas(spec, state)
    # Before scaling, an orbit validator is credited as a core one
    assert all(rewards[hit] == rewards[core] > 0 for rewards, _ in deltas)
    scale = (candidate_count(spec, state, previous_epoch), len(orbit))
    expected_hit = sum(rewards[hit] * scale[0] // scale[1] for rewards, _ in deltas)
    expected_miss = sum(penalties[miss] * scale[0] // scale[1] for _, penalties in deltas)
    assert expected_miss > 0
    pre = [int(balance) for balance in state.balances]

    spec.process_rewards_and_penalties(state)
    spec.process_reserve_rewards(state)

    assert int(state.balances[hit]) - pre[hit] == expected_hit
    assert pre[miss] - int(state.balances[miss]) == expected_miss
    assert int(state.balances[core]) - pre[core] == sum(rewards[core] for rewards, _ in deltas)
    # A registered validator outside the orbit is paid nothing that epoch
    assert int(state.balances[idle]) == pre[idle]
    # An unregistered one is still paid as the reserve
    assert int(state.balances[UNREGISTERED[0]]) > pre[UNREGISTERED[0]]


@with_phases([PQ])
@spec_configured_state_test(ORBIT)
def test_orbit_inactivity_penalty_not_scaled(spec, state):
    setup_reserve(spec, state)
    for _ in range(int(spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY) + 2):
        next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    previous_epoch = spec.get_previous_epoch(state)
    miss = spec.get_orbit_indices(state, previous_epoch)[0]
    core = 0
    set_previous_participation(spec, state, set())
    state.inactivity_scores[miss] = state.inactivity_scores[core] = 100

    deltas = flag_deltas(spec, state)
    _, inactivity = spec.get_inactivity_penalty_deltas(state)
    # The same inactivity penalty as a core validator's
    assert inactivity[miss] == inactivity[core] > 0
    scaled = sum(
        penalties[miss]
        * candidate_count(spec, state, previous_epoch)
        // int(spec.config.ORBIT_SIZE)
        for _, penalties in deltas
    )
    pre = int(state.balances[miss])

    spec.process_rewards_and_penalties(state)

    assert pre - int(state.balances[miss]) == scaled + inactivity[miss]


@with_phases([PQ])
@spec_configured_state_test(ORBIT)
def test_no_orbit_before_upgrade(spec, state):
    setup_reserve(spec, state)
    next_epoch(spec, state)
    epoch = spec.get_current_epoch(state)
    assert len(spec.get_orbit_indices(state, epoch)) == 4
    state.fork.epoch = epoch
    assert spec.get_orbit_indices(state, epoch - 1) == []


@with_phases([PQ])
@spec_configured_state_test(ORBIT)
def test_late_registration_joins_candidates_after_shuffling_is_fixed(spec, state):
    """
    A late registration in a block of the current epoch changes neither the
    orbit of the current epoch nor that of the next, whose shuffling is fixed,
    and makes its validator a candidate from the epoch after.
    """
    setup_reserve(spec, state)
    next_epoch(spec, state)
    epoch = spec.get_current_epoch(state)
    late = UNREGISTERED[0]
    pre = [list(spec.get_orbit_indices(state, e)) for e in (epoch, epoch + 1)]
    registration = spec.ValidatorPQRegistration(validator_index=late)
    # As `process_validator_pq_registration_request` does
    state.validator_pq_registrations.append(registration)
    state.validators[late].activation_eligibility_epoch = epoch + 1

    assert [list(spec.get_orbit_indices(state, e)) for e in (epoch, epoch + 1)] == pre
    assert late not in spec.get_orbit_candidate_indices(state, epoch + 1)
    assert late in spec.get_orbit_candidate_indices(state, epoch + 2)
