"""
V-early recovery (draft, local) under fork choice: a store started at the
Heze genesis follows signed blocks across the Izar upgrade and the test-only
recovery upgrade. A frozen validator with a small balance registers late, is
restored at the recovery fork, has its queued top-up credited exactly once,
and votes with XMSS, online from its first duty or after missing its first
two epochs. Heads and finality are read from the store.
"""

from eth_consensus_specs.test.context import (
    spec_test,
    with_custom_state,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import next_epoch_with_attestations
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR, MINIMAL
from eth_consensus_specs.test.helpers.keys import get_vrf_root, pubkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.registrations import get_registration_pq_data
from eth_consensus_specs.test.izar.test_v_early import (
    activation_threshold,
    FORK_EPOCH,
    v_early_balances,
)
from eth_consensus_specs.test.izar.test_v_early_fork_choice import setup_v_early_store
from eth_consensus_specs.test.izar.test_v_early_recovery import (
    RECOVERY_EPOCH,
    RECOVERY_FORK_VERSION,
    upgrade_to_recovery,
    xmss_pubkey,
)

LATE = 1
ADDRESS = b"\x5a" * 20
REQUEST_SLOT_OFFSET = 3  # the block at F * SLOTS_PER_EPOCH + 3 carries the requests
EPOCHS_AFTER_RECOVERY = 5


def enable_recovery(spec, credentials, top_up, credits):
    """
    Give ``spec`` (Izar with dispatch from Heze) the test-only recovery fork at
    ``RECOVERY_EPOCH``, and deliver the late validator's registration and
    BLS-named top-up in one block, standing in for its parent payload's
    execution requests. ``credits`` records every balance change of the late
    validator inside ``process_pending_deposits``, by state slot.
    """
    recovery_slot = spec.compute_start_slot_at_epoch(RECOVERY_EPOCH)
    request_slot = spec.compute_start_slot_at_epoch(FORK_EPOCH) + REQUEST_SLOT_OFFSET
    process_slots = spec.process_slots
    process_block = spec.process_block
    process_pending_deposits = spec.process_pending_deposits

    def is_recovered(state):
        return bytes(state.fork.current_version) == RECOVERY_FORK_VERSION

    def recovery_process_slots(state, slot):
        if not is_recovered(state) and state.slot < recovery_slot <= slot:
            if state.slot < recovery_slot:
                process_slots(state, recovery_slot)
            upgrade_to_recovery(spec, state)
        if state.slot < slot:
            process_slots(state, slot)

    def recovery_process_block(state, block):
        process_block(state, block)
        if block.slot != request_slot:
            return
        spec.process_validator_pq_registration_request(
            state,
            spec.ValidatorPQRegistrationRequest(
                source_address=ADDRESS,
                validator_pubkey=pubkeys[LATE],
                pq_data=get_registration_pq_data(xmss_pubkeys[LATE], get_vrf_root(LATE)),
                sweep_threshold=0,
            ),
        )
        spec.process_deposit_request(
            state,
            spec.DepositRequest(
                pubkey=pubkeys[LATE],
                withdrawal_credentials=credentials,
                amount=top_up,
                signature=spec.Bytes96(),
                index=0,
            ),
        )

    def recovery_process_pending_deposits(state):
        before = int(state.balances[LATE])
        process_pending_deposits(state)
        if int(state.balances[LATE]) != before:
            credits.setdefault(int(state.slot), set()).add(int(state.balances[LATE]) - before)

    def process_epoch(state):
        spec.process_justification_and_finalization(state)
        spec.process_inactivity_updates(state)
        spec.process_rewards_and_penalties(state)
        spec.process_registry_updates(state)
        spec.process_slashings(state)
        # [New in recovery] deposits are processed again after the recovery fork
        if is_recovered(state):
            recovery_process_pending_deposits(state)
        spec.process_pending_consolidations(state)
        spec.process_builder_pending_payments(state)
        spec.process_effective_balance_updates(state)
        spec.process_slashings_reset(state)
        spec.process_randao_mixes_reset(state)
        spec.process_historical_summaries_update(state)
        spec.process_participation_flag_updates(state)
        spec.process_proposer_lookahead(state)
        spec.process_ptc_window(state)
        spec.process_preregistration_expiry(state)

    spec.process_slots = recovery_process_slots
    spec.process_block = recovery_process_block
    spec.process_epoch = process_epoch


def run(spec, phases, state, offline_epochs):
    credentials = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    state.validators[LATE].withdrawal_credentials = credentials
    # A small returning balance: one validator of 32 ETH beside 16 live ones
    state.balances[LATE] = spec.MIN_ACTIVATION_BALANCE
    state.validators[LATE].effective_balance = spec.MIN_ACTIVATION_BALANCE
    izar_spec, store, _, live = setup_v_early_store(spec, phases, state)
    top_up = izar_spec.EFFECTIVE_BALANCE_INCREMENT
    credits = {}
    enable_recovery(izar_spec, credentials, top_up, credits)

    def participation(slot, index, committee):
        # Offline for its first ``offline_epochs`` epochs after the recovery fork
        epoch = izar_spec.compute_epoch_at_slot(slot)
        if RECOVERY_EPOCH <= epoch < RECOVERY_EPOCH + offline_epochs:
            return set(committee) - {LATE}
        return set(committee)

    chain = state.copy()
    izar_spec.process_slots(chain, izar_spec.compute_start_slot_at_epoch(FORK_EPOCH))
    heads, record = [], {}
    end = RECOVERY_EPOCH + EPOCHS_AFTER_RECOVERY
    while izar_spec.get_current_epoch(chain) < end:
        epoch = izar_spec.get_current_epoch(chain)
        _, blocks, chain = next_epoch_with_attestations(
            izar_spec,
            chain,
            fill_cur_epoch=True,
            fill_prev_epoch=epoch > FORK_EPOCH,
            participation_fn=participation,
        )
        for signed_block in blocks:
            slot_time = izar_spec.compute_time_at_slot_ms(store.genesis_time_ms, signed_block.message.slot)
            izar_spec.on_tick(store, slot_time)
            izar_spec.on_block(store, signed_block)
            for attestation in signed_block.message.body.attestations:
                izar_spec.on_attestation(store, attestation, is_from_block=True)
        head = izar_spec.get_head(store).root
        heads.append(head == blocks[-1].message.hash_tree_root())
        assert store.block_states[head].hash_tree_root() == chain.hash_tree_root()
        record[izar_spec.get_current_epoch(chain)] = {
            "balance": int(chain.balances[LATE]),
            "target": izar_spec.has_flag(
                chain.previous_epoch_participation[LATE], izar_spec.TIMELY_TARGET_FLAG_INDEX
            ),
            "store_finalized": int(store.finalized_checkpoint.epoch),
            "state_finalized": int(chain.finalized_checkpoint.epoch),
        }
    return izar_spec, store, chain, live, heads, record, credits, top_up


def check(izar_spec, store, chain, live, heads, record, credits, top_up, offline_epochs):
    # Every epoch's last block is the store's head, the chain's own state
    assert all(heads)
    # Restored under its XMSS key, frozen until then
    assert xmss_pubkey(izar_spec, chain.validators[LATE]) == xmss_pubkeys[LATE]
    assert chain.validators[LATE].activation_epoch == RECOVERY_EPOCH
    assert izar_spec.is_frozen_validator(chain.validators[LATE]) is False
    # It cannot finalize alone: its stake is under a third of the active stake
    active = izar_spec.get_active_validator_indices(chain, izar_spec.get_current_epoch(chain))
    total = sum(int(chain.validators[i].effective_balance) for i in active)
    assert 3 * int(chain.validators[LATE].effective_balance) < total
    # The top-up is credited exactly once, in one epoch transition. The store and
    # the chain replay the same state transitions, so each records the same slot.
    assert len(credits) == 1
    ((credit_slot, amounts),) = credits.items()
    assert amounts == {int(top_up)}
    # the first epoch transition after the recovery fork, at the last slot of its epoch
    assert credit_slot == izar_spec.compute_start_slot_at_epoch(RECOVERY_EPOCH + 1) - 1
    assert len(chain.pending_deposits) == 0
    # Votes in the epochs it is online, none while offline
    for epoch, r in record.items():
        duty = epoch - 1  # the epoch whose participation ``target`` reports
        if duty < RECOVERY_EPOCH:
            assert not r["target"], epoch
        elif duty < RECOVERY_EPOCH + offline_epochs:
            assert not r["target"], epoch
        else:
            assert r["target"], epoch
    # Store finality passes the recovery epoch and matches the chain's state
    last = record[max(record)]
    assert last["store_finalized"] >= RECOVERY_EPOCH + 1
    assert last["store_finalized"] == last["state_finalized"]
    for epoch, r in record.items():
        assert r["store_finalized"] == r["state_finalized"], epoch
    return record


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=v_early_balances, threshold_fn=activation_threshold)
@spec_test
def test_small_return_online_and_offline(spec, phases, state):
    online = run(spec, phases, state.copy(), offline_epochs=0)
    record_online = check(*online, offline_epochs=0)
    offline = run(spec, phases, state.copy(), offline_epochs=2)
    record_offline = check(*offline, offline_epochs=2)
    # Same finality either way, since the returning stake is small
    assert [r["store_finalized"] for r in record_online.values()] == [
        r["store_finalized"] for r in record_offline.values()
    ]
    # Missing its first duties costs the returning validator, not the chain
    end = max(record_online)
    assert record_offline[end]["balance"] < record_online[end]["balance"]
