from eth_consensus_specs.test.context import (
    spec_test,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.fork import PQ_FORK_TEST_META_TAGS
from eth_consensus_specs.test.helpers.pq.registrations import get_registration_pq_data
from eth_consensus_specs.test.helpers.state import next_epoch
from eth_consensus_specs.test.heze.block_processing.test_process_validator_pq_registration_request import (
    prepare_validator_pq_registration_request,
)
from eth_consensus_specs.test.utils import with_meta_tags

ADDRESS = b"\x22" * 20
ETH = 10**9


def pq_data_of(index):
    return get_registration_pq_data(xmss_pubkeys[index], get_vrf_root(index))


def set_compounding(spec, state, index):
    state.validators[index].withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )


def set_eth1(spec, state, index):
    state.validators[index].withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )


def set_balance(state, index, gwei, effective_gwei=None):
    state.balances[index] = gwei
    state.validators[index].effective_balance = gwei if effective_gwei is None else effective_gwei


def register(spec, state, index, target=None, sweep_threshold=0, pq_data=None, slot=0):
    """
    Register ``index`` for itself or consolidate it into ``target`` with zero PQ data.
    """
    if target is None:
        target = index
    if pq_data is None:
        pq_data = pq_data_of(index) if target == index else spec.Bytes80()
    state.validator_pq_registrations.append(
        spec.ValidatorPQRegistration(
            validator_index=index,
            target_index=target,
            pq_data=pq_data,
            sweep_threshold=sweep_threshold,
            slot=slot,
        )
    )


def prepare(spec, state, skip=()):
    """
    Give every validator compounding credentials and register every validator
    not in ``skip`` for itself.
    """
    for index in range(len(state.validators)):
        set_compounding(spec, state, index)
    for index in range(len(state.validators)):
        if index not in skip:
            register(spec, state, index)


def stored_cap(validator):
    return validator.sweep_threshold // ETH


def switched(spec, credentials):
    """
    Return ``credentials`` with only the prefix changed to compounding.
    """
    return spec.COMPOUNDING_WITHDRAWAL_PREFIX + bytes(credentials[1:])


def run_upgrade(post_spec, state):
    yield "pre", state
    post_state = post_spec.upgrade_to_pq(state.copy())
    yield "post", post_state
    return post_state


def assert_merged(post_spec, pre_state, post_state, source):
    epoch = post_state.fork.epoch
    validator = post_state.validators[source]
    assert post_state.balances[source] == 0
    assert validator.effective_balance == 0
    assert validator.exit_epoch == validator.withdrawable_epoch == epoch
    assert validator.pubkey == post_spec.compute_legacy_xmss_pubkey(
        pre_state.validators[source].pubkey
    )


