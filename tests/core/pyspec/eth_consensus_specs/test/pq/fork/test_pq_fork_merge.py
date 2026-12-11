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
    get_registration_pq_data,
    PQ_FORK_TEST_META_TAGS,
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.utils import with_meta_tags

CAP = 32
ADDRESS = b"\x22" * 20
OTHER_ADDRESS = b"\x44" * 20
ETH = 10**9


def set_compounding_credentials(spec, state, address=ADDRESS):
    for validator in state.validators:
        validator.withdrawal_credentials = (
            spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + address
        )


def set_balance(state, index, eth):
    state.validators[index].effective_balance = eth * ETH
    state.balances[index] = eth * ETH


def register_consolidation(
    spec, state, source, target, pq_data=None, sweep_threshold=0, epoch=None
):
    """
    Register for ``source`` a consolidation entry that names ``target``.
    """
    if pq_data is None:
        pq_data = get_registration_pq_data(xmss_pubkeys[target], get_vrf_root(target))
    if epoch is None:
        epoch = state.finalized_checkpoint.epoch
    state.validator_pq_registrations.append(
        spec.ValidatorPQRegistration(
            validator_index=source,
            target_index=target,
            pq_data=pq_data,
            sweep_threshold=sweep_threshold,
            epoch=epoch,
        )
    )


