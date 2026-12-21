from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys

ATTACKER = b"\x66" * 20
VICTIM = b"\x77" * 20


def creds(address, prefix=b"\x02"):
    return prefix + b"\x00" * 11 + address


def pend(spec, state, key_index, credentials, amount):
    state.pending_deposits.append(
        spec.PendingDeposit(
            pubkey=spec.XMSS_DEPOSIT_PREFIX + xmss_pubkeys[key_index],
            withdrawal_credentials=credentials,
            amount=amount,
            signature=get_vrf_root(key_index) + b"\x00" * 56,
            slot=spec.GENESIS_SLOT,
        )
    )


@with_phases([PQ])
@spec_state_test
def test_front_run_deposit_is_refunded(spec, state):
    index = len(state.validators)
    pend(spec, state, index, creds(ATTACKER), spec.Gwei(10**9))
    pend(spec, state, index, creds(VICTIM), spec.MIN_ACTIVATION_BALANCE)
    yield from run_epoch_processing_with(spec, state, "process_pending_deposits")
    assert state.balances[index] == 10**9, "the victim's deposit topped up the attacker"
    refund = state.validators[index + 1]
    assert refund.execution_address == VICTIM
    assert refund.exit_epoch == spec.get_current_epoch(state)
    assert state.balances[index + 1] == spec.MIN_ACTIVATION_BALANCE
    # The sweep pays the victim once the refund is withdrawable
    state.slot = spec.compute_start_slot_at_epoch(refund.withdrawable_epoch)
    state.next_withdrawal_validator_index = spec.ValidatorIndex(index + 1)
    withdrawals = spec.get_expected_withdrawals(state).withdrawals
    assert [
        (bytes(w.address), w.amount) for w in withdrawals if w.validator_index == index + 1
    ] == [(VICTIM, spec.MIN_ACTIVATION_BALANCE)]


@with_phases([PQ])
@spec_state_test
def test_top_ups_without_or_with_the_same_address_are_credited(spec, state):
    index = 0
    validator = state.validators[index]
    before = state.balances[index]
    for credentials in (creds(b"\x00" * 20, b"\x00"), creds(validator.execution_address)):
        state.pending_deposits.append(
            spec.PendingDeposit(
                pubkey=spec.XMSS_DEPOSIT_PREFIX + validator.pubkey,
                withdrawal_credentials=credentials,
                amount=spec.Gwei(10**9),
                signature=b"\x00" * 96,
                slot=spec.GENESIS_SLOT,
            )
        )
    count = len(state.validators)
    yield from run_epoch_processing_with(spec, state, "process_pending_deposits")
    assert len(state.validators) == count
    assert state.balances[index] == before + 2 * 10**9


@with_phases([PQ])
@spec_state_test
def test_front_run_builder_deposit_is_refunded(spec, state):
    key = xmss_pubkeys[len(state.validators) + 5]
    for address, amount in ((ATTACKER, 10**9), (VICTIM, 50 * 10**9)):
        spec.process_builder_deposit_request(
            state,
            spec.BuilderDepositRequest(
                pubkey=spec.XMSS_DEPOSIT_PREFIX + key,
                withdrawal_credentials=b"\xb0" + b"\x00" * 11 + address
                if not hasattr(spec, "BUILDER_WITHDRAWAL_PREFIX")
                else bytes(spec.BUILDER_WITHDRAWAL_PREFIX) + b"\x00" * 11 + address,
                amount=amount,
                signature=b"\x00" * 96,
            ),
        )
    held = {bytes(b.execution_address): b for b in state.builders}
    assert held[ATTACKER].balance == 10**9
    assert held[VICTIM].balance == 50 * 10**9
    assert held[VICTIM].withdrawable_epoch != spec.FAR_FUTURE_EPOCH
    yield "post", state