def assert_partially_merged(post_spec, pre_state, post_state, source, remainder):
    """
    ``source`` moved all but ``remainder`` to its target and keeps the
    remainder as an unregistered validator: it exits at the upgrade and
    becomes withdrawable after the unregistered delay.
    """
    epoch = post_state.fork.epoch
    validator = post_state.validators[source]
    assert 0 < remainder < pre_state.balances[source]
    assert post_state.balances[source] == remainder
    assert validator.effective_balance == min(
        pre_state.validators[source].effective_balance, remainder - remainder % ETH
    )
    assert validator.exit_epoch == epoch
    assert validator.withdrawable_epoch == epoch + (
        post_spec.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    assert validator.pubkey == post_spec.compute_legacy_xmss_pubkey(
        pre_state.validators[source].pubkey
    )


def assert_not_merged(post_spec, pre_state, post_state, source):
    """``source`` keeps its balance and is exited as unregistered."""
    epoch = post_state.fork.epoch
    validator = post_state.validators[source]
    assert post_state.balances[source] == pre_state.balances[source]
    assert validator.exit_epoch == epoch
    assert validator.pubkey == post_spec.compute_legacy_xmss_pubkey(
        pre_state.validators[source].pubkey
    )


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_consolidation_uses_only_target_threshold(spec, phases, state):
    # The source's stored threshold does not override the target's 128 ETH.
    prepare(spec, state, skip=(0, 1))
    register(spec, state, 0, sweep_threshold=128)
    register(spec, state, 1, target=0, sweep_threshold=4096)
    set_balance(state, 0, 32 * ETH)
    set_balance(state, 1, 32 * ETH + ETH // 2)
    total = sum(state.balances)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    assert sum(post_state.balances) == total
    assert post_state.balances[0] == 64 * ETH + ETH // 2
    # The target counts its merged balance at once, rounded down to an increment
    assert post_state.validators[0].effective_balance == 64 * ETH
    assert stored_cap(post_state.validators[0]) == 128
    assert post_spec.get_max_effective_balance(post_state.validators[0]) == 128 * ETH
    assert post_state.validators[0].exit_epoch == post_spec.FAR_FUTURE_EPOCH
    assert post_state.validators[0].pubkey == xmss_pubkeys[0]
    assert_merged(post_spec, state, post_state, 1)
    # The source does not sign with its target's key
    pubkeys = [validator.pubkey for validator in post_state.validators]
    assert pubkeys.count(xmss_pubkeys[0]) == 1
    # Validators registered for themselves are untouched
    assert post_state.balances[2] == state.balances[2]
    assert post_state.validators[2].exit_epoch == post_spec.FAR_FUTURE_EPOCH


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_consolidation_raises_target_threshold_to_merged_balance(spec, phases, state):
    # Both at the 32 ETH threshold; the merged 72 ETH raise it
    prepare(spec, state, skip=(0, 1))
    register(spec, state, 0, sweep_threshold=32)
    register(spec, state, 1, target=0, sweep_threshold=32)
    set_balance(state, 0, 32 * ETH)
    set_balance(state, 1, 40 * ETH)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    assert post_state.balances[0] == 72 * ETH
    assert stored_cap(post_state.validators[0]) == 72
    assert post_state.validators[0].effective_balance == 72 * ETH
    assert_merged(post_spec, state, post_state, 1)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_consolidation_ignores_target_with_legacy_key(spec, phases, state):
    post_spec = phases[PQ]
    prepare(spec, state, skip=(0, 1))
    legacy_key = post_spec.compute_legacy_xmss_pubkey(state.validators[1].pubkey)
    register(spec, state, 0, pq_data=legacy_key + b"\x99" * 40)
    register(spec, state, 1, target=0)

    post_state = yield from run_upgrade(post_spec, state)

    assert_not_merged(post_spec, state, post_state, 0)
    assert_not_merged(post_spec, state, post_state, 1)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_consolidation_into_consolidating_validator_not_applied(spec, phases, state):
    # 1 consolidates into 0, and 2 names 1: only one hop
    prepare(spec, state, skip=(0, 1, 2))
    register(spec, state, 0)
    register(spec, state, 1, target=0)
    register(spec, state, 2, target=1)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    assert post_state.balances[0] == state.balances[0] + state.balances[1]
    assert_merged(post_spec, state, post_state, 1)
    assert_not_merged(post_spec, state, post_state, 2)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_consolidation_above_max_effective_balance_pq(spec, phases, state):
    prepare(spec, state, skip=(0, 1))
    register(spec, state, 0)
    register(spec, state, 1, target=0)
    set_balance(state, 0, 8161 * ETH, 2048 * ETH)
    set_balance(state, 1, 32 * ETH + 1, 32 * ETH)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    # The target fills exactly to MAX_EFFECTIVE_BALANCE_PQ, and the source
    # keeps the one ETH and one Gwei that do not fit
    assert sum(post_state.balances) == sum(state.balances)
    assert post_state.balances[0] == 8192 * ETH
    assert post_state.validators[0].effective_balance == 8192 * ETH
    assert stored_cap(post_state.validators[0]) == 8192
    assert not post_spec.is_partially_withdrawable_validator(
        post_state.validators[0], post_state.balances[0]
    )
    assert_partially_merged(post_spec, state, post_state, 1, ETH + 1)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_consolidation_registration_order(spec, phases, state):
    # Mirror the same balances with opposite registration orders. Both sources
    # fit alone, but the first fills the target, so the second moves nothing.
    prepare(spec, state, skip=range(6))
    for target, sources in ((0, (1, 2)), (3, (5, 4))):
        register(spec, state, target)
        set_balance(state, target, 8160 * ETH, 2048 * ETH)
        set_balance(state, target + 1, 32 * ETH)
        set_balance(state, target + 2, 33 * ETH)
        for source in sources:
            register(spec, state, source, target=target)
    for index in range(6):
        state.pending_deposits.append(
            spec.PendingDeposit(
                pubkey=state.validators[index].pubkey,
                withdrawal_credentials=state.validators[index].withdrawal_credentials,
                amount=ETH,
                slot=spec.GENESIS_SLOT,
            )
        )

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    assert sum(post_state.balances) == sum(state.balances)
    assert post_state.balances[0] == post_state.balances[3] == 8192 * ETH
    assert_merged(post_spec, state, post_state, 1)
    # The 33 ETH source moves the 32 ETH that fit and keeps one ETH
    assert_partially_merged(post_spec, state, post_state, 5, ETH)
    for index in (2, 4):
        assert_not_merged(post_spec, state, post_state, index)

    # Pending deposits do not enter the space check or move with a source.
    after = post_state.copy()
    post_spec.process_pending_deposits(after)
    for index in (0, 1, 3):
        assert after.balances[index] == post_state.balances[index] + ETH
    # Sources that keep a balance exit as unregistered and wait for
    # withdrawability, like rejected ones.
    assert list(after.pending_deposits) == [post_state.pending_deposits[i] for i in (2, 4, 5)]
    for index in (2, 4, 5):
        assert after.balances[index] == post_state.balances[index]


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_registration_sweep_thresholds(spec, phases, state):
    prepare(spec, state, skip=range(10))
    # (credentials, threshold, balance, effective balance, expected stored cap)
    cases = [
        # A 0x01 validator opting in above 32 ETH switches; its balance above
        # the effective balance does not raise the threshold
        ("eth1", 33, 40 * ETH, 32 * ETH, 33),
        # A 0x02 validator out of range keeps 2048 ETH
        ("compounding", 0, 32 * ETH, 32 * ETH, 2048),
        # The bounds of the range
        ("compounding", 32, 32 * ETH, 32 * ETH, 32),
        ("compounding", 8192, 32 * ETH, 32 * ETH, 8192),
        ("compounding", 8193, 32 * ETH, 32 * ETH, 2048),
        # Balance above the effective balance never raises the threshold
        ("compounding", 32, 33 * ETH, 32 * ETH, 32),
        ("compounding", 32, 40 * ETH + 7, 32 * ETH, 32),
        ("compounding", 0, 9000 * ETH, 2048 * ETH, 2048),
        # A threshold below the effective balance is raised to it
        ("compounding", 32, 33 * ETH, 33 * ETH, 33),
        ("compounding", 40, 2048 * ETH, 2048 * ETH, 2048),
    ]
    for index, (credentials, threshold, balance, effective, _) in enumerate(cases):
        if credentials == "eth1":
            set_eth1(spec, state, index)
        register(spec, state, index, sweep_threshold=threshold)
        set_balance(state, index, balance, effective)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    for index, (_, _, _, effective, cap) in enumerate(cases):
        validator = post_state.validators[index]
        # Only the prefix of a 0x01 validator changes; 0x02 credentials do not
        credentials = state.validators[index].withdrawal_credentials
        assert validator.withdrawal_credentials == switched(post_spec, credentials)
        assert stored_cap(validator) == cap
        assert post_spec.get_max_effective_balance(validator) == cap * ETH
        assert validator.effective_balance == effective
        assert validator.exit_epoch == post_spec.FAR_FUTURE_EPOCH


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_consolidation_requires_compounding_target(spec, phases, state):
    # Sources precede their targets. Only the valid 33 ETH registration opts in.
    prepare(spec, state, skip=range(6))
    for target, threshold in enumerate((32, 8193, 33)):
        set_eth1(spec, state, target)
        set_balance(state, target, 40 * ETH, 32 * ETH)
        set_balance(state, target + 3, 32 * ETH)
        register(spec, state, target + 3, target=target, sweep_threshold=128)
        register(spec, state, target, sweep_threshold=threshold)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    for target in (0, 1):
        assert_not_merged(post_spec, state, post_state, target + 3)
        validator = post_state.validators[target]
        assert validator.withdrawal_credentials == state.validators[target].withdrawal_credentials
        assert validator.effective_balance == 32 * ETH
        assert post_state.balances[target] == 40 * ETH
        assert validator.pubkey == xmss_pubkeys[target]
        assert validator.exit_epoch == post_spec.FAR_FUTURE_EPOCH

    assert_merged(post_spec, state, post_state, 5)
    validator = post_state.validators[2]
    credentials = state.validators[2].withdrawal_credentials
    assert validator.withdrawal_credentials == switched(post_spec, credentials)
    assert stored_cap(validator) == 72
    assert post_state.balances[2] == validator.effective_balance == 72 * ETH


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_eth1_keeps_heze_sweep_without_merge(spec, phases, state):
    prepare(spec, state, skip=range(6))
    for index, threshold in enumerate((0, 31, 32, 8193, 32)):
        state.validators[index].withdrawal_credentials = (
            spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x55" * 11 + ADDRESS
        )
        set_balance(state, index, 40 * ETH, 32 * ETH)
        register(spec, state, index, sweep_threshold=threshold)
    # Naming a target is insufficient: the target stays 0x01, so nothing merges.
    register(spec, state, 5, target=4)
    set_balance(state, 5, 8153 * ETH + 1, 2048 * ETH)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    assert_not_merged(post_spec, state, post_state, 5)
    after = post_state.copy()
    post_spec.process_effective_balance_updates(after)
    for index in range(5):
        validator = post_state.validators[index]
        assert validator.withdrawal_credentials == state.validators[index].withdrawal_credentials
        assert post_spec.get_max_effective_balance(validator) == 32 * ETH
        assert validator.effective_balance == after.validators[index].effective_balance == 32 * ETH
        after.next_withdrawal_validator_index = index
        withdrawals, _, _ = post_spec.get_validators_sweep_withdrawals(after, 0, [])
        assert withdrawals[0].validator_index == index
        assert withdrawals[0].amount == 8 * ETH


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_ignores_unregistered_compounding_padding(spec, phases, state):
    # Bytes 1-2 no longer hold a cap, so whatever they hold is kept and ignored.
    # (old bytes, balance, sweep after an epoch update)
    cases = [
        (100, 2050 * ETH, 2 * ETH),
        (100, 2048 * ETH, 0),
        (100, 2049 * ETH + ETH // 4, ETH + ETH // 4),
        (100, 100 * ETH + ETH // 2, 0),
        (100, 101 * ETH, 0),
        (0, 2050 * ETH, 2 * ETH),
        (31, 32 * ETH, 0),
        (8193, 32 * ETH, 0),
        (4096, 2050 * ETH, 2 * ETH),
        (100, 9000 * ETH, 6952 * ETH),
    ]
    prepare(spec, state, skip=range(len(cases)))
    for index, (old, balance, _) in enumerate(cases):
        state.validators[index].withdrawal_credentials = (
            spec.COMPOUNDING_WITHDRAWAL_PREFIX + old.to_bytes(2, "little") + b"\x55" * 9 + ADDRESS
        )
        set_balance(state, index, balance, min(balance // ETH, 2048) * ETH)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    after = post_state.copy()
    post_spec.process_effective_balance_updates(after)
    for index, (_, _, swept) in enumerate(cases):
        validator = post_state.validators[index]
        assert validator.exit_epoch == post_state.fork.epoch
        assert validator.withdrawal_credentials == state.validators[index].withdrawal_credentials
        assert stored_cap(validator) == 2048
        assert post_spec.get_max_effective_balance(validator) == 2048 * ETH
        assert validator.effective_balance == state.validators[index].effective_balance
        after.next_withdrawal_validator_index = index
        withdrawals, _, _ = post_spec.get_validators_sweep_withdrawals(after, 0, [])
        assert sum(w.amount for w in withdrawals if w.validator_index == index) == swept


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_pending_consolidation_into_unregistered_target(spec, phases, state):
    prepare(spec, state, skip=(0, 1))
    set_balance(state, 0, 2048 * ETH)
    set_balance(state, 1, 32 * ETH)
    epoch = spec.get_current_epoch(state)
    state.validators[0].exit_epoch = epoch
    state.validators[0].withdrawable_epoch = epoch + 1
    state.validators[1].withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x20" + b"\x00" * 10 + ADDRESS
    )
    state.pending_consolidations.append(spec.PendingConsolidation(source_index=0, target_index=1))

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    # The target did not register, so the entry is cancelled: the source keeps
    # its balance and, exiting at the upgrade epoch, its withdrawable epoch
    assert len(post_state.pending_consolidations) == 0
    assert post_state.balances[0] == 2048 * ETH
    assert post_state.validators[0].withdrawable_epoch == epoch + 1
    assert post_state.balances[1] == 32 * ETH


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_consolidation_requires_active_source_and_target(spec, phases, state):
    """
    A consolidation applies only when both its source and its target are
    active at the upgrade epoch, as for an EIP-7251 consolidation. Otherwise an
    active source could move its stake into a validator that is not yet active,
    removing active stake without churn.
    """
    # (target, source): active into active, active into pending,
    # pending into active
    merged, into_pending, from_pending = (0, 1), (2, 3), (4, 5)
    prepare(spec, state, skip=(1, 3, 5))
    epoch = spec.get_current_epoch(state)
    for target, source in (merged, into_pending, from_pending):
        set_balance(state, target, 32 * ETH)
        set_balance(state, source, 32 * ETH)
        register(spec, state, source, target=target)
    for pending in (into_pending[0], from_pending[1]):
        state.validators[pending].activation_epoch = epoch + 1
        assert not spec.is_active_validator(state.validators[pending], epoch)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    target, source = merged
    assert_merged(post_spec, state, post_state, source)
    assert post_state.balances[target] == 64 * ETH
    assert post_state.validators[target].effective_balance == 64 * ETH
    for target, source in (into_pending, from_pending):
        assert_not_merged(post_spec, state, post_state, source)
        assert post_state.balances[target] == 32 * ETH
        assert post_state.validators[target].pubkey == xmss_pubkeys[target]


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_pending_consolidation_into_consolidated_source(spec, phases, state):
    """
    S registered a PQ consolidation into T, and X has a pending consolidation
    into S, in either order. The upgrade merges S into T and cancels X -> S,
    since S is no longer registered for itself, so X keeps its balance.
    """
    # (T, S, X): X -> S pending first, then S -> T registered; and the reverse
    first, second = (0, 1, 2), (3, 4, 5)
    prepare(spec, state, skip=(1, 2, 4, 5))
    for index in range(6):
        set_balance(state, index, 32 * ETH)
    epoch = spec.get_current_epoch(state)

    def register_consolidation(target, source):
        request = prepare_validator_pq_registration_request(
            spec, state, source, spec.Bytes80(), target_index=target
        )
        spec.process_validator_pq_registration_request(state, request)

    def let_pending_consolidation_complete(source):
        state.validators[source].exit_epoch = epoch
        state.validators[source].withdrawable_epoch = epoch + 1

    target, source, other = first
    state.pending_consolidations.append(
        spec.PendingConsolidation(source_index=other, target_index=source)
    )
    let_pending_consolidation_complete(other)
    register_consolidation(target, source)

    target, source, other = second
    register_consolidation(target, source)
    # The pending consolidation is queued directly, since the test state has no
    # consolidation churn on mainnet
    state.pending_consolidations.append(
        spec.PendingConsolidation(source_index=other, target_index=source)
    )
    let_pending_consolidation_complete(other)

    # Heze accepts both consolidations
    consolidations = [
        (registration.validator_index, registration.target_index)
        for registration in state.validator_pq_registrations
        if registration.validator_index != registration.target_index
    ]
    assert consolidations == [(1, 0), (4, 3)]
    total = sum(state.balances)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    assert sum(post_state.balances) == total
    assert len(post_state.pending_consolidations) == 0
    for target, source, other in (first, second):
        assert_merged(post_spec, state, post_state, source)
        assert post_state.balances[target] == 64 * ETH
        # S is no longer registered for itself, so X -> S is cancelled: X keeps
        # its balance and, exiting at the upgrade epoch, its withdrawable epoch
        assert post_state.balances[other] == 32 * ETH
        assert post_state.validators[other].withdrawable_epoch == epoch + 1


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_settles_pending_consolidations(spec, phases, state):
    """
    Pending consolidations carried from Heze are settled at the upgrade, in
    queue order and after the registration merges. Each moves the source's
    principal, at most its effective balance, into the room its target has left,
    only into a target registered for itself, compounding, active and not
    exiting. What does not move stays on the source. A source due to exit after
    the upgrade keeps a remainder until max(its withdrawable epoch, upgrade +
    UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY); one that exited by the
    upgrade keeps its withdrawable epoch.
    """
    epoch = spec.get_current_epoch(state)
    delay = phases[PQ].config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
    min_delay = spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    late = epoch + delay
    # Pending sources and validators that do not register
    sources = list(range(10, 22))
    unregistered = sources + [8, 9]
    prepare(spec, state, skip=unregistered)

    def pend(source, target, exit_epoch, balance=32 * ETH, effective=32 * ETH, withdrawable=None):
        set_balance(state, source, balance, effective)
        state.validators[source].exit_epoch = exit_epoch
        state.validators[source].withdrawable_epoch = (
            exit_epoch + min_delay if withdrawable is None else withdrawable
        )
        state.pending_consolidations.append(
            spec.PendingConsolidation(source_index=source, target_index=target)
        )

    # Targets: 0 open, 1 nearly full, 2 also gets a registered merge from 8,
    # 3 exiting, 4 pending activation, 5 untouched by a zero-principal entry,
    # 9 unregistered
    for target in range(6):
        set_balance(state, target, 32 * ETH)
    set_balance(state, 1, 8180 * ETH, 2048 * ETH)
    set_balance(state, 5, 40 * ETH, 32 * ETH)
    state.validators[3].exit_epoch = epoch + 10
    state.validators[4].activation_epoch = epoch + 1
    register(spec, state, 8, target=2)
    set_balance(state, 8, 32 * ETH)

    pend(10, 0, epoch + 1, balance=33 * ETH)  # moves its 32 ETH principal
    pend(11, 0, epoch + 1, withdrawable=late + 10)  # fully moved, so capped as usual
    pend(12, 1, epoch + 1)  # 12 ETH fit, 20 stay
    pend(13, 1, epoch + 1)  # target full, cancelled
    pend(14, 2, epoch + 1)  # after the registered merge from 8
    pend(15, 3, epoch + 1)  # exiting target, cancelled
    pend(16, 4, epoch + 1)  # inactive target, cancelled
    pend(17, 5, epoch + 1, effective=0)  # no principal, nothing moves
    pend(18, 9, epoch)  # unregistered target, cancelled, exited by F
    pend(19, 9, epoch + 1)  # unregistered target, cancelled, exits after F
    pend(20, 9, epoch + 1, withdrawable=late + 10)  # already later than F + D
    pend(21, 0, epoch + 1)
    state.validators[21].slashed = True  # dropped, keeps everything
    total = sum(state.balances)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    assert sum(post_state.balances) == total
    assert len(post_state.pending_consolidations) == 0
    balances = post_state.balances
    validators = post_state.validators
    # Targets, repriced at once with the other targets
    assert balances[0] == 96 * ETH
    assert validators[0].effective_balance == 96 * ETH
    assert balances[1] == 8192 * ETH
    assert validators[1].effective_balance == 8192 * ETH
    assert validators[1].sweep_threshold == 8192 * ETH
    assert balances[2] == 96 * ETH
    assert validators[2].effective_balance == 96 * ETH
    for target in (3, 4):
        assert balances[target] == 32 * ETH
    # A zero-principal entry does not reprice its target
    assert balances[5] == 40 * ETH
    assert validators[5].effective_balance == 32 * ETH
    assert validators[5].sweep_threshold == 2048 * ETH
    assert_merged(post_spec, state, post_state, 8)

    # Sources
    expected = {
        10: (ETH, late),
        11: (0, late),
        12: (20 * ETH, late),
        13: (32 * ETH, late),
        14: (0, epoch + 1 + min_delay),
        15: (32 * ETH, late),
        16: (32 * ETH, late),
        17: (32 * ETH, late),
        18: (32 * ETH, epoch + min_delay),
        19: (32 * ETH, late),
        20: (32 * ETH, late + 10),
        21: (32 * ETH, epoch + 1 + min_delay),
    }
    for source, (balance, withdrawable) in expected.items():
        assert balances[source] == balance, source
        assert validators[source].exit_epoch == epoch, source
        assert validators[source].withdrawable_epoch == withdrawable, source


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_unfinalized_consolidation_and_registration(spec, phases, state):
    # Finalize epoch 2 and write some entries after its start slot
    for _ in range(4):
        next_epoch(spec, state)
    state.finalized_checkpoint = spec.Checkpoint(epoch=2, root=spec.get_block_root(state, 2))
    finalized_slot = spec.compute_start_slot_at_epoch(2)
    prepare(spec, state, skip=(0, 1, 2, 3, 4))
    # 1 into 0 at the finalized slot: applied
    register(spec, state, 0, slot=finalized_slot)
    register(spec, state, 1, target=0, slot=finalized_slot)
    # 3 into 2 one slot later: not applied
    register(spec, state, 2, slot=finalized_slot)
    register(spec, state, 3, target=2, slot=finalized_slot + 1)
    # 4 registers for itself one slot later: unregistered
    register(spec, state, 4, slot=finalized_slot + 1)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    assert post_state.balances[0] == state.balances[0] + state.balances[1]
    assert_merged(post_spec, state, post_state, 1)
    assert post_state.balances[2] == state.balances[2]
    assert_not_merged(post_spec, state, post_state, 3)
    assert_not_merged(post_spec, state, post_state, 4)
