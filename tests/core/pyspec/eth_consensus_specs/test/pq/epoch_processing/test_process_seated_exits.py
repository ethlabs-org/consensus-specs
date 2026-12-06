from eth_consensus_specs.test.context import spec_state_test, with_phases, with_presets
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.seats import get_seats_per_step, make_dynasty_ready
from eth_consensus_specs.test.helpers.state import next_epoch
from eth_consensus_specs.test.helpers.withdrawals import set_eth1_withdrawal_credential_with_balance

SLOW_MAINNET = "seat draws are slow with the mainnet seat count"


def get_newest_seats(spec, state):
    epoch = spec.compute_activation_exit_epoch(spec.get_current_epoch(state)) + 1
    return list(spec.get_seats(state, epoch))


def prepare(spec, state):
    """
    Enter the first dynasty, then move past the shard committee period without
    finality, so that validators may exit and no further dynasty is entered.
    """
    next_epoch(spec, state)
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    next_epoch(spec, state)
    assert not spec.is_dynasty_ready_to_advance(state)


def pick_seated_and_unseated(spec, state):
    seats = get_newest_seats(spec, state)
    seated = seats[0]
    unseated = next(
        index
        for index in spec.get_active_validator_indices(state, spec.get_current_epoch(state))
        if index not in seats
    )
    return seated, unseated


def assert_held(spec, state, index, gap=None):
    """
    The holder is active, its exit lies past the start of any dynasty that could
    be entered next epoch, and its withdrawable epoch keeps the gap ``gap`` set
    at initiation.
    """
    validator = state.validators[index]
    current_epoch = spec.get_current_epoch(state)
    assert spec.is_active_validator(validator, current_epoch)
    assert validator.exit_epoch == spec.compute_activation_exit_epoch(current_epoch)
    if gap is None:
        gap = spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    assert validator.withdrawable_epoch == validator.exit_epoch + gap


