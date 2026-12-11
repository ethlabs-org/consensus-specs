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


def set_sweep_threshold(state, index, eth):
    get_registration(state, index).sweep_threshold = eth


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
    # Registrations are written in epoch 0; finalize it so that they count
    state.finalized_checkpoint.epoch = max(state.finalized_checkpoint.epoch, 1)
    yield "pre", state
    post_state = post_spec.upgrade_to_pq(state.copy())
    yield "post", post_state
    return post_state


def assert_merged_source(post_spec, pre_state, post_state, index):
    validator = post_state.validators[index]
    epoch = post_state.fork.epoch
    assert post_state.balances[index] == 0
    assert validator.effective_balance == 0
    assert validator.exit_epoch == validator.withdrawable_epoch == epoch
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
    # Not merged, at the old cap, keeping today's threshold
    set_balance(state, 10, 2048)
    # A partial withdrawal from 9, queued before it registered its consolidation
    state.pending_partial_withdrawals.append(
        spec.PendingPartialWithdrawal(validator_index=9, amount=10 * ETH, withdrawable_epoch=7)
    )
    register_xmss_pubkeys(spec, state, [i for i in range(len(state.validators)) if i not in (5, 9)])
    set_sweep_threshold(state, 3, 8192)
    set_sweep_threshold(state, 10, 2048)
    register_consolidation(spec, state, 5, 3)
    register_consolidation(spec, state, 9, 3)
    total_balance = sum(state.balances)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    epoch = post_state.fork.epoch
    assert sum(post_state.balances) == total_balance
    # 3 takes the balances of 5 and 9 and joins the core at once
    assert post_state.balances[3] == 3200 * ETH
    assert post_state.validators[3].effective_balance == 3200 * ETH
    assert post_state.validators[3].withdrawal_credentials == compounding(spec, cap_eth=8192)
    assert post_spec.get_max_effective_balance(post_state.validators[3]) == 8192 * ETH
    assert 3 in get_core(post_spec, post_state, epoch)
    assert post_state.validators[3].pubkey == xmss_pubkeys[3]
    assert post_state.validators[3].vrf_root == get_vrf_root(3)
    for index in (5, 9):
        assert_merged_source(post_spec, state, post_state, index)
        assert index not in get_core(post_spec, post_state, epoch)
        assert not is_outside_core(post_spec, post_state, index, epoch)
    # The partial withdrawal stays queued on the exited source and lapses
    assert post_state.pending_partial_withdrawals[0].validator_index == 9
    assert not post_spec.is_eligible_for_partial_withdrawals(
        post_state.validators[9], post_state.balances[9]
    )
    # A threshold of 2,048 keeps the credentials byte for byte
    assert (
        post_state.validators[10].withdrawal_credentials
        == state.validators[10].withdrawal_credentials
    )


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_merge_follows_target_key_and_threshold(spec, phases, state):
    set_compounding_credentials(spec, state)
    set_balance(state, 0, 2048)
    set_balance(state, 1, 2048)
    register_xmss_pubkeys(spec, state, [i for i in range(len(state.validators)) if i != 1])
    set_sweep_threshold(state, 0, 2048)
    register_consolidation(spec, state, 1, 0)
    # The target then changes its key and its threshold, which in Heze leaves
    # the source's registration repeating stale values
    target_registration = get_registration(state, 0)
    target_registration.pq_data = xmss_pubkeys[40] + get_vrf_root(40)
    target_registration.sweep_threshold = 4096

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    assert post_state.balances[0] == 4096 * ETH
    assert post_state.validators[0].effective_balance == 4096 * ETH
    assert post_state.validators[0].pubkey == xmss_pubkeys[40]
    assert post_spec.get_max_effective_balance(post_state.validators[0]) == 4096 * ETH
    assert_merged_source(post_spec, state, post_state, 1)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_merge_above_cap(spec, phases, state):
    set_compounding_credentials(spec, state)
    set_balance(state, 0, 6000)
    set_balance(state, 1, 6000)
    register_xmss_pubkeys(spec, state, [i for i in range(len(state.validators)) if i != 1])
    set_sweep_threshold(state, 0, 8192)
    register_consolidation(spec, state, 1, 0)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    # The balance above the cap stays on the target for the sweep
    assert post_state.balances[0] == 12000 * ETH
    assert post_state.validators[0].effective_balance == 8192 * ETH
    assert post_spec.is_partially_withdrawable_validator(
        post_state.validators[0], post_state.balances[0]
    )
    assert post_state.balances[1] == 0


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_merge_other_address_and_eth1_target(spec, phases, state):
    set_compounding_credentials(spec, state)
    # 11 merges into 3, at another address; 12 into 4, a `0x01` validator that
    # keeps 32 ETH; 7, a `0x01` source, into 2
    state.validators[3].withdrawal_credentials = compounding(spec, address=b"\x44" * 20)
    state.validators[4].withdrawal_credentials = eth1(spec)
    state.validators[7].withdrawal_credentials = eth1(spec)
    sources = [7, 11, 12]
    register_xmss_pubkeys(
        spec, state, [i for i in range(len(state.validators)) if i not in sources]
    )
    set_sweep_threshold(state, 4, 32)
    register_consolidation(spec, state, 11, 3)
    register_consolidation(spec, state, 12, 4)
    register_consolidation(spec, state, 7, 2)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    for source, target in [(11, 3), (12, 4), (7, 2)]:
        assert_merged_source(post_spec, state, post_state, source)
        assert post_state.balances[target] == state.balances[target] + state.balances[source]
        assert post_state.validators[target].withdrawal_credentials == (
            state.validators[target].withdrawal_credentials
        )
    # The `0x01` target keeps 32 ETH effective, and the sweep takes the rest
    assert post_state.validators[4].effective_balance == 32 * ETH
    assert post_spec.is_partially_withdrawable_validator(
        post_state.validators[4], post_state.balances[4]
    )
    assert post_state.validators[3].effective_balance == 64 * ETH


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_consolidations_dropped(spec, phases, state):
    set_compounding_credentials(spec, state)
    # 13 names 15, which then registered a consolidation itself; 14 names 6,
    # whose registration Heze removed when it exited; 16's own entry and 17's
    # target were written in an epoch that is not finalized
    sources = [13, 14, 15, 16, 17]
    register_xmss_pubkeys(
        spec, state, [i for i in range(len(state.validators)) if i not in sources]
    )
    state.validator_pq_registrations.append(
        spec.ValidatorPQRegistration(validator_index=15, target_index=15, pq_data=b"\x15" * 72)
    )
    register_consolidation(spec, state, 13, 15)
    get_registration(state, 15).target_index = 5
    register_consolidation(spec, state, 14, 6)
    state.validator_pq_registrations = spec.ValidatorPQRegistrations(
        data=[r for r in state.validator_pq_registrations if r.validator_index != 6]
    )
    register_consolidation(spec, state, 16, 8)
    get_registration(state, 16).epoch = 1
    register_consolidation(spec, state, 17, 9)
    get_registration(state, 9).epoch = 1

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    # Each source keeps its balance, holds no key and is exited, and so is 9
    for index in [13, 14, 16, 17, 6, 9]:
        assert_unregistered(post_spec, state, post_state, index)
    # 15's own consolidation is followed: one hop only
    assert_merged_source(post_spec, state, post_state, 15)
    assert post_state.balances[5] == state.balances[5] + state.balances[15]
    assert post_state.balances[8] == state.balances[8]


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
    # 0 lowers its maximum to 32 ETH, below its balance; 1, `0x01`, asks for
    # 2,048; 2 asks for 2,048, which it has; 3 asks for a value out of range;
    # 4, `0x01`, keeps 32; 5 asks for 4,096
    for index, eth in [(0, 32), (1, 2048), (2, 2048), (3, 9000), (4, 32), (5, 4096)]:
        set_sweep_threshold(state, index, eth)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    validators = post_state.validators
    assert validators[0].withdrawal_credentials == compounding(spec, cap_eth=32)
    assert validators[0].effective_balance == 32 * ETH
    assert post_state.balances[0] == 2048 * ETH
    assert post_spec.is_partially_withdrawable_validator(validators[0], post_state.balances[0])
    # 1 switches to the plain `0x02` credentials of today
    assert validators[1].withdrawal_credentials == compounding(spec)
    assert post_spec.get_max_effective_balance(validators[1]) == 2048 * ETH
    for index in (2, 3, 4):
        assert (
            validators[index].withdrawal_credentials
            == state.validators[index].withdrawal_credentials
        )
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
def test_fork_settles_pending_consolidations(spec, phases, state):
    set_compounding_credentials(spec, state)
    set_balance(state, 5, 1000)
    current_epoch = spec.get_current_epoch(state)
    # 40 and 41 consolidate into 5 through EIP-7251 and wait in the queue; 41
    # was slashed meanwhile
    for index in (40, 41):
        source = state.validators[index]
        source.exit_epoch = spec.compute_activation_exit_epoch(current_epoch) + 100
        source.withdrawable_epoch = (
            source.exit_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
        )
        state.pending_consolidations.append(
            spec.PendingConsolidation(source_index=index, target_index=5)
        )
    state.validators[41].slashed = True
    state.balances[40] += 1 * ETH
    register_xmss_pubkeys(
        spec, state, [i for i in range(len(state.validators)) if i not in (40, 41)]
    )

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    epoch = post_state.fork.epoch
    assert len(post_state.pending_consolidations) == 0
    assert post_state.balances[5] == 1032 * ETH
    assert post_state.validators[5].effective_balance == 1032 * ETH
    # The source's excess stays for the sweep, which can take it at once
    assert post_state.balances[40] == 1 * ETH
    assert post_state.validators[40].withdrawable_epoch == epoch
    # The slashed source keeps its balance and its withdrawable epoch
    assert post_state.balances[41] == state.balances[41]
    assert post_state.validators[41].withdrawable_epoch == state.validators[41].withdrawable_epoch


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
