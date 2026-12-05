from eth_consensus_specs.test.context import (
    get_copy_of_spec,
    spec_configured_state_test,
    spec_with_config_overrides,
    with_phases,
)
from eth_consensus_specs.test.helpers.attestations import (
    get_valid_attestation,
    run_attestation_processing,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.state import next_epoch, next_slots

# 48 seats for the 64 validators of the default test state
# The signer set applies from PQ_FORK_EPOCH, which the state's config must set
SMALL_SIGNER_SET = {"SIGNER_SET_SIZE": 48, "PQ_FORK_EPOCH": 0}


def _signers(spec, state, epoch):
    return sorted(int(index) for index in spec.get_signer_indices(state, spec.Epoch(epoch)))


def _non_signers(spec, state, epoch):
    signers = set(_signers(spec, state, epoch))
    return [index for index in range(len(state.validators)) if index not in signers]


def _set_previous_participation(spec, state, indices):
    all_flags = spec.ParticipationFlags(0)
    for flag_index in range(len(spec.PARTICIPATION_FLAG_WEIGHTS)):
        all_flags = spec.add_flag(all_flags, flag_index)
    for index in range(len(state.validators)):
        state.previous_epoch_participation[index] = spec.ParticipationFlags(0)
    for index in indices:
        state.previous_epoch_participation[index] = all_flags


def _to_epoch_two(spec, state):
    next_epoch(spec, state)
    next_epoch(spec, state)


@with_phases([PQ])
@spec_configured_state_test(SMALL_SIGNER_SET)
def test_signer_set_size_and_pre_fork_epochs(spec, state):
    epoch = spec.get_current_epoch(state)
    assert len(_signers(spec, state, epoch)) == spec.config.SIGNER_SET_SIZE
    assert len(_signers(spec, state, epoch)) < len(spec.get_active_validator_indices(state, epoch))
    # Before `PQ_FORK_EPOCH`, every active validator is a signer
    later_fork_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(spec), {"PQ_FORK_EPOCH": epoch + 1}
    )
    assert list(later_fork_spec.get_signer_indices(state, epoch)) == list(
        spec.get_active_validator_indices(state, epoch)
    )