def run_upgrade(post_spec, state):
    yield "pre", state
    post_state = post_spec.upgrade_to_pq(state.copy())
    yield "post", post_state
    return post_state


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@_with_config_overrides_emit({"CORE_SIZE": CAP}, emitted_fork=PQ)
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_merges_validators_into_target(spec, phases, state):
    set_compounding_credentials(spec, state)
    set_balance(state, 3, 1000)
    set_balance(state, 5, 1500)
    set_balance(state, 9, 700)
    # Not merged, at the old cap
    set_balance(state, 10, 2048)
    source = state.validators[40]
    source.exit_epoch = spec.compute_activation_exit_epoch(spec.get_current_epoch(state))
    source.withdrawable_epoch = source.exit_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    state.pending_consolidations.append(spec.PendingConsolidation(source_index=40, target_index=5))
    state.pending_partial_withdrawals.append(
        spec.PendingPartialWithdrawal(validator_index=9, amount=10 * ETH, withdrawable_epoch=7)
    )
    register_xmss_pubkeys(
        spec, state, [i for i in range(len(state.validators)) if i not in (3, 5, 9, 40)]
    )
    register_xmss_pubkeys(spec, state, [3], sweep_threshold=8192)
    register_consolidation(spec, state, 5, 3, sweep_threshold=8192)
    register_consolidation(spec, state, 9, 3, sweep_threshold=2048)
    total_balance = sum(state.balances)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    epoch = post_state.fork.epoch
    assert sum(post_state.balances) == total_balance
    # 40's pending EIP-7251 consolidation into 5 settles first, then 5 and 9 merge into 3
    assert post_state.balances[3] == 3232 * ETH
    assert post_state.validators[3].effective_balance == 3232 * ETH
    assert post_spec.get_max_effective_balance(post_state.validators[3]) == 8192 * ETH
    credentials = post_state.validators[3].withdrawal_credentials
    assert credentials[1:3] == (8192).to_bytes(2, "little")
    assert credentials[12:] == ADDRESS
    assert 3 in get_core(post_spec, post_state, post_state.fork.epoch)
    assert post_state.validators[3].pubkey == xmss_pubkeys[3]
    assert post_state.validators[3].vrf_root == get_vrf_root(3)
    # 5 and 9 are exited with nothing, hold no key, and never propose or sit in PTC
    for index in (5, 9):
        validator = post_state.validators[index]
        assert post_state.balances[index] == 0
        assert validator.effective_balance == 0
        assert validator.exit_epoch == validator.withdrawable_epoch == epoch
        assert post_state.validators[index].pubkey == post_spec.compute_legacy_xmss_pubkey(
            state.validators[index].pubkey
        )
        assert index not in get_core(post_spec, post_state, post_state.fork.epoch)
        assert not is_outside_core(post_spec, post_state, index, epoch)
        assert index not in post_state.proposer_lookahead
        for ptc in post_state.ptc_window[int(post_spec.SLOTS_PER_EPOCH) :]:
            assert index not in ptc
    pubkeys = [validator.pubkey for validator in post_state.validators]
    assert pubkeys.count(xmss_pubkeys[3]) == 1
    assert len(post_state.pending_consolidations) == 0
    assert post_state.balances[40] == 0
    assert post_state.validators[40].effective_balance == 0
    assert post_state.pending_partial_withdrawals[0].validator_index == 3
    assert post_state.pending_partial_withdrawals[0].amount == 10 * ETH
    # A validator that was not merged keeps the old cap, and so its sweep
    assert post_spec.get_max_effective_balance(post_state.validators[10]) == 2048 * ETH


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

    assert post_state.balances[0] == 12000 * ETH
    assert post_state.validators[0].effective_balance == 8192 * ETH
    assert post_spec.get_max_effective_balance(post_state.validators[0]) == 8192 * ETH
    assert post_state.balances[1] == 0


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_merge_eth1_source(spec, phases, state):
    set_compounding_credentials(spec, state)
    state.validators[7].withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    register_xmss_pubkeys(spec, state, [i for i in range(len(state.validators)) if i != 7])
    register_consolidation(spec, state, 7, 2)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    epoch = post_state.fork.epoch
    assert post_state.balances[2] == 64 * ETH
    assert post_state.validators[2].effective_balance == 64 * ETH
    assert (
        post_state.validators[2].withdrawal_credentials
        == state.validators[2].withdrawal_credentials
    )
    assert (
        post_state.validators[7].withdrawal_credentials
        == state.validators[7].withdrawal_credentials
    )
    assert 2 in get_core(post_spec, post_state, post_state.fork.epoch)
    assert post_state.balances[7] == 0
    assert post_state.validators[7].exit_epoch == epoch
    assert post_state.validators[7].pubkey == post_spec.compute_legacy_xmss_pubkey(
        state.validators[7].pubkey
    )


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_merge_cross_address_drops_partial_withdrawal(spec, phases, state):
    """
    A consolidation across withdrawal addresses merges the balance into the
    target, and drops any pending partial withdrawal on the source so the
    source cannot force a partial withdrawal on the target.
    """
    set_compounding_credentials(spec, state)
    state.validators[3].withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + OTHER_ADDRESS
    )
    set_balance(state, 3, 100)
    set_balance(state, 11, 200)
    state.pending_partial_withdrawals.append(
        spec.PendingPartialWithdrawal(validator_index=11, amount=50 * ETH, withdrawable_epoch=7)
    )
    register_xmss_pubkeys(spec, state, [i for i in range(len(state.validators)) if i != 11])
    register_consolidation(spec, state, 11, 3)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    assert post_state.balances[3] == 300 * ETH
    assert post_state.validators[3].effective_balance == 300 * ETH
    assert post_state.balances[11] == 0
    assert len(post_state.pending_partial_withdrawals) == 0


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_invalid_consolidation_entries_dropped(spec, phases, state):
    set_compounding_credentials(spec, state)
    # 12 names a 0x01 target, 13 names a target that itself consolidates (chain),
    # 14 names mismatched pq_data (stale after target rotated key),
    # 16 is slashed, 17 names a slashed target
    state.validators[4].withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    state.validators[16].slashed = True
    state.validators[6].slashed = True
    sources = [12, 13, 14, 15, 16, 17]
    register_xmss_pubkeys(
        spec, state, [i for i in range(len(state.validators)) if i not in sources]
    )
    register_consolidation(spec, state, 12, 4)
    register_consolidation(spec, state, 15, 5)
    register_consolidation(spec, state, 13, 15)
    register_consolidation(spec, state, 14, 2, pq_data=b"\x99" * 72)
    register_consolidation(spec, state, 16, 2)
    register_consolidation(spec, state, 17, 6)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    epoch = post_state.fork.epoch
    for index in [12, 13, 14, 16, 17]:
        assert post_state.balances[index] == state.balances[index]
        assert post_state.validators[index].pubkey == post_spec.compute_legacy_xmss_pubkey(
            state.validators[index].pubkey
        )
        assert post_state.validators[index].exit_epoch == epoch
    for index in [2, 4, 6]:
        assert post_state.balances[index] == state.balances[index]
    # 15 -> 5 is valid (only one hop is followed)
    assert post_state.balances[15] == 0
    assert post_state.balances[5] == state.balances[5] + state.balances[15]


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
    # Not above the default cap, so the credentials are not rewritten
    assert target.withdrawal_credentials == state.validators[0].withdrawal_credentials
    assert post_spec.get_max_effective_balance(target) == 2048 * ETH


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_sweep_threshold_below_balance_raised(spec, phases, state):
    """
    A sweep threshold below a compounding validator's balance is raised to its
    effective balance (for both standalone validators and consolidation targets)
    so it cannot bypass withdrawal churn.
    """
    set_compounding_credentials(spec, state)
    # Validator 0: standalone 500 ETH asking for threshold 32 -> raised to 500
    set_balance(state, 0, 500)
    # Validator 1: standalone 32 ETH asking for threshold 128 -> kept at 128
    set_balance(state, 1, 32)
    # Validator 2 + 3: merged to 3000 ETH asking for threshold 2048 -> raised to 3000
    set_balance(state, 2, 1000)
    set_balance(state, 3, 2000)
    # Validator 4: 0x01 asking for threshold 8192 -> credentials untouched, cap 32
    state.validators[4].withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    register_xmss_pubkeys(spec, state, [0], sweep_threshold=32)
    register_xmss_pubkeys(spec, state, [1], sweep_threshold=128)
    register_xmss_pubkeys(spec, state, [2], sweep_threshold=2048)
    register_consolidation(spec, state, 3, 2, sweep_threshold=2048)
    register_xmss_pubkeys(spec, state, [4], sweep_threshold=8192)
    register_xmss_pubkeys(spec, state, range(5, len(state.validators)))

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    assert post_spec.get_max_effective_balance(post_state.validators[0]) == 500 * ETH
    assert post_state.validators[0].effective_balance == 500 * ETH
    assert post_spec.get_max_effective_balance(post_state.validators[1]) == 128 * ETH
    assert post_state.validators[1].effective_balance == 32 * ETH
    assert post_spec.get_max_effective_balance(post_state.validators[2]) == 3000 * ETH
    assert post_state.validators[2].effective_balance == 3000 * ETH
    assert (
        post_state.validators[4].withdrawal_credentials
        == state.validators[4].withdrawal_credentials
    )
    assert post_spec.get_max_effective_balance(post_state.validators[4]) == 32 * ETH


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_finalized_registration_filter(spec, phases, state):
    """
    Registrations recorded after ``finalized_checkpoint.epoch`` are ignored at
    the upgrade: unfinalized self-registrations are exited, unfinalized
    consolidations are not applied, and finalized consolidations into an
    unfinalized target are dropped.
    """
    set_compounding_credentials(spec, state)
    finalized = state.finalized_checkpoint.epoch
    unfinalized = finalized + 1
    # 0: unfinalized self-registration; 1: finalized consolidation into 0 -> both dropped
    # 2: finalized self-registration; 3: unfinalized consolidation into 2 -> 2 kept, 3 dropped
    # 4: finalized self-registration; 5: finalized consolidation into 4 -> merged
    register_xmss_pubkeys(spec, state, [0], epoch=unfinalized)
    register_consolidation(spec, state, 1, 0, epoch=finalized)
    register_xmss_pubkeys(spec, state, [2], epoch=finalized)
    register_consolidation(spec, state, 3, 2, epoch=unfinalized)
    register_xmss_pubkeys(spec, state, [4], epoch=finalized)
    register_consolidation(spec, state, 5, 4, epoch=finalized)
    register_xmss_pubkeys(spec, state, range(6, len(state.validators)), epoch=finalized)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    epoch = post_state.fork.epoch
    for index in (0, 1, 3):
        assert post_state.validators[index].exit_epoch == epoch
        assert post_state.balances[index] == state.balances[index]
    assert post_state.validators[2].exit_epoch == post_spec.FAR_FUTURE_EPOCH
    assert post_state.balances[2] == state.balances[2]
    assert post_state.validators[4].exit_epoch == post_spec.FAR_FUTURE_EPOCH
    assert post_state.balances[4] == state.balances[4] + state.balances[5]
    assert post_state.balances[5] == 0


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

    assert post_state.balances[5] == amount
    assert post_state.balances[3] == target_balance
    assert post_spec.is_fully_withdrawable_validator(
        post_state.validators[5], post_state.balances[5], post_spec.get_current_epoch(post_state)
    )


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_unregistered_dirty_credential_bytes_cleared(spec, phases, state):
    """
    Pre-upgrade 0x02 credentials may hold non-zero bytes 1..2; unregistered
    validators have those bytes cleared at the fork so they cannot activate a
    low threshold and bypass UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY.
    """
    set_compounding_credentials(spec, state)
    dirty_creds = spec.Bytes32(
        spec.COMPOUNDING_WITHDRAWAL_PREFIX
        + (64).to_bytes(2, "little")
        + b"\x00" * 9
        + state.validators[0].withdrawal_credentials[12:]
    )
    state.validators[0].withdrawal_credentials = dirty_creds
    state.validators[0].effective_balance = 2048 * ETH
    state.balances[0] = 2048 * ETH
    register_xmss_pubkeys(spec, state, range(1, len(state.validators)))

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    assert post_state.validators[0].withdrawal_credentials[1:3] == b"\x00\x00"
    assert post_spec.get_max_effective_balance(post_state.validators[0]) == 2048 * ETH


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_settles_pending_consolidations_and_skips_slashed(spec, phases, state):
    """
    Unslashed pending EIP-7251 consolidations settle at the fork (moving only
    source_effective_balance and leaving excess on source), raising target's
    effective balance and sweep threshold if needed; slashed sources are skipped.
    """
    set_compounding_credentials(spec, state)
    # 0 -> 2: unslashed with excess balance (1500.5 ETH, EB 1500 ETH); target 2 starts at 1000 ETH
    set_balance(state, 0, 1500)
    state.balances[0] += 500_000_000
    set_balance(state, 2, 1000)
    # 1 -> 3: slashed source, must be skipped
    set_balance(state, 1, 500)
    set_balance(state, 3, 1000)
    state.validators[1].slashed = True
    epoch = spec.get_current_epoch(state)
    for src in (0, 1):
        state.validators[src].exit_epoch = epoch + 10
        state.validators[src].withdrawable_epoch = epoch + 100
    state.pending_consolidations.append(spec.PendingConsolidation(source_index=0, target_index=2))
    state.pending_consolidations.append(spec.PendingConsolidation(source_index=1, target_index=3))
    state.earliest_consolidation_epoch = epoch + 50
    state.consolidation_balance_to_consume = 123

    register_xmss_pubkeys(spec, state, range(2, len(state.validators)))

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    assert len(post_state.pending_consolidations) == 0
    assert post_state.earliest_consolidation_epoch == post_spec.GENESIS_EPOCH
    assert post_state.consolidation_balance_to_consume == 0
    # 0 -> 2 settled: 1500 ETH moved, 0.5 ETH excess stays on 0, 2's threshold raised to 2500 ETH
    assert post_state.balances[0] == 500_000_000
    assert post_state.validators[0].effective_balance == 0
    assert post_state.balances[2] == 2500 * ETH
    assert post_state.validators[2].effective_balance == 2500 * ETH
    assert post_spec.get_max_effective_balance(post_state.validators[2]) == 2500 * ETH
    # 1 -> 3 skipped: slashed source keeps its balance and withdrawable_epoch
    assert post_state.balances[1] == 500 * ETH
    assert post_state.validators[1].withdrawable_epoch == epoch + 100
    assert post_state.balances[3] == 1000 * ETH
