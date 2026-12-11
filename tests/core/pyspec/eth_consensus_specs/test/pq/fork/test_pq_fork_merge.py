from eth_consensus_specs.test.context import (
    _with_config_overrides_emit,
    spec_test,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.attesting_set import get_core, is_outside_core
from eth_consensus_specs.test.helpers.pq.fork import (
    PQ_FORK_TEST_META_TAGS,
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.utils import with_meta_tags

CAP = 32
ADDRESS = b"\x22" * 20
ETH = 10**9


def compounding(spec, address=ADDRESS, cap_eth=0):
    return spec.Bytes32(
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + cap_eth.to_bytes(2, "little") + b"\x00" * 9 + address
    )


def eth1(spec, address=ADDRESS):
    return spec.Bytes32(spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + address)


def set_compounding_credentials(spec, state):
    for validator in state.validators:
        validator.withdrawal_credentials = compounding(spec)


def set_balance(state, index, eth):
    state.validators[index].effective_balance = eth * ETH
    state.balances[index] = eth * ETH


def get_registration(state, index):
    return next(r for r in state.validator_pq_registrations if r.validator_index == index)


def register_consolidation(spec, state, source, target):
    """
    Register for ``source`` a consolidation into ``target``, repeating the
    target's PQ data and sweep threshold as Heze requires.
    """
    target_registration = get_registration(state, target)
    state.validator_pq_registrations.append(
        spec.ValidatorPQRegistration(
            validator_index=source,
            target_index=target,
            pq_data=target_registration.pq_data,
            sweep_threshold=target_registration.sweep_threshold,
        )
    )


def run_upgrade(post_spec, state):
    yield "pre", state
    post_state = post_spec.upgrade_to_pq(state.copy())
    yield "post", post_state
    return post_state


def assert_merged_source(post_spec, pre_state, post_state, index):
    validator = post_state.validators[index]
    assert post_state.balances[index] == 0
    assert validator.effective_balance == 0
    assert validator.exit_epoch == validator.withdrawable_epoch == post_state.fork.epoch
    assert validator.pubkey == post_spec.compute_legacy_xmss_pubkey(
        pre_state.validators[index].pubkey
    )
    assert index not in post_state.proposer_lookahead


def assert_unregistered(post_spec, pre_state, post_state, index):
    validator = post_state.validators[index]
    assert post_state.balances[index] == pre_state.balances[index]
    assert validator.exit_epoch == post_state.fork.epoch
    assert validator.pubkey == post_spec.compute_legacy_xmss_pubkey(
        pre_state.validators[index].pubkey
    )


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@_with_config_overrides_emit({"CORE_SIZE": CAP}, emitted_fork=PQ)
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_merges_into_target(spec, phases, state):
    set_compounding_credentials(spec, state)
    set_balance(state, 3, 1000)
    set_balance(state, 5, 1500)
    set_balance(state, 9, 700)
    # A partial withdrawal from 9, queued before it registered its consolidation
    state.pending_partial_withdrawals.append(
        spec.PendingPartialWithdrawal(validator_index=9, amount=10 * ETH, withdrawable_epoch=7)
    )
    register_xmss_pubkeys(spec, state, [i for i in range(len(state.validators)) if i not in (5, 9)])
    register_consolidation(spec, state, 5, 3)
    register_consolidation(spec, state, 9, 3)
    total_balance = sum(state.balances)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    epoch = post_state.fork.epoch
    assert sum(post_state.balances) == total_balance
    # 3 takes the balances of 5 and 9 and joins the core at once; its default
    # threshold is raised to its new balance, which its credentials store
    assert post_state.balances[3] == 3200 * ETH
    assert post_state.validators[3].effective_balance == 3200 * ETH
    assert post_state.validators[3].withdrawal_credentials == compounding(spec, cap_eth=3200)
    assert 3 in get_core(post_spec, post_state, epoch)
    assert post_state.validators[3].pubkey == xmss_pubkeys[3]
    assert post_state.validators[3].vrf_root == get_vrf_root(3)
    for index in (5, 9):
        assert_merged_source(post_spec, state, post_state, index)
        assert index not in get_core(post_spec, post_state, epoch)
        assert not is_outside_core(post_spec, post_state, index, epoch)
    pubkeys = [validator.pubkey for validator in post_state.validators]
    assert pubkeys.count(xmss_pubkeys[3]) == 1
    # The partial withdrawal stays on the exited source, which cannot process it
    assert post_state.pending_partial_withdrawals[0].validator_index == 9
    assert not post_spec.is_eligible_for_partial_withdrawals(
        post_state.validators[9], post_state.balances[9]
    )


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_merge_above_cap(spec, phases, state):
    set_compounding_credentials(spec, state)
    set_balance(state, 0, 6000)
    set_balance(state, 1, 6000)
    register_xmss_pubkeys(spec, state, [i for i in range(len(state.validators)) if i != 1])
    register_consolidation(spec, state, 1, 0)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    # The cap is raised only up to the PQ maximum; the rest stays for the sweep
    assert post_state.balances[0] == 12000 * ETH
    assert post_state.validators[0].effective_balance == 8192 * ETH
    assert post_state.validators[0].withdrawal_credentials == compounding(spec, cap_eth=8192)
    assert post_spec.is_partially_withdrawable_validator(
        post_state.validators[0], post_state.balances[0]
    )
    assert post_state.balances[1] == 0


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_merge_to_exactly_electra_cap(spec, phases, state):
    set_compounding_credentials(spec, state)
    set_balance(state, 0, 1024)
    set_balance(state, 1, 1024)
    register_xmss_pubkeys(spec, state, [i for i in range(len(state.validators)) if i != 1])
    register_consolidation(spec, state, 1, 0)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    target = post_state.validators[0]
    assert target.effective_balance == 2048 * ETH
    # The default is stored as zero: the credentials do not change
    assert target.withdrawal_credentials == compounding(spec)
    assert post_spec.get_max_effective_balance(target) == 2048 * ETH


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_merge_other_address_and_eth1(spec, phases, state):
    set_compounding_credentials(spec, state)
    # 11 merges into 3, at another address; 12 into 4, a `0x01` validator;
    # 7, a `0x01` source, into 2
    state.validators[3].withdrawal_credentials = compounding(spec, address=b"\x44" * 20)
    state.validators[4].withdrawal_credentials = eth1(spec)
    state.validators[7].withdrawal_credentials = eth1(spec)
    sources = [7, 11, 12]
    register_xmss_pubkeys(
        spec, state, [i for i in range(len(state.validators)) if i not in sources]
    )
    register_consolidation(spec, state, 11, 3)
    register_consolidation(spec, state, 12, 4)
    register_consolidation(spec, state, 7, 2)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    for source, target in [(11, 3), (12, 4), (7, 2)]:
        assert_merged_source(post_spec, state, post_state, source)
        assert post_state.balances[target] == state.balances[target] + state.balances[source]
    # The `0x01` target becomes `0x02`, its cap raised from 32 to its balance
    assert post_state.validators[4].withdrawal_credentials == compounding(spec, cap_eth=64)
    assert post_state.validators[4].effective_balance == 64 * ETH
    assert post_state.validators[3].withdrawal_credentials == compounding(
        spec, address=b"\x44" * 20
    )
    assert post_state.validators[3].effective_balance == 64 * ETH


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_consolidations_dropped(spec, phases, state):
    set_compounding_credentials(spec, state)
    # 13 names 15, which then registered a consolidation itself; 14 names 6,
    # whose own registration Heze removed; 16 and 17 repeat stale PQ data of 8
    # and a stale sweep threshold of 9, after their targets changed
    sources = [13, 14, 15, 16, 17]
    register_xmss_pubkeys(
        spec, state, [i for i in range(len(state.validators)) if i not in sources]
    )
    state.validator_pq_registrations.append(
        spec.ValidatorPQRegistration(validator_index=15, target_index=15, pq_data=b"\x15" * 72)
    )
    register_consolidation(spec, state, 13, 15)
    get_registration(state, 15).target_index = 5
    get_registration(state, 15).pq_data = get_registration(state, 5).pq_data
    register_consolidation(spec, state, 14, 6)
    state.validator_pq_registrations = spec.ValidatorPQRegistrations(
        data=[r for r in state.validator_pq_registrations if r.validator_index != 6]
    )
    register_consolidation(spec, state, 16, 8)
    get_registration(state, 16).pq_data = b"\x99" * 72
    register_consolidation(spec, state, 17, 9)
    get_registration(state, 17).sweep_threshold = 4096

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    # Each source keeps its balance, holds no key and is exited, as is 6
    for index in [13, 14, 6]:
        assert_unregistered(post_spec, state, post_state, index)
    # 16 and 17 follow their targets as they stand
    for source, target in [(16, 8), (17, 9)]:
        assert_merged_source(post_spec, state, post_state, source)
        assert post_state.balances[target] == state.balances[target] + state.balances[source]
    # 15's own consolidation is followed: one hop only
    assert_merged_source(post_spec, state, post_state, 15)
    assert post_state.balances[5] == state.balances[5] + state.balances[15]


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_applies_sweep_thresholds(spec, phases, state):
    set_compounding_credentials(spec, state)
    set_balance(state, 0, 2048)
    for index in (1, 4):
        state.validators[index].withdrawal_credentials = eth1(spec)
    register_xmss_pubkeys(spec, state)
    # 0 asks for 32 below its balance; 1, `0x01`, asks for 2,048; 2 asks for
    # 2,048; 3 for a value out of range; 4, `0x01`, keeps the default; 5 asks
    # for 4,096
    for index, eth in [(0, 32), (1, 2048), (2, 2048), (3, 9000), (5, 4096)]:
        get_registration(state, index).sweep_threshold = eth

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    validators = post_state.validators
    # A threshold more than one increment below the balance is raised to it
    assert validators[0].withdrawal_credentials == compounding(spec)
    assert validators[0].effective_balance == 2048 * ETH
    # The `0x01` validator asking for 2,048 switches, with the default stored
    assert validators[1].withdrawal_credentials == compounding(spec)
    assert validators[2].withdrawal_credentials == compounding(spec)
    # Out of range falls back to the maximum the validator had
    assert validators[3].withdrawal_credentials == compounding(spec)
    # A `0x01` validator keeping 32 stays `0x01`
    assert validators[4].withdrawal_credentials == eth1(spec)
    assert validators[5].withdrawal_credentials == compounding(spec, cap_eth=4096)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_deposit_to_merged_validator(spec, phases, state):
    set_compounding_credentials(spec, state)
    register_xmss_pubkeys(spec, state, [i for i in range(len(state.validators)) if i != 5])
    register_consolidation(spec, state, 5, 3)
    amount = 10 * ETH
    state.pending_deposits.append(
        spec.PendingDeposit(
            pubkey=state.validators[5].pubkey,
            withdrawal_credentials=state.validators[5].withdrawal_credentials,
            amount=amount,
            slot=spec.GENESIS_SLOT,
        )
    )

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    target_balance = post_state.balances[3]
    post_spec.process_pending_deposits(post_state)

    # The deposit tops up the merged validator, not the target, and the sweep
    # can withdraw it at once
    assert post_state.balances[5] == amount
    assert post_state.balances[3] == target_balance
    assert post_spec.is_fully_withdrawable_validator(
        post_state.validators[5], post_state.balances[5], post_spec.get_current_epoch(post_state)
    )


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_ptc_redrawn_without_merged_sources(spec, phases, state):
    set_compounding_credentials(spec, state)
    sources = list(range(1, len(state.validators), 2))
    register_xmss_pubkeys(
        spec, state, [i for i in range(len(state.validators)) if i not in sources]
    )
    for source in sources:
        register_consolidation(spec, state, source, source - 1)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    # The window's entries for the upgrade epoch and the next
    for ptc in post_state.ptc_window[post_spec.SLOTS_PER_EPOCH :]:
        assert len(ptc) == post_spec.PTC_SIZE_PQ
        for index in ptc:
            assert index not in sources
            assert post_state.validators[index].pubkey == xmss_pubkeys[index]


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_cap_ignores_unswept_balance_and_keeps_stored_cap(spec, phases, state):
    set_compounding_credentials(spec, state)
    # 0 keeps 2,048 but holds 2.5 ETH of unswept rewards or a top-up; 1 stores
    # a cap of 4,096 from its deposit and registers no valid threshold
    state.validators[0].effective_balance = 2048 * ETH
    state.balances[0] = 2050 * ETH + 500_000_000
    state.validators[1].withdrawal_credentials = compounding(spec, cap_eth=4096)
    register_xmss_pubkeys(spec, state)
    get_registration(state, 0).sweep_threshold = 2048

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    assert post_state.validators[0].withdrawal_credentials == compounding(spec)
    assert post_state.validators[0].effective_balance == 2048 * ETH
    assert post_spec.is_partially_withdrawable_validator(
        post_state.validators[0], post_state.balances[0]
    )
    assert post_state.validators[1].withdrawal_credentials == compounding(spec, cap_eth=4096)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_clears_stale_cap_of_unregistered(spec, phases, state):
    set_compounding_credentials(spec, state)
    # 0 does not register, and its credentials carry 64 in bytes 1 and 2
    state.validators[0].withdrawal_credentials = compounding(spec, cap_eth=64)
    set_balance(state, 0, 2048)
    register_xmss_pubkeys(spec, state, range(1, len(state.validators)))

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    validator = post_state.validators[0]
    assert validator.withdrawal_credentials == compounding(spec)
    # A top-up cannot lower its effective balance to 64 and sweep the rest
    post_state.balances[0] += 2 * ETH
    post_spec.process_effective_balance_updates(post_state)
    assert post_state.validators[0].effective_balance == 2048 * ETH
    assert validator.withdrawable_epoch > post_state.fork.epoch