@with_phases([PQ])
@spec_configured_state_test(SMALL_SIGNER_SET)
def test_justification_weighs_signer_set(spec, state):
    _to_epoch_two(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    signers = _signers(spec, state, previous_epoch)
    total = len(state.validators)
    # Just over two thirds of the signers attest. That is well under two thirds
    # of all active validators, which all have the same balance.
    attesters = signers[: (2 * len(signers)) // 3 + 1]
    assert 3 * len(attesters) >= 2 * len(signers)
    assert 3 * len(attesters) < 2 * total
    _set_previous_participation(spec, state, attesters)

    spec.process_justification_and_finalization(state)

    assert state.current_justified_checkpoint.epoch == previous_epoch
    assert state.justification_bits[1]


@with_phases([PQ])
@spec_configured_state_test(SMALL_SIGNER_SET)
def test_justification_needs_two_thirds_of_signers(spec, state):
    _to_epoch_two(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    signers = _signers(spec, state, previous_epoch)
    attesters = signers[: (2 * len(signers) - 1) // 3]
    assert 3 * len(attesters) < 2 * len(signers)
    _set_previous_participation(spec, state, attesters)

    spec.process_justification_and_finalization(state)

    assert not state.justification_bits[1]


def _flag_deltas_expected(spec, state, flag_index, participants):
    """
    Compute the expected deltas for one flag from the rule stated in the spec
    note: signers on their own flags over the signer set, non-signers the
    signers' average net reward per unit of base reward, floored at zero.
    """
    previous_epoch = spec.get_previous_epoch(state)
    signers = _signers(spec, state, previous_epoch)
    weight = int(spec.PARTICIPATION_FLAG_WEIGHTS[flag_index])
    increment = int(spec.EFFECTIVE_BALANCE_INCREMENT)
    weight_denominator = int(spec.WEIGHT_DENOMINATOR)
    signer_increments = (
        sum(int(state.validators[i].effective_balance) for i in signers) // increment
    )
    participating_increments = (
        sum(int(state.validators[i].effective_balance) for i in participants) // increment
    )
    rewards = {}
    penalties = {}
    base = {i: int(spec.get_base_reward(state, i)) for i in range(len(state.validators))}
    for i in signers:
        rewards[i], penalties[i] = 0, 0
        if i in participants:
            if not spec.is_in_inactivity_leak(state):
                rewards[i] = (
                    base[i]
                    * weight
                    * participating_increments
                    // (signer_increments * weight_denominator)
                )
        elif flag_index != spec.TIMELY_HEAD_FLAG_INDEX:
            penalties[i] = base[i] * weight // weight_denominator
    net = sum(rewards.values()) - sum(penalties.values())
    signer_base = sum(base[i] for i in signers)
    for i in _non_signers(spec, state, previous_epoch):
        rewards[i] = base[i] * net // signer_base if net > 0 else 0
        penalties[i] = 0
    return rewards, penalties


def _check_flag_deltas(spec, state, participants):
    for flag_index in range(len(spec.PARTICIPATION_FLAG_WEIGHTS)):
        rewards, penalties = spec.get_flag_index_deltas(state, flag_index)
        expected_rewards, expected_penalties = _flag_deltas_expected(
            spec, state, flag_index, participants
        )
        for index in range(len(state.validators)):
            assert rewards[index] == expected_rewards[index]
            assert penalties[index] == expected_penalties[index]


@with_phases([PQ])
@spec_configured_state_test(SMALL_SIGNER_SET)
def test_non_signers_earn_signer_average(spec, state):
    _to_epoch_two(spec, state)
    signers = _signers(spec, state, spec.get_previous_epoch(state))
    # Unequal balances, so that base rewards weigh the average
    for offset, index in enumerate(signers):
        state.validators[index].effective_balance -= (offset % 4) * spec.EFFECTIVE_BALANCE_INCREMENT
    participants = signers[: (3 * len(signers)) // 4]
    _set_previous_participation(spec, state, participants)
    _check_flag_deltas(spec, state, participants)

    # A non-signer earns less than a participating signer of the same balance
    # and more than an absent one
    rewards, penalties = spec.get_flag_index_deltas(state, spec.TIMELY_TARGET_FLAG_INDEX)
    non_signer = _non_signers(spec, state, spec.get_previous_epoch(state))[0]
    absent = signers[-1]
    full_participant = next(
        index
        for index in participants
        if state.validators[index].effective_balance
        == state.validators[non_signer].effective_balance
    )
    assert 0 < rewards[non_signer] < rewards[full_participant]
    assert rewards[absent] == 0
    assert penalties[absent] > 0
    assert penalties[non_signer] == 0


@with_phases([PQ])
@spec_configured_state_test(SMALL_SIGNER_SET)
def test_non_signers_earn_nothing_when_average_is_negative(spec, state):
    _to_epoch_two(spec, state)
    signers = _signers(spec, state, spec.get_previous_epoch(state))
    participants = signers[: len(signers) // 3]
    _set_previous_participation(spec, state, participants)
    _check_flag_deltas(spec, state, participants)

    rewards, penalties = spec.get_flag_index_deltas(state, spec.TIMELY_SOURCE_FLAG_INDEX)
    for index in _non_signers(spec, state, spec.get_previous_epoch(state)):
        assert rewards[index] == 0
        assert penalties[index] == 0


@with_phases([PQ])
@spec_configured_state_test(SMALL_SIGNER_SET)
def test_inactivity_leak_spares_non_signers(spec, state):
    _to_epoch_two(spec, state)
    # Put the chain in an inactivity leak
    state.finalized_checkpoint.epoch = 0
    for _ in range(spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY + 2):
        next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    previous_epoch = spec.get_previous_epoch(state)
    signers = _signers(spec, state, previous_epoch)
    non_signers = _non_signers(spec, state, previous_epoch)
    _set_previous_participation(spec, state, [])
    for index in range(len(state.validators)):
        state.inactivity_scores[index] = 100
    scores_before = [int(score) for score in state.inactivity_scores]

    spec.process_inactivity_updates(state)

    for index in signers:
        assert (
            state.inactivity_scores[index]
            == scores_before[index] + spec.config.INACTIVITY_SCORE_BIAS
        )
    for index in non_signers:
        assert state.inactivity_scores[index] == scores_before[index]

    _, penalties = spec.get_inactivity_penalty_deltas(state)
    denominator = int(spec.config.INACTIVITY_SCORE_BIAS) * int(
        spec.INACTIVITY_PENALTY_QUOTIENT_BELLATRIX
    )
    for index in signers:
        expected = (
            int(state.validators[index].effective_balance)
            * int(state.inactivity_scores[index])
            // denominator
        )
        assert expected > 0
        assert penalties[index] == expected
    for index in non_signers:
        assert penalties[index] == 0
    # In a leak, rewards are zero, so the signers' average is negative
    for flag_index in range(len(spec.PARTICIPATION_FLAG_WEIGHTS)):
        rewards, penalties = spec.get_flag_index_deltas(state, flag_index)
        for index in non_signers:
            assert rewards[index] == 0
            assert penalties[index] == 0


@with_phases([PQ])
@spec_configured_state_test(SMALL_SIGNER_SET)
def test_non_signer_scores_recover_without_leak(spec, state):
    _to_epoch_two(spec, state)
    assert not spec.is_in_inactivity_leak(state)
    previous_epoch = spec.get_previous_epoch(state)
    signers = _signers(spec, state, previous_epoch)
    non_signers = _non_signers(spec, state, previous_epoch)
    _set_previous_participation(spec, state, signers)
    for index in range(len(state.validators)):
        state.inactivity_scores[index] = 100

    spec.process_inactivity_updates(state)

    recovery = int(spec.config.INACTIVITY_SCORE_RECOVERY_RATE)
    for index in signers:
        assert state.inactivity_scores[index] == 100 - 1 - recovery
    for index in non_signers:
        assert state.inactivity_scores[index] == 100 - recovery


@with_phases([PQ])
@spec_configured_state_test(SMALL_SIGNER_SET)
def test_proposer_reward_scaled_to_active_balance(spec, state):
    next_slots(spec, state, spec.MIN_ATTESTATION_INCLUSION_DELAY_PQ)
    attestation = get_valid_attestation(
        spec, state, slot=state.slot - spec.MIN_ATTESTATION_INCLUSION_DELAY_PQ
    )
    attesters = spec.get_attesting_indices(state, attestation)
    proposer = spec.get_beacon_proposer_index(state)
    before = int(state.balances[proposer])

    yield from run_attestation_processing(spec, state, attestation)

    weights = spec.PARTICIPATION_FLAG_WEIGHTS
    denominator = int(spec.WEIGHT_DENOMINATOR)
    proposer_weight = int(spec.PROPOSER_WEIGHT)
    epoch = attestation.data.target.epoch
    numerator = sum(
        int(spec.get_base_reward(state, index)) * int(weights[flag])
        for index in attesters
        for flag in range(len(weights))
        if spec.has_flag(state.current_epoch_participation[index], flag)
    )
    unscaled = numerator // ((denominator - proposer_weight) * denominator // proposer_weight)
    increment = int(spec.EFFECTIVE_BALANCE_INCREMENT)
    active = sum(
        int(state.validators[i].effective_balance)
        for i in spec.get_active_validator_indices(state, epoch)
    )
    signer = sum(int(state.validators[i].effective_balance) for i in _signers(spec, state, epoch))
    expected = unscaled * (active // increment) // (signer // increment)
    assert unscaled > 0
    assert expected > unscaled
    assert int(state.balances[proposer]) - before == expected


@with_phases([PQ])
@spec_configured_state_test(SMALL_SIGNER_SET)
def test_slashing_penalty_measured_against_signer_set(spec, state):
    epoch = spec.get_current_epoch(state)
    signers = _signers(spec, state, epoch)
    slashed = signers[:3]
    for index in slashed:
        spec.slash_validator(state, index)
    # Move the slashed validators to the epoch that applies the correlation penalty
    for index in slashed:
        state.validators[index].withdrawable_epoch = epoch + spec.EPOCHS_PER_SLASHINGS_VECTOR // 2
    balances_before = [int(balance) for balance in state.balances]

    spec.process_slashings(state)

    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    signer_balance = sum(int(state.validators[i].effective_balance) for i in signers)
    adjusted = min(
        sum(int(amount) for amount in state.slashings)
        * spec.PROPORTIONAL_SLASHING_MULTIPLIER_BELLATRIX,
        signer_balance,
    )
    per_increment = adjusted // (signer_balance // increment)
    for index in slashed:
        expected = per_increment * (int(state.validators[index].effective_balance) // increment)
        assert expected > 0
        assert balances_before[index] - state.balances[index] == expected


@with_phases([PQ])
@spec_configured_state_test(SMALL_SIGNER_SET)
def test_builder_payment_quorum_over_previous_signers(spec, state):
    next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    signer_balance = sum(
        int(state.validators[i].effective_balance) for i in _signers(spec, state, previous_epoch)
    )
    numerator = int(spec.BUILDER_PAYMENT_THRESHOLD_NUMERATOR)
    denominator = int(spec.BUILDER_PAYMENT_THRESHOLD_DENOMINATOR)
    slots = int(spec.SLOTS_PER_EPOCH)
    expected = signer_balance // slots * numerator // denominator
    assert spec.get_builder_payment_quorum_threshold(state) == expected
    # Measured over all active validators, the quorum would be higher
    active_balance = int(spec.get_total_active_balance(state))
    assert expected < active_balance // slots * numerator // denominator


@with_phases([PQ])
@spec_configured_state_test(SMALL_SIGNER_SET)
def test_ptc_includes_non_signers(spec, state):
    epoch = spec.get_current_epoch(state)
    non_signers = set(_non_signers(spec, state, epoch))
    members = set()
    for offset in range(spec.SLOTS_PER_EPOCH):
        slot = spec.Slot(spec.compute_start_slot_at_epoch(epoch) + offset)
        members |= {int(index) for index in spec.compute_ptc(state, slot)}
    assert members & non_signers
    assert members <= {int(i) for i in spec.get_active_validator_indices(state, epoch)}


@with_phases([PQ])
@spec_configured_state_test(SMALL_SIGNER_SET)
def test_committee_fraction_over_signers(spec, state):
    epoch = spec.get_current_epoch(state)
    signers = _signers(spec, state, epoch)
    spec.slash_validator(state, signers[0])
    signer_balance = sum(
        int(state.validators[i].effective_balance)
        for i in signers
        if not state.validators[i].slashed
    )
    boost = int(spec.config.PROPOSER_SCORE_BOOST)
    expected = signer_balance // int(spec.SLOTS_PER_EPOCH) * boost // 100
    assert spec.calculate_committee_fraction(state, spec.config.PROPOSER_SCORE_BOOST) == expected
