import hashlib

from eth_consensus_specs.test.context import (
    expect_assertion_error,
    spec_configured_state_test,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.pq.attesting_set import (
    get_core,
    NO_ORBIT,
    remove_from_attesting_sets,
    set_previous_participation,
)
from eth_consensus_specs.test.helpers.state import next_epoch

ETH = 10**9
CAP = 48
# Enough churn that the core can take an entrant in one epoch
CHURN = {"CONSOLIDATION_CHURN_LIMIT_QUOTIENT": 16}
# No churn: no entrant can displace a core validator
NO_CHURN = {"CONSOLIDATION_CHURN_LIMIT_QUOTIENT": 2**40}


def run_attesting_set_update(spec, state):
    yield from run_epoch_processing_with(spec, state, "process_attesting_set_update")


def set_effective_balance(spec, state, index, eth):
    state.validators[index].effective_balance = eth * ETH
    state.balances[index] = eth * ETH


def outside_core(spec, state, indices):
    """
    Leave the validators at ``indices`` out of every attesting set held.
    """
    for index in indices:
        remove_from_attesting_sets(spec, state, index)


def target_epoch(spec, state):
    return spec.get_current_epoch(state) + spec.MIN_SEED_LOOKAHEAD + 1


@with_phases([PQ])
@spec_configured_state_test({**NO_ORBIT, **CHURN, "CORE_SIZE": CAP})
def test_larger_candidate_replaces_smallest_core_validator(spec, state):
    """
    A candidate outside a full core that holds more than its smallest validator
    takes its place in the epoch after next; the smallest, at the highest index
    on a tie, leaves.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    set_effective_balance(spec, state, outside[0], 40)
    epoch = target_epoch(spec, state)
    previous = get_core(spec, state, epoch - 1)
    assert len(previous) == CAP
    smallest = max(previous)

    yield from run_attesting_set_update(spec, state)

    core = get_core(spec, state, epoch)
    assert outside[0] in core
    assert smallest not in core
    assert len(core) == CAP
    assert state.core_entry_balance == 0


@with_phases([PQ])
@spec_configured_state_test({**NO_ORBIT, **CHURN, "CORE_SIZE": CAP})
def test_tie_keeps_core_validator(spec, state):
    """
    A candidate outside the core that holds as much as its smallest validator
    does not enter.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    epoch = target_epoch(spec, state)
    previous = get_core(spec, state, epoch - 1)

    yield from run_attesting_set_update(spec, state)

    assert get_core(spec, state, epoch) == previous


@with_phases([PQ])
@spec_configured_state_test({**NO_ORBIT, "CORE_SIZE": CAP})
def test_entry_budget_accumulates_while_entrant_waits(spec, state):
    """
    An entrant larger than one epoch's entry churn waits while the budget
    grows by the churn at each update, enters once it is covered, and the
    budget then resets.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    churn = int(spec.get_core_entry_churn_limit(state))
    assert churn > 0
    # Covered by three epochs of churn, not by two
    set_effective_balance(spec, state, outside[0], 3 * churn // ETH)
    assert state.validators[outside[0]].effective_balance > 2 * churn
    epoch = target_epoch(spec, state)
    # The update overwrites the previous epoch's set, which the epoch
    # processing before the last update still reads
    previous = spec.get_previous_epoch(state) % spec.ATTESTING_SET_EPOCHS
    previous_set = state.attesting_sets[previous].copy()
    for epochs in (1, 2):
        spec.process_attesting_set_update(state)
        assert outside[0] not in get_core(spec, state, epoch)
        assert state.core_entry_balance == epochs * churn
    state.attesting_sets[previous] = previous_set

    yield from run_attesting_set_update(spec, state)

    assert outside[0] in get_core(spec, state, epoch)
    assert state.core_entry_balance == 0


@with_phases([PQ])
@spec_configured_state_test({**CHURN, "CORE_SIZE": CAP, "ORBIT_SIZE": 4})
def test_orbit_drawn_from_candidates_outside_core(spec, state):
    """
    The orbit is drawn from the candidates outside the core, and records their
    effective balance.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    epoch = target_epoch(spec, state)

    yield from run_attesting_set_update(spec, state)

    attesting_set = spec.get_attesting_set(state, epoch)
    assert attesting_set.epoch == epoch
    assert attesting_set.orbit_pool_balance == spec.get_total_balance(state, set(outside))
    assert len(attesting_set.orbit) > 0
    assert list(attesting_set.orbit) == sorted(set(attesting_set.orbit))
    assert set(attesting_set.orbit) <= set(outside)
    assert list(spec.get_active_validator_indices(state, epoch)) == sorted(
        list(attesting_set.core) + list(attesting_set.orbit)
    )


@with_phases([PQ])
@spec_configured_state_test({**CHURN, "CORE_SIZE": CAP, "ORBIT_SIZE": 2})
def test_orbit_draw_follows_effective_balance(spec, state):
    """
    Over many seeds a candidate is drawn in proportion to its effective balance,
    or every time once that proportion reaches one, and the orbit holds about
    ``ORBIT_SIZE`` validators.
    """
    next_epoch(spec, state)
    outside = [spec.ValidatorIndex(index) for index in range(CAP, len(state.validators))]
    outside_core(spec, state, outside)
    large, small = outside[0], outside[1:]
    # The large candidate holds half the pool, so it is always drawn
    state.validators[large].effective_balance = 32 * ETH * len(small)
    epoch = target_epoch(spec, state)
    draws = 400
    counts = dict.fromkeys(outside, 0)
    sizes = []
    for seed in range(draws):
        mix = hashlib.sha256(seed.to_bytes(8, "little")).digest()
        mix_index = (epoch - spec.MIN_SEED_LOOKAHEAD - 1) % spec.EPOCHS_PER_HISTORICAL_VECTOR
        state.randao_mixes[mix_index] = mix
        orbit = spec.compute_orbit(state, epoch, outside)
        sizes.append(len(orbit))
        for index in orbit:
            counts[index] += 1
    assert counts[large] == draws
    # Each small candidate holds 1 / (2 len(small)) of the pool: drawn with
    # probability 1 / len(small), 400 / len(small) times in expectation
    small_draws = sum(counts[index] for index in small)
    assert 0.8 * draws < small_draws < 1.2 * draws
    assert 1.6 < sum(sizes) / draws < 2.4


@with_phases([PQ])
@spec_configured_state_test({**CHURN, "CORE_SIZE": CAP, "ORBIT_SIZE": 2})
def test_orbit_scale_is_inverse_draw_probability(spec, state):
    """
    An orbit validator's scale is the pool's effective balance over ``ORBIT_SIZE``
    times its own, and one when that is at most one.
    """
    pool_balance = 1000 * ETH
    attesting_set = spec.AttestingSet(
        epoch=0, core=[], orbit=[CAP, CAP + 1], orbit_pool_balance=pool_balance
    )
    state.validators[CAP].effective_balance = 32 * ETH
    state.validators[CAP + 1].effective_balance = 600 * ETH
    assert spec.get_orbit_scale(state, attesting_set, CAP) == (1000, 2 * 32)
    assert spec.get_orbit_scale(state, attesting_set, CAP + 1) == (1, 1)


@with_phases([PQ])
@spec_configured_state_test({**CHURN, "CORE_SIZE": CAP, "ORBIT_SIZE": 4})
def test_orbit_flag_deltas_scaled_inactivity_not(spec, state):
    """
    The flag rewards and penalties of an orbit validator are divided by its draw
    probability; its inactivity penalty is not.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    # Fill the attesting sets of the previous and current epochs with an orbit
    for epoch in (spec.get_previous_epoch(state), spec.get_current_epoch(state)):
        core = get_core(spec, state, epoch)
        state.attesting_sets[epoch % spec.ATTESTING_SET_EPOCHS] = spec.compute_attesting_set(
            state, epoch, core, spec.get_attesting_candidates(state, epoch)
        )
    previous_epoch = spec.get_previous_epoch(state)
    attesting_set = spec.get_attesting_set(state, previous_epoch)
    hit, miss = attesting_set.orbit[0], attesting_set.orbit[1]
    core = attesting_set.core[0]
    participants = set(spec.get_active_validator_indices(state, previous_epoch)) - {miss}
    set_previous_participation(spec, state, participants)
    # The inverse of each one's draw probability, in increments
    pool = sum(int(state.validators[index].effective_balance) // ETH for index in outside)

    def scale(index):
        own = spec.config.ORBIT_SIZE * (int(state.validators[index].effective_balance) // ETH)
        return (pool, own) if pool > own else (1, 1)

    assert scale(hit)[0] > scale(hit)[1]
    deltas = [
        spec.get_flag_index_deltas(state, flag)
        for flag in range(len(spec.PARTICIPATION_FLAG_WEIGHTS))
    ]
    _, inactivity = spec.get_inactivity_penalty_deltas(state)
    expected_hit = sum(rewards[hit] * scale(hit)[0] // scale(hit)[1] for rewards, _ in deltas)
    expected_miss = sum(
        penalties[miss] * scale(miss)[0] // scale(miss)[1] for _, penalties in deltas
    )
    expected_miss += inactivity[miss]
    assert expected_hit > 0
    assert expected_miss > 0
    pre = [int(balance) for balance in state.balances]

    spec.process_rewards_and_penalties(state)

    assert int(state.balances[hit]) - pre[hit] == expected_hit - inactivity[hit]
    assert pre[miss] - int(state.balances[miss]) == expected_miss
    assert int(state.balances[core]) - pre[core] == sum(rewards[core] for rewards, _ in deltas)
    # A candidate outside the orbit earns nothing
    idle = next(index for index in outside if index not in attesting_set.orbit)
    assert int(state.balances[idle]) == pre[idle]


@with_phases([PQ])
@spec_configured_state_test({**NO_ORBIT, "CORE_SIZE": CAP})
def test_read_outside_held_epochs_fails(spec, state):
    """
    A read of an epoch whose attesting set the state does not hold fails, rather
    than returning the set of an epoch three apart.
    """
    next_epoch(spec, state)
    next_epoch(spec, state)
    current_epoch = spec.get_current_epoch(state)
    for epoch in (current_epoch - 1, current_epoch, current_epoch + 1):
        spec.get_attesting_set(state, epoch)
    expect_assertion_error(lambda: spec.get_attesting_set(state, current_epoch - 2))
    expect_assertion_error(lambda: spec.get_attesting_set(state, current_epoch + 2))
    yield "post", None


@with_phases([PQ])
@spec_configured_state_test({**NO_ORBIT, **CHURN, "CORE_SIZE": CAP})
def test_no_core_entry_during_inactivity_leak(spec, state):
    """
    During an inactivity leak no candidate enters the core, however large, and
    the budget gains no churn; a core validator that exits still leaves, and
    the budget keeps its effective balance.
    """
    for _ in range(spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY + 2):
        next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    set_effective_balance(spec, state, outside[0], 64)
    state.core_entry_balance = spec.Gwei(ETH)
    leaver = 0
    state.validators[leaver].exit_epoch = spec.get_current_epoch(state)
    epoch = target_epoch(spec, state)

    yield from run_attesting_set_update(spec, state)

    core = get_core(spec, state, epoch)
    assert outside[0] not in core
    assert leaver not in core
    assert len(core) == CAP - 1
    assert state.core_entry_balance == ETH + state.validators[leaver].effective_balance


@with_phases([PQ])
@spec_configured_state_test({**NO_ORBIT, **NO_CHURN, "CORE_SIZE": CAP})
def test_seat_freed_during_leak_refills_after_it(spec, state):
    """
    A seat freed during an inactivity leak stays empty while it lasts, and
    once finality resumes the effective balance that left refills it, with no
    churn.
    """
    for _ in range(spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY + 2):
        next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    leaver = 0
    state.validators[leaver].exit_epoch = spec.get_current_epoch(state)
    epoch = target_epoch(spec, state)
    next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    assert len(get_core(spec, state, epoch)) == CAP - 1
    assert state.core_entry_balance == state.validators[leaver].effective_balance

    # Finality resumes before the next epoch's update
    state.finalized_checkpoint.epoch = spec.get_previous_epoch(state)
    next_epoch(spec, state)
    assert not spec.is_in_inactivity_leak(state)

    core = get_core(spec, state, epoch + 1)
    assert outside[0] in core
    assert len(core) == CAP
    assert state.core_entry_balance == 0
    yield "post", None


@with_phases([PQ])
@spec_configured_state_test({**NO_ORBIT, **NO_CHURN, "CORE_SIZE": CAP})
def test_seat_freed_by_exit_refills_with_equal_balance(spec, state):
    """
    With no churn, a seat freed by an exit is filled in the next update by a
    candidate of the leaver's effective balance, funded by what left.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    leaver = 0
    epoch = target_epoch(spec, state)
    state.validators[leaver].exit_epoch = epoch
    assert spec.get_core_entry_churn_limit(state) == 0
    assert state.core_entry_balance == 0
    assert state.validators[outside[0]].effective_balance == (
        state.validators[leaver].effective_balance
    )

    yield from run_attesting_set_update(spec, state)

    core = get_core(spec, state, epoch)
    assert leaver not in core
    assert outside[0] in core
    assert outside[1] not in core
    assert len(core) == CAP
    assert state.core_entry_balance == 0


@with_phases([PQ])
@spec_configured_state_test({**NO_ORBIT, **NO_CHURN, "CORE_SIZE": CAP})
def test_larger_entrant_waits_for_excess_over_freed_seat(spec, state):
    """
    When a 32 ETH core validator exits and the largest waiting candidate holds
    ``MAX_EFFECTIVE_BALANCE_PQ``, the freed balance does not cover it: it waits
    for the excess, the seat stays empty, and the budget keeps what left.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    big = outside[0]
    set_effective_balance(spec, state, big, spec.MAX_EFFECTIVE_BALANCE_PQ // ETH)
    leaver = 0
    assert state.validators[leaver].effective_balance == 32 * ETH
    epoch = target_epoch(spec, state)
    state.validators[leaver].exit_epoch = epoch

    yield from run_attesting_set_update(spec, state)

    core = get_core(spec, state, epoch)
    assert big not in core
    assert outside[1] not in core
    assert len(core) == CAP - 1
    assert state.core_entry_balance == 32 * ETH


def set_max_balance(spec, state, index):
    """
    Give the validator at ``index`` compounding credentials that cap its
    effective balance at ``MAX_EFFECTIVE_BALANCE_PQ``, and that balance.
    """
    max_eth = spec.MAX_EFFECTIVE_BALANCE_PQ // ETH
    validator = state.validators[index]
    validator.withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX
        + int(max_eth).to_bytes(2, "little")
        + b"\x00" * 9
        + validator.withdrawal_credentials[12:]
    )
    set_effective_balance(spec, state, index, max_eth)


@with_phases([PQ])
@spec_configured_state_test({**NO_ORBIT, **NO_CHURN, "CORE_SIZE": CAP})
def test_leak_banks_at_most_max_effective_balance(spec, state):
    """
    Two core validators of ``MAX_EFFECTIVE_BALANCE_PQ`` leave during a leak,
    but the budget banks only one ``MAX_EFFECTIVE_BALANCE_PQ``. After the
    leak, one freed seat refills at once; the other refills later, from a
    departure.
    """
    first, second, later = 0, 1, 2
    for index in (first, second, later):
        set_max_balance(spec, state, index)
    for _ in range(spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY + 2):
        next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    for index in outside[:2]:
        set_max_balance(spec, state, index)

    # Both leave during the leak
    for index in (first, second):
        state.validators[index].exit_epoch = spec.get_current_epoch(state)
    epoch = target_epoch(spec, state)
    next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    assert len(get_core(spec, state, epoch)) == CAP - 2
    assert state.core_entry_balance == spec.MAX_EFFECTIVE_BALANCE_PQ

    # Finality resumes: the banked balance refills one seat
    state.finalized_checkpoint.epoch = spec.get_previous_epoch(state)
    epoch = target_epoch(spec, state)
    next_epoch(spec, state)
    assert not spec.is_in_inactivity_leak(state)
    core = get_core(spec, state, epoch)
    assert outside[0] in core
    assert outside[1] not in core
    assert len(core) == CAP - 1
    assert state.core_entry_balance == 0

    # A later departure funds the other; the leak penalties are restored
    for index in (later, outside[1]):
        set_max_balance(spec, state, index)
    state.finalized_checkpoint.epoch = spec.get_previous_epoch(state)
    epoch = target_epoch(spec, state)
    state.validators[later].exit_epoch = epoch
    next_epoch(spec, state)
    core = get_core(spec, state, epoch)
    assert later not in core
    assert outside[1] in core
    assert len(core) == CAP - 1
    yield "post", None
