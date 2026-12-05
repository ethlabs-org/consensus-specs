from eth_consensus_specs.test.context import (
    single_phase,
    spec_configured_state_test,
    spec_test,
    with_config_overrides,
    with_custom_state,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.state import next_epoch

# 48 seats for the 64 validators of the default test state
# The signer set applies from PQ_FORK_EPOCH, which the state's config must set
SMALL_SIGNER_SET = {"SIGNER_SET_SIZE": 48, "PQ_FORK_EPOCH": 0}


def _reset_roster(spec, state):
    state.signer_roster = spec.SignerRoster()
    spec.initialize_signer_roster(state)


def _signers(spec, state, epoch):
    return {int(index) for index in spec.get_signer_indices(state, spec.Epoch(epoch))}


def _rising_balances(spec):
    # 64 compounding validators with distinct effective balances: index i holds
    # 33 + i ETH, except that the even indices hold 33 + (63 - i) ETH, so neither
    # index order nor its reverse is balance order.
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    balances = []
    for i in range(spec.SLOTS_PER_EPOCH * 8):
        eth = 33 + (i if i % 2 else 63 - i)
        balances.append(spec.Gwei(eth * increment))
    return balances


def _equal_balances(spec):
    return [spec.MAX_EFFECTIVE_BALANCE_ELECTRA] * (spec.SLOTS_PER_EPOCH * 8)


def _threshold(spec):
    return spec.MIN_ACTIVATION_BALANCE


@with_phases([PQ])
@spec_test
@with_config_overrides(SMALL_SIGNER_SET)
@with_custom_state(balances_fn=_rising_balances, threshold_fn=_threshold)
@single_phase
def test_signer_set_is_highest_effective_balances(spec, state):
    _reset_roster(spec, state)
    epoch = spec.get_current_epoch(state)
    n = int(spec.config.SIGNER_SET_SIZE)
    assert n < len(state.validators)

    by_balance = sorted(
        range(len(state.validators)),
        key=lambda i: -int(state.validators[i].effective_balance),
    )
    assert _signers(spec, state, epoch) == set(by_balance[:n])
    # Committees hold exactly the signers
    committee_members = set()
    for slot in range(spec.SLOTS_PER_EPOCH):
        slot = spec.Slot(spec.compute_start_slot_at_epoch(epoch) + slot)
        for index in range(spec.get_committee_count_per_slot(state, epoch)):
            committee_members |= set(spec.get_beacon_committee(state, slot, index))
    assert committee_members == set(by_balance[:n])


@with_phases([PQ])
@spec_test
@with_config_overrides({**SMALL_SIGNER_SET, "SIGNER_TIE_BREAK": 0})
@with_custom_state(balances_fn=_equal_balances, threshold_fn=_threshold)
@single_phase
def test_tie_break_index(spec, state):
    _reset_roster(spec, state)
    n = int(spec.config.SIGNER_SET_SIZE)
    assert _signers(spec, state, spec.get_current_epoch(state)) == set(range(n))


@with_phases([PQ])
@spec_test
@with_config_overrides({**SMALL_SIGNER_SET, "SIGNER_TIE_BREAK": 1})
@with_custom_state(balances_fn=_equal_balances, threshold_fn=_threshold)
@single_phase
def test_tie_break_lottery(spec, state):
    _reset_roster(spec, state)
    epoch = spec.get_current_epoch(state)
    n = int(spec.config.SIGNER_SET_SIZE)
    seed = spec.get_seed(state, epoch, spec.DOMAIN_SIGNER_SELECTION)
    lottery = sorted(
        range(len(state.validators)),
        key=lambda i: int.from_bytes(spec.sha256(seed + i.to_bytes(8, "little"))[:8], "little"),
    )
    signers = _signers(spec, state, epoch)
    assert signers == set(lottery[:n])
    assert signers != set(range(n))


@with_phases([PQ])
@spec_test
@with_config_overrides(
    {**SMALL_SIGNER_SET, "SIGNER_TIE_BREAK": 0, "SIGNER_MAX_PER_WITHDRAWAL_ADDRESS": 4}
)
@with_custom_state(balances_fn=_equal_balances, threshold_fn=_threshold)
@single_phase
def test_withdrawal_address_cap_ranks_capped_validators_last(spec, state):
    # Validators 0-15 share address A, 16-31 share address B, and 32-63 each have
    # their own address
    quarter = len(state.validators) // 4
    for start in (0, quarter):
        shared = state.validators[start].withdrawal_credentials
        for index in range(start, start + quarter):
            state.validators[index].withdrawal_credentials = shared
    _reset_roster(spec, state)
    n = int(spec.config.SIGNER_SET_SIZE)
    cap = int(spec.config.SIGNER_MAX_PER_WITHDRAWAL_ADDRESS)

    # A and B first take `cap` seats each and every other validator one; the
    # remaining seats go to the capped validators in index order, A's first.
    a, b = list(range(quarter)), list(range(quarter, 2 * quarter))
    others = list(range(2 * quarter, len(state.validators)))
    preferred = a[:cap] + b[:cap] + others
    deferred = a[cap:] + b[cap:]
    expected = set(preferred + deferred[: n - len(preferred)])
    signers = _signers(spec, state, spec.get_current_epoch(state))
    assert signers == expected
    assert signers != set(range(n))
    assert len(signers) == n


@with_phases([PQ])
@spec_configured_state_test(SMALL_SIGNER_SET)
def test_exiting_signer_is_replaced_from_its_exit_epoch(spec, state):
    current_epoch = spec.get_current_epoch(state)
    lookahead = current_epoch + spec.MIN_SEED_LOOKAHEAD
    before = _signers(spec, state, lookahead)
    outside = sorted(set(range(len(state.validators))) - before)
    assert len(outside) >= 3

    # The two outsiders with the most stake cannot take the seat: one is slashed
    # and one is exiting. The third-richest outsider must take it.
    slashed, exiting, winner = outside[:3]
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    state.balances[winner] -= increment
    state.validators[winner].effective_balance -= increment
    for index in outside[3:]:
        state.balances[index] -= 2 * increment
        state.validators[index].effective_balance -= 2 * increment
    leaving = min(before)
    spec.initiate_validator_exit(state, leaving)
    state.validators[slashed].slashed = True
    exit_epoch = int(state.validators[leaving].exit_epoch)
    # Still active at the exit epoch, but already exiting
    state.validators[exiting].exit_epoch = exit_epoch + 1
    state.validators[exiting].withdrawable_epoch = (
        exit_epoch + 1 + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )

    # Run epoch processing until the exit epoch's seats are filled
    while spec.get_current_epoch(state) + spec.MIN_SEED_LOOKAHEAD + 1 < exit_epoch:
        next_epoch(spec, state)
    pre_exit = _signers(spec, state, exit_epoch - 1)
    yield from run_epoch_processing_with(spec, state, "process_signer_roster")

    after = _signers(spec, state, exit_epoch)
    assert leaving in pre_exit
    assert leaving not in after
    assert len(after) == spec.config.SIGNER_SET_SIZE
    assert after == (pre_exit - {leaving}) | {winner}
    # Earlier epochs keep the leaving signer
    assert _signers(spec, state, exit_epoch - 1) == pre_exit


@with_phases([PQ])
@spec_configured_state_test(SMALL_SIGNER_SET)
def test_balance_changes_do_not_rotate(spec, state):
    epoch = spec.get_current_epoch(state)
    signers = _signers(spec, state, epoch)
    non_signers = set(range(len(state.validators))) - signers
    # Non-signers rise above every signer, and signers lose balance
    for index in non_signers:
        state.validators[index].effective_balance = spec.MAX_EFFECTIVE_BALANCE_ELECTRA
    for index in signers:
        state.validators[index].effective_balance = spec.MIN_ACTIVATION_BALANCE

    yield from run_epoch_processing_with(spec, state, "process_signer_roster")

    current_epoch = spec.get_current_epoch(state)
    for e in range(current_epoch, current_epoch + spec.MIN_SEED_LOOKAHEAD + 2):
        assert _signers(spec, state, e) == signers


@with_phases([PQ])
@spec_configured_state_test(SMALL_SIGNER_SET)
def test_lookahead_committees_unchanged_by_roster_update(spec, state):
    current_epoch = spec.get_current_epoch(state)
    signer = min(_signers(spec, state, current_epoch))
    # The signer leaves right after the epochs whose committees are already fixed
    spec.initiate_validator_exit(state, signer)
    exit_epoch = state.validators[signer].exit_epoch
    while spec.get_current_epoch(state) + spec.MIN_SEED_LOOKAHEAD + 1 < exit_epoch:
        next_epoch(spec, state)

    fixed_epochs = [
        spec.Epoch(spec.get_current_epoch(state) + offset)
        for offset in range(spec.MIN_SEED_LOOKAHEAD + 1)
    ]

    def committees():
        result = {}
        for epoch in fixed_epochs:
            start_slot = spec.compute_start_slot_at_epoch(epoch)
            for slot in range(start_slot, start_slot + spec.SLOTS_PER_EPOCH):
                for index in range(spec.get_committee_count_per_slot(state, epoch)):
                    result[(slot, index)] = list(
                        spec.get_beacon_committee(state, spec.Slot(slot), index)
                    )
        return result

    before = committees()
    yield from run_epoch_processing_with(spec, state, "process_signer_roster")
    assert committees() == before
    assert signer not in _signers(spec, state, exit_epoch)


@with_phases([PQ])
@spec_configured_state_test(SMALL_SIGNER_SET)
def test_prunes_signers_inactive_from_previous_epoch(spec, state):
    next_epoch(spec, state)
    next_epoch(spec, state)
    current_epoch = spec.get_current_epoch(state)
    signers = sorted(_signers(spec, state, current_epoch))
    gone, leaving_now = signers[0], signers[1]
    # Pretend that one signer exited at the previous epoch and one exits now
    state.validators[gone].exit_epoch = current_epoch - 1
    state.validators[leaving_now].exit_epoch = current_epoch

    yield from run_epoch_processing_with(spec, state, "process_signer_roster")

    rostered = [int(signer.index) for signer in state.signer_roster]
    assert gone not in rostered
    assert leaving_now in rostered
    # Two epochs after it, the fast confirmation rule still reads the committees
    # of the last epoch the signer that leaves now was active in
    assert leaving_now in _signers(spec, state, current_epoch - 1)