def run_and_check_postponed(spec, state, seated, unseated, epochs=12):
    """
    Run ``epochs`` epochs without finality. The seated validator stays active
    with its exit pushed every epoch; the unseated one leaves at the epoch first
    set.
    """
    unseated_exit = state.validators[unseated].exit_epoch
    assert unseated_exit < spec.get_current_epoch(state) + epochs
    for _ in range(epochs):
        next_epoch(spec, state)
        assert_held(spec, state, seated)
    assert state.validators[unseated].exit_epoch == unseated_exit
    assert not spec.is_active_validator(state.validators[unseated], spec.get_current_epoch(state))


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_voluntary_exit_request_postponed_while_seated(spec, state):
    """
    A seat holder's voluntary exit request is accepted and queued as before,
    but the exit is pushed every epoch while the holder is seated. An unseated
    validator's exit is not.
    """
    prepare(spec, state)
    seated, unseated = pick_seated_and_unseated(spec, state)
    for index in (seated, unseated):
        spec.process_voluntary_exit_request(
            state, spec.VoluntaryExitRequest(pubkey=state.validators[index].pubkey)
        )
        assert state.validators[index].exit_epoch < spec.FAR_FUTURE_EPOCH

    yield "pre", state
    run_and_check_postponed(spec, state, seated, unseated)
    yield "post", state


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_full_exit_request_postponed_while_seated(spec, state):
    """
    The same for a full exit requested by the execution layer.
    """
    prepare(spec, state)
    seated, unseated = pick_seated_and_unseated(spec, state)
    address = b"\x22" * 20
    for index in (seated, unseated):
        set_eth1_withdrawal_credential_with_balance(spec, state, index, address=address)
        spec.process_withdrawal_request(
            state,
            spec.WithdrawalRequest(
                source_address=address,
                validator_pubkey=spec.Bytes48(
                    spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey
                ),
                amount=spec.FULL_EXIT_REQUEST_AMOUNT,
            ),
        )
        assert state.validators[index].exit_epoch < spec.FAR_FUTURE_EPOCH

    yield "pre", state
    run_and_check_postponed(spec, state, seated, unseated)
    yield "post", state


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_ejection_postponed_while_seated(spec, state):
    """
    A seat holder whose balance falls to the ejection balance is ejected as
    before, but stays active while seated.
    """
    prepare(spec, state)
    seated, unseated = pick_seated_and_unseated(spec, state)
    for index in (seated, unseated):
        state.balances[index] = spec.config.EJECTION_BALANCE
        state.validators[index].effective_balance = spec.config.EJECTION_BALANCE
    next_epoch(spec, state)
    for index in (seated, unseated):
        assert state.validators[index].exit_epoch < spec.FAR_FUTURE_EPOCH
    assert_held(spec, state, seated)

    yield "pre", state
    run_and_check_postponed(spec, state, seated, unseated)
    yield "post", state


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_queued_exit_kept_and_churn_untouched(spec, state):
    """
    An exit already queued past the next possible dynasty start is left alone,
    and postponing touches neither ``earliest_exit_epoch`` nor
    ``exit_balance_to_consume``.
    """
    prepare(spec, state)
    seats = get_newest_seats(spec, state)
    far, near = seats[0], next(index for index in seats if index != seats[0])
    current_epoch = spec.get_current_epoch(state)
    state.validators[far].exit_epoch = current_epoch + 50
    state.validators[far].withdrawable_epoch = current_epoch + 50 + 256
    spec.initiate_validator_exit(state, near)
    near_exit = state.validators[near].exit_epoch
    earliest_exit_epoch = state.earliest_exit_epoch
    exit_balance_to_consume = state.exit_balance_to_consume

    yield from run_epoch_processing_with(spec, state, "process_seated_exits")

    assert state.validators[far].exit_epoch == current_epoch + 50
    assert state.validators[near].exit_epoch == near_exit + 1
    assert state.earliest_exit_epoch == earliest_exit_epoch
    assert state.exit_balance_to_consume == exit_balance_to_consume


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_postponed_exit_keeps_withdrawability_gap(spec, state):
    """
    Postponing moves the withdrawable epoch by as much as the exit epoch, so
    whatever delay was set at initiation is kept, here one longer than
    ``MIN_VALIDATOR_WITHDRAWABILITY_DELAY``.
    """
    prepare(spec, state)
    seated, _ = pick_seated_and_unseated(spec, state)
    spec.initiate_validator_exit(state, seated)
    gap = 2048
    validator = state.validators[seated]
    validator.withdrawable_epoch = validator.exit_epoch + gap
    assert gap != spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY

    yield "pre", state
    for _ in range(5):
        next_epoch(spec, state)
        assert_held(spec, state, seated, gap)
    yield "post", state


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_exiting_validators_not_drawn(spec, state):
    """
    A validator with an exit queued, here as far as the next turnover, is not
    drawn into a new seat, so a postponed exit is never held again.
    """
    current_epoch = spec.get_current_epoch(state)
    keep = set(range(4))
    for index in range(len(state.validators)):
        if index not in keep:
            state.validators[index].exit_epoch = current_epoch + 1000
            state.validators[index].withdrawable_epoch = current_epoch + 1256
    old_seats = list(state.dynasty_seats[state.dynasty % spec.DYNASTY_SEATS_LENGTH])
    step = get_seats_per_step(spec, state)
    first = state.dynasty * step % len(old_seats)

    yield from run_epoch_processing_with(spec, state, "process_dynasty_rotation")

    new_seats = list(state.dynasty_seats[state.dynasty % spec.DYNASTY_SEATS_LENGTH])
    entrants = [new_seats[(first + offset) % len(new_seats)] for offset in range(step)]
    assert set(entrants) <= keep


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_release_after_rotation(spec, state):
    """
    A holder whose only seat is replaced by the next dynasty is released then:
    it leaves exactly when that dynasty starts, so it is active at every epoch
    that its old seat list judges.
    """
    prepare(spec, state)
    index = state.dynasty % spec.DYNASTY_SEATS_LENGTH
    seats = list(state.dynasty_seats[index])
    step = get_seats_per_step(spec, state)
    first = state.dynasty * step % len(seats)
    holder = next(
        validator_index
        for validator_index in spec.get_active_validator_indices(
            state, spec.get_current_epoch(state)
        )
        if validator_index not in seats
    )
    seats[first] = holder
    state.dynasty_seats[index] = spec.Seats(data=seats)
    spec.process_voluntary_exit_request(
        state, spec.VoluntaryExitRequest(pubkey=state.validators[holder].pubkey)
    )
    for _ in range(3):
        next_epoch(spec, state)
        assert_held(spec, state, holder)

    make_dynasty_ready(spec, state)
    yield "pre", state
    next_epoch(spec, state)
    yield "post", state

    validator = state.validators[holder]
    start_epoch = state.dynasty_start_epoch
    assert holder not in get_newest_seats(spec, state)
    assert holder in spec.get_seats(state, start_epoch - 1)
    assert validator.exit_epoch == start_epoch
    assert spec.is_active_validator(validator, start_epoch - 1)
    assert not spec.is_active_validator(validator, start_epoch)
    for _ in range(int(start_epoch - spec.get_current_epoch(state)) + 1):
        next_epoch(spec, state)
    assert state.validators[holder].exit_epoch == start_epoch


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_holder_keeping_a_seat_stays_postponed(spec, state):
    """
    A holder of two seats, only one of which the next dynasty replaces, still
    holds a seat of the newest dynasty, so its exit stays postponed.
    """
    prepare(spec, state)
    index = state.dynasty % spec.DYNASTY_SEATS_LENGTH
    seats = list(state.dynasty_seats[index])
    step = get_seats_per_step(spec, state)
    first = state.dynasty * step % len(seats)
    holder = next(
        validator_index
        for validator_index in spec.get_active_validator_indices(
            state, spec.get_current_epoch(state)
        )
        if validator_index not in seats
    )
    replaced = {(first + offset) % len(seats) for offset in range(step)}
    kept = next(position for position in range(len(seats)) if position not in replaced)
    seats[first] = holder
    seats[kept] = holder
    state.dynasty_seats[index] = spec.Seats(data=seats)
    spec.initiate_validator_exit(state, holder)
    next_epoch(spec, state)
    make_dynasty_ready(spec, state)

    yield "pre", state
    next_epoch(spec, state)
    yield "post", state

    assert holder in get_newest_seats(spec, state)
    assert_held(spec, state, holder)
    for _ in range(3):
        next_epoch(spec, state)
        assert_held(spec, state, holder)


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_exited_holder_not_revived(spec, state):
    """
    A seat holder whose exit epoch has already passed, which happens only when
    the state is set up so, stays exited.
    """
    prepare(spec, state)
    seated, _ = pick_seated_and_unseated(spec, state)
    current_epoch = spec.get_current_epoch(state)
    state.validators[seated].exit_epoch = current_epoch
    state.validators[seated].withdrawable_epoch = spec.FAR_FUTURE_EPOCH

    yield from run_epoch_processing_with(spec, state, "process_seated_exits")

    assert state.validators[seated].exit_epoch == current_epoch
    assert state.validators[seated].withdrawable_epoch == spec.FAR_FUTURE_EPOCH


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_slashed_holder_not_postponed(spec, state):
    """
    A slashed holder exits at the epoch its slashing set.
    """
    prepare(spec, state)
    seated, _ = pick_seated_and_unseated(spec, state)
    spec.slash_validator(state, seated)
    exit_epoch = state.validators[seated].exit_epoch
    withdrawable_epoch = state.validators[seated].withdrawable_epoch

    yield from run_epoch_processing_with(spec, state, "process_seated_exits")

    assert state.validators[seated].exit_epoch == exit_epoch
    assert state.validators[seated].withdrawable_epoch == withdrawable_epoch


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_stall_holds_exits(spec, state):
    """
    Without finality no dynasty is entered, so a seated validator's exit is
    pushed every epoch for the whole stall, while unseated validators keep
    exiting.
    """
    prepare(spec, state)
    seated, unseated = pick_seated_and_unseated(spec, state)
    dynasty = state.dynasty
    for index in (seated, unseated):
        spec.initiate_validator_exit(state, index)

    yield "pre", state
    run_and_check_postponed(spec, state, seated, unseated, epochs=40)
    yield "post", state

    assert spec.is_in_inactivity_leak(state)
    assert state.dynasty == dynasty


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
def test_exits_on_one_branch_keep_seat_total(spec, state):
    """
    An attack branch includes exit requests for the holders of more than a
    third of the seats, which the other branch never sees. On both branches the
    seats count the same holders and the same total, epochs after the exits
    were due, so the attack branch cannot shrink its quorum this way.
    """
    prepare(spec, state)
    seats = get_newest_seats(spec, state)
    holders = []
    for index in sorted(set(seats)):
        if 3 * sum(1 for holder in seats if holder in holders) > len(seats):
            break
        holders.append(index)
    branch_a = state.copy()
    branch_b = state
    for index in holders:
        spec.process_voluntary_exit_request(
            branch_b, spec.VoluntaryExitRequest(pubkey=branch_b.validators[index].pubkey)
        )
    due_epoch = max(branch_b.validators[index].exit_epoch for index in holders)

    yield "pre", branch_b
    while spec.get_current_epoch(branch_b) <= due_epoch + 4:
        next_epoch(spec, branch_a)
        next_epoch(spec, branch_b)
    yield "post", branch_b

    epoch = spec.get_current_epoch(branch_b)
    for branch in (branch_a, branch_b):
        assert list(spec.get_seats(branch, epoch)) == seats
    counts_a = spec.get_seat_counts(branch_a, spec.get_seats(branch_a, epoch), epoch)
    counts_b = spec.get_seat_counts(branch_b, spec.get_seats(branch_b, epoch), epoch)
    assert list(counts_a) == list(counts_b)
    assert sum(counts_b) == len(seats)
    assert spec.get_signer_indices(branch_a, epoch) == spec.get_signer_indices(branch_b, epoch)
    for index in holders:
        assert spec.is_active_validator(branch_b.validators[index], epoch)
