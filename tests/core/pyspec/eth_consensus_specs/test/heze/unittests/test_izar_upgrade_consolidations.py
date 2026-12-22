"""
The consolidation drain and legacy exits of the Izar upgrade.

Each test builds a Heze state, upgrades it with the Izar spec's
``upgrade_to_izar``, and checks the result against ``specs/izar/fork.md``. The
expected values are worked out by hand from the spec text, not read from spec
helpers.

Every prestate is constructed: it is written directly into a state at the
upgrade epoch F = 2. No source there has served the SHARD_COMMITTEE_PERIOD, 64
epochs on minimal, that a consolidation or exit request needs. Each docstring
says whether a later run can reach the same pattern.
"""

from eth_consensus_specs.izar import minimal as izar
from eth_consensus_specs.test.context import (
    spec_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import HEZE, MINIMAL
from eth_consensus_specs.test.helpers.state import next_epoch

# The upgrade epoch of every test, after two epochs from genesis
F = 2
DELAY = 16384


def address(index):
    return (index + 1).to_bytes(20, "big")


def set_credentials(spec, state, index, prefix):
    if prefix == spec.BLS_WITHDRAWAL_PREFIX:
        state.validators[index].withdrawal_credentials = prefix + b"\x22" * 31
    else:
        state.validators[index].withdrawal_credentials = prefix + b"\x00" * 11 + address(index)


def set_balance(spec, state, index, eth, effective_eth=None):
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    state.balances[index] = eth * increment
    effective_eth = eth if effective_eth is None else effective_eth
    state.validators[index].effective_balance = effective_eth * increment


def register(spec, state, index, sweep_threshold=0, slot=0, target=None):
    target = index if target is None else target
    pq_data = b"\x00" * 80 if target != index else b"\x01" + index.to_bytes(79, "little")
    state.validator_pq_registrations.append(
        spec.ValidatorPQRegistration(
            validator_index=index,
            pq_data=pq_data,
            target_index=target,
            sweep_threshold=sweep_threshold,
            slot=slot,
        )
    )


def queue_exit(spec, state, index, exit_epoch, withdrawable_epoch=None):
    validator = state.validators[index]
    validator.exit_epoch = exit_epoch
    if withdrawable_epoch is None:
        withdrawable_epoch = exit_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    validator.withdrawable_epoch = withdrawable_epoch


def queue_consolidation(spec, state, source, target):
    state.pending_consolidations.append(
        spec.PendingConsolidation(source_index=source, target_index=target)
    )


def prepare(spec, state, legacy):
    """
    Move to epoch ``F``, give every validator 0x01 credentials with its own
    address, and register every validator not in ``legacy`` for itself, at a
    finalized slot. The consolidation churn counters get values that a reset
    would change.
    """
    for _ in range(F):
        next_epoch(spec, state)
    assert spec.get_current_epoch(state) == F
    assert state.finalized_checkpoint.epoch == 0
    for index in range(len(state.validators)):
        set_credentials(spec, state, index, spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX)
        set_balance(spec, state, index, 32)
        if index not in legacy:
            register(spec, state, index)
    state.consolidation_balance_to_consume = 7 * spec.EFFECTIVE_BALANCE_INCREMENT
    state.earliest_consolidation_epoch = F + 3


def set_sweep_threshold(state, index, sweep_threshold):
    for position, registration in enumerate(state.validator_pq_registrations):
        if registration.validator_index == index:
            state.validator_pq_registrations[position].sweep_threshold = sweep_threshold


def upgrade(state):
    pre = state.copy()
    post = izar.upgrade_to_izar(state.copy())
    assert post.fork.epoch == F
    return pre, post


def assert_queue_drained(pre, post):
    """The queue is empty, the churn counters carry over, and no balance is created."""
    assert len(post.pending_consolidations) == 0
    assert post.consolidation_balance_to_consume == pre.consolidation_balance_to_consume
    assert post.earliest_consolidation_epoch == pre.earliest_consolidation_epoch
    assert sum(post.balances) == sum(pre.balances)


def assert_legacy_exit(post, index, exit_epoch, withdrawable_epoch):
    validator = post.validators[index]
    assert validator.exit_epoch == exit_epoch
    assert validator.withdrawable_epoch == withdrawable_epoch


# Case 1: the target has limited headroom


@with_phases([HEZE])
@with_presets([MINIMAL], reason="the cases are sized to the minimal test state")
@spec_state_test
def test_pending_consolidation_zero_threshold_falls_back_to_compounding_cap(spec, state):
    """
    A→B with B compounding at a balance of 2,047 ETH, an effective balance of
    2,046 ETH and a registered threshold of 0. The threshold is out of range,
    so it falls back to B's Heze cap, 2,048 ETH, which leaves 1 ETH of room
    between B's balance and its cap: A moves 1 ETH and keeps 31 ETH.

    Constructed prestate. A later run can reach the pattern: B registers with
    threshold 0, then A's consolidation request sets A's exit.
    """
    eth = spec.EFFECTIVE_BALANCE_INCREMENT
    a, b = 0, 1
    prepare(spec, state, legacy={a})
    set_credentials(spec, state, b, spec.COMPOUNDING_WITHDRAWAL_PREFIX)
    set_balance(spec, state, b, 2047, effective_eth=2046)
    queue_exit(spec, state, a, F + 5)
    queue_consolidation(spec, state, a, b)

    pre, post = upgrade(state)

    assert post.validators[b].max_effective_balance == 2048 * eth
    assert post.balances[b] == 2048 * eth
    assert post.balances[a] == 31 * eth
    assert post.validators[a].execution_address == address(a)
    # A is unregistered: its queued exit is brought forward to F, and its
    # withdrawable epoch is the later of its own and F + DELAY
    assert_legacy_exit(post, a, F, F + DELAY)
    assert_queue_drained(pre, post)


@with_phases([HEZE])
@with_presets([MINIMAL], reason="the cases are sized to the minimal test state")
@spec_state_test
def test_pending_consolidation_zero_threshold_falls_back_to_activation_cap(spec, state):
    """
    A→B with B on 0x01 credentials at 30 ETH and a registered threshold of 0.
    The threshold falls back to B's Heze cap, 32 ETH: A moves 2 ETH and keeps
    30 ETH.

    Constructed prestate. No run reaches the pattern: a consolidation request
    needs a compounding target, so B is never a pending target on 0x01
    credentials.
    """
    eth = spec.EFFECTIVE_BALANCE_INCREMENT
    a, b = 0, 1
    prepare(spec, state, legacy={a})
    set_balance(spec, state, b, 30)
    queue_exit(spec, state, a, F + 5)
    queue_consolidation(spec, state, a, b)

    pre, post = upgrade(state)

    assert post.validators[b].max_effective_balance == 32 * eth
    assert post.balances[b] == 32 * eth
    assert post.balances[a] == 30 * eth
    assert_legacy_exit(post, a, F, F + DELAY)
    assert_queue_drained(pre, post)


@with_phases([HEZE])
@with_presets([MINIMAL], reason="the cases are sized to the minimal test state")
@spec_state_test
def test_pending_consolidation_registered_threshold_takes_whole_source(spec, state):
    """
    The control for the fallback: the same A→B, but B registered a threshold
    of 4,096 ETH, which is in range. B has room for all of A's 32 ETH, so A
    is left with nothing.

    Constructed prestate. A later run can reach the pattern.
    """
    eth = spec.EFFECTIVE_BALANCE_INCREMENT
    a, b = 0, 1
    prepare(spec, state, legacy={a})
    set_credentials(spec, state, b, spec.COMPOUNDING_WITHDRAWAL_PREFIX)
    set_balance(spec, state, b, 2047)
    set_sweep_threshold(state, b, 4096)
    queue_exit(spec, state, a, F + 5)
    queue_consolidation(spec, state, a, b)

    pre, post = upgrade(state)

    assert post.validators[b].max_effective_balance == 4096 * eth
    assert post.balances[b] == 2079 * eth
    assert post.balances[a] == 0
    assert_legacy_exit(post, a, F, F + DELAY)
    assert_queue_drained(pre, post)


@with_phases([HEZE])
@with_presets([MINIMAL], reason="the cases are sized to the minimal test state")
@spec_state_test
def test_pending_consolidation_zero_address_source_remnant_is_locked(spec, state):
    """
    A→B with A on BLS credentials, so A has the zero address after the
    upgrade. B has 1 ETH of room, so A keeps 31 ETH, which no sweep can pay
    out: A is never fully or partially withdrawable, even at its withdrawable
    epoch. The partial sweep's address check is also tested on its own, with a
    balance one increment above A's cap.

    Constructed prestate. No run reaches this fixture: a consolidation request
    needs execution credentials on its source, and A has BLS credentials.
    Heze checks the prefix and the matching address, not a nonzero address,
    so a source on 0x01 credentials with the zero address passes the request
    handler.
    """
    eth = spec.EFFECTIVE_BALANCE_INCREMENT
    a, b = 0, 1
    prepare(spec, state, legacy={a})
    set_credentials(spec, state, a, spec.BLS_WITHDRAWAL_PREFIX)
    set_credentials(spec, state, b, spec.COMPOUNDING_WITHDRAWAL_PREFIX)
    set_balance(spec, state, b, 2047)
    queue_exit(spec, state, a, F + 5)
    queue_consolidation(spec, state, a, b)

    pre, post = upgrade(state)

    source = post.validators[a]
    assert post.balances[b] == 2048 * eth
    assert post.balances[a] == 31 * eth
    assert source.execution_address == izar.ExecutionAddress()
    assert_legacy_exit(post, a, F, F + DELAY)
    assert not izar.is_fully_withdrawable_validator(source, post.balances[a], F + DELAY)
    assert not izar.is_partially_withdrawable_validator(source, post.balances[a])
    # The same validator with an address would be swept at that epoch
    paid = source.copy()
    paid.execution_address = address(a)
    assert izar.is_fully_withdrawable_validator(paid, post.balances[a], F + DELAY)
    # At its cap with one increment of excess, only the address decides
    assert source.max_effective_balance == 32 * eth
    capped = source.copy()
    capped.effective_balance = capped.max_effective_balance
    excess = capped.max_effective_balance + eth
    assert not izar.is_partially_withdrawable_validator(capped, excess)
    capped.execution_address = address(a)
    assert izar.is_partially_withdrawable_validator(capped, excess)
    assert_queue_drained(pre, post)


# Case 2: the target has no valid self-registration


@with_phases([HEZE])
@with_presets([MINIMAL], reason="the cases are sized to the minimal test state")
@spec_state_test
def test_pending_consolidation_into_legacy_target_is_skipped(spec, state):
    """
    A→B where B never registered. B is a legacy validator, so nothing moves:
    A and B keep their balances and both exit at F.

    Constructed prestate. A later run can reach the pattern: a consolidation
    request does not check registrations.
    """
    eth = spec.EFFECTIVE_BALANCE_INCREMENT
    a, b = 0, 1
    prepare(spec, state, legacy={a, b})
    set_credentials(spec, state, b, spec.COMPOUNDING_WITHDRAWAL_PREFIX)
    queue_exit(spec, state, a, F + 5)
    queue_consolidation(spec, state, a, b)

    pre, post = upgrade(state)

    assert post.balances[a] == 32 * eth
    assert post.balances[b] == 32 * eth
    assert post.validators[a].execution_address == address(a)
    assert post.validators[b].execution_address == address(b)
    assert_legacy_exit(post, a, F, F + DELAY)
    assert_legacy_exit(post, b, F, F + DELAY)
    assert_queue_drained(pre, post)


@with_phases([HEZE])
@with_presets([MINIMAL], reason="the cases are sized to the minimal test state")
@spec_state_test
def test_pending_consolidation_into_target_without_valid_self_registration(spec, state):
    """
    A→B and A→D, where B's self-registration was written after the finalized
    slot and D's registration is a consolidation into C. Both targets are
    legacy validators, so nothing moves into them. D's registration also makes
    the upgrade try D→C, which moves nothing because C is at its 32 ETH cap.

    Constructed prestate. No run reaches it as written: A is the source of two
    pending consolidations, and once A's first request sets its exit, the
    second is refused. Each target alone is a pattern a later run can reach.
    """
    eth = spec.EFFECTIVE_BALANCE_INCREMENT
    a, b, c, d = 0, 1, 2, 3
    prepare(spec, state, legacy={a, b, d})
    register(spec, state, b, slot=1)
    register(spec, state, d, target=c)
    for target in (b, d):
        set_credentials(spec, state, target, spec.COMPOUNDING_WITHDRAWAL_PREFIX)
    queue_exit(spec, state, a, F + 5)
    queue_consolidation(spec, state, a, b)
    queue_consolidation(spec, state, a, d)

    pre, post = upgrade(state)

    assert izar.is_legacy_validator(pre, post, b)
    assert izar.is_legacy_validator(pre, post, d)
    assert post.balances[a] == 32 * eth
    assert post.balances[b] == 32 * eth
    # D→C is tried and moves nothing, since C is at its cap
    assert post.balances[c] == 32 * eth
    assert post.balances[d] == 32 * eth
    assert_legacy_exit(post, a, F, F + DELAY)
    assert_legacy_exit(post, b, F, F + DELAY)
    assert_queue_drained(pre, post)


# Case 3: the target is itself exiting, with B→C pending


@with_phases([HEZE])
@with_presets([MINIMAL], reason="the cases are sized to the minimal test state")
@spec_state_test
def test_target_exit_check_alone(spec, state):
    """
    A→B where B differs only in whether it has initiated an exit. Without an
    exit A moves all 32 ETH into B; with one nothing moves.

    Constructed prestates. A later run can reach both patterns.
    """
    eth = spec.EFFECTIVE_BALANCE_INCREMENT
    a, b = 0, 1
    prepare(spec, state, legacy={a})
    set_credentials(spec, state, b, spec.COMPOUNDING_WITHDRAWAL_PREFIX)
    set_sweep_threshold(state, b, 2048)
    queue_exit(spec, state, a, F + 5)
    queue_consolidation(spec, state, a, b)

    staying = state.copy()
    exiting = state.copy()
    queue_exit(spec, exiting, b, F + 5)

    pre, post = upgrade(staying)
    assert post.balances[a] == 0
    assert post.balances[b] == 64 * eth
    assert_queue_drained(pre, post)

    pre, post = upgrade(exiting)
    assert post.balances[a] == 32 * eth
    assert post.balances[b] == 32 * eth
    # B is registered, so the upgrade keeps its own exit
    assert_legacy_exit(post, b, F + 5, F + 5 + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY)
    assert_queue_drained(pre, post)


@with_phases([HEZE])
@with_presets([MINIMAL], reason="the cases are sized to the minimal test state")
@spec_state_test
def test_chain_moves_one_hop(spec, state):
    """
    A→B then B→C, with B registered and exiting as the source of B→C. A→B is
    skipped because B is exiting, and B→C moves only B's own 32 ETH into C, not
    A's. The drain is one hop.

    Constructed prestate. A later run can reach the pattern: in Heze an exit
    keeps the registration, so B can register, then request B→C.
    """
    eth = spec.EFFECTIVE_BALANCE_INCREMENT
    a, b, c = 0, 1, 2
    prepare(spec, state, legacy={a})
    for index in (b, c):
        set_credentials(spec, state, index, spec.COMPOUNDING_WITHDRAWAL_PREFIX)
    set_sweep_threshold(state, b, 2048)
    set_sweep_threshold(state, c, 2048)
    queue_exit(spec, state, a, F + 5)
    queue_exit(spec, state, b, F + 6)
    queue_consolidation(spec, state, a, b)
    queue_consolidation(spec, state, b, c)

    pre, post = upgrade(state)

    assert post.balances[a] == 32 * eth
    assert post.balances[b] == 0
    assert post.balances[c] == 64 * eth
    assert_legacy_exit(post, a, F, F + DELAY)
    assert_legacy_exit(post, b, F + 6, F + 6 + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY)
    assert_queue_drained(pre, post)


@with_phases([HEZE])
@with_presets([MINIMAL], reason="the cases are sized to the minimal test state")
@spec_state_test
def test_chain_moves_only_eligible_balance(spec, state):
    """
    A→B then B→C, with 5 ETH of B's balance committed to a pending partial
    withdrawal. C has room for 2,016 ETH, but receives only B's eligible 27
    ETH; B keeps the 5 ETH and its partial withdrawal, since it is
    registered. A keeps its 32 ETH.

    Constructed prestate. No run reaches the pattern: a consolidation request is
    refused while its source has a pending partial withdrawal, and a partial
    withdrawal request is refused once the source is exiting.
    """
    eth = spec.EFFECTIVE_BALANCE_INCREMENT
    a, b, c = 0, 1, 2
    prepare(spec, state, legacy={a})
    for index in (b, c):
        set_credentials(spec, state, index, spec.COMPOUNDING_WITHDRAWAL_PREFIX)
    set_sweep_threshold(state, b, 2048)
    set_sweep_threshold(state, c, 2048)
    queue_exit(spec, state, a, F + 5)
    queue_exit(spec, state, b, F + 6)
    queue_consolidation(spec, state, a, b)
    queue_consolidation(spec, state, b, c)
    withdrawal = spec.PendingPartialWithdrawal(
        validator_index=b, amount=5 * eth, withdrawable_epoch=F + 1
    )
    state.pending_partial_withdrawals.append(withdrawal)

    pre, post = upgrade(state)

    assert post.balances[a] == 32 * eth
    assert post.balances[b] == 5 * eth
    assert post.balances[c] == 59 * eth
    assert list(post.pending_partial_withdrawals) == [withdrawal]
    # Each source keeps its own address, which the sweep pays its remnant to
    assert post.validators[a].execution_address == address(a)
    assert post.validators[b].execution_address == address(b)
    assert post.validators[c].execution_address == address(c)
    assert_legacy_exit(post, a, F, F + DELAY)
    assert_queue_drained(pre, post)


# The exit rule for legacy validators


@with_phases([HEZE])
@with_presets([MINIMAL], reason="the cases are sized to the minimal test state")
@spec_state_test
def test_legacy_exit_and_withdrawable_epochs(spec, state):
    """
    Unregistered validators at the upgrade epoch F, one per branch of
    ``initiate_legacy_validator_exits``:
    - no exit yet: exit F, withdrawable F + DELAY;
    - a queued exit withdrawable before F + DELAY: exit F, withdrawable F + DELAY;
    - a queued exit withdrawable after F + DELAY: exit F, its own withdrawable epoch;
    - withdrawable exactly at F: not skipped, so withdrawable F + DELAY;
    - withdrawable at F - 1: skipped, both epochs kept;
    - slashed: both epochs kept;
    - BLS credentials: exit F, withdrawable F + DELAY, and the zero address.

    Constructed prestates. A later run can reach the patterns of the
    unexited, queued, deeply queued and BLS validators. The two withdrawable
    at F and at F - 1 have exit 0, closer than MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    to their withdrawable epochs, so no run reaches those pairs; a run with F
    of at least that delay reaches the same boundary. No run reaches the
    slashed pair: slashing at epoch e gives a withdrawable epoch of
    max(exit + MIN_VALIDATOR_WITHDRAWABILITY_DELAY, e + EPOCHS_PER_SLASHINGS_VECTOR),
    not F + 30,000 with exit F + 3. The test needs only that a slashed
    validator keeps both epochs.
    """
    unexited, queued, deep, at_f, before_f, slashed, bls = range(7)
    prepare(spec, state, legacy=set(range(7)))
    queue_exit(spec, state, queued, F + 3)
    queue_exit(spec, state, deep, F + 20000)
    queue_exit(spec, state, at_f, 0, F)
    queue_exit(spec, state, before_f, 0, F - 1)
    queue_exit(spec, state, slashed, F + 3, F + 30000)
    state.validators[slashed].slashed = True
    set_credentials(spec, state, bls, spec.BLS_WITHDRAWAL_PREFIX)

    _, post = upgrade(state)

    assert_legacy_exit(post, unexited, F, F + DELAY)
    assert_legacy_exit(post, queued, F, F + DELAY)
    assert_legacy_exit(post, deep, F, F + 20000 + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY)
    assert_legacy_exit(post, at_f, 0, F + DELAY)
    assert_legacy_exit(post, before_f, 0, F - 1)
    assert_legacy_exit(post, slashed, F + 3, F + 30000)
    assert_legacy_exit(post, bls, F, F + DELAY)
    assert post.validators[bls].execution_address == izar.ExecutionAddress()
    assert post.validators[unexited].execution_address == address(unexited)
