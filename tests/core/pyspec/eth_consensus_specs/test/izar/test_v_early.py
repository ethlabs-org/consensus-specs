"""
V-early (minimal Izar): a minority of registered validators crosses the Izar
upgrade with XMSS keys, every other validator is frozen, and the chain
justifies and finalizes on XMSS votes alone.
"""

from eth_consensus_specs.test.context import (
    expect_assertion_error,
    get_copy_of_spec,
    spec_test,
    spec_with_config_overrides,
    with_custom_state,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import (
    get_valid_attestation,
    next_epoch_with_attestations,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR, MINIMAL
from eth_consensus_specs.test.helpers.pq.registrations import register_xmss_pubkeys
from eth_consensus_specs.test.helpers.state import (
    next_slot,
    state_transition_and_sign_block,
)

FORK_EPOCH = 2


def v_early_balances(spec):
    """
    64 validators: the even ones hold 32 ETH and register, the odd ones hold
    1,024 ETH and do not, so the registered stake is 1,024 / 33,792 = 3.03%.
    """
    return [
        spec.MIN_ACTIVATION_BALANCE if i % 2 == 0 else 32 * spec.MIN_ACTIVATION_BALANCE
        for i in range(2 * spec.SLOTS_PER_EPOCH * 2)
    ]


def activation_threshold(spec):
    return spec.MIN_ACTIVATION_BALANCE


def get_izar_spec(phases, **overrides):
    config = {"IZAR_FORK_EPOCH": FORK_EPOCH, **overrides}
    izar_spec, _ = spec_with_config_overrides(get_copy_of_spec(phases[IZAR]), config)
    return izar_spec


def upgrade(spec, izar_spec, state):
    """
    Move ``state`` to the first slot of ``FORK_EPOCH`` under Heze and upgrade it.
    """
    spec.process_slots(state, spec.compute_start_slot_at_epoch(FORK_EPOCH))
    return izar_spec.upgrade_to_izar(state)


def assert_duties_live(izar_spec, state, live):
    """
    Check that the committees, proposers and payload timeliness committees of
    the current and next epochs draw only on live validators.
    """
    epoch = izar_spec.get_current_epoch(state)
    for duty_epoch in (epoch, epoch + 1):
        assert set(izar_spec.get_active_validator_indices(state, duty_epoch)) <= live
    assert set(state.proposer_lookahead) <= live
    for offset in range(izar_spec.SLOTS_PER_EPOCH, len(state.ptc_window)):
        assert set(state.ptc_window[offset]) <= live


def run_epoch(izar_spec, state, proposers):
    """
    Advance one epoch with a full block and full XMSS attestations in every
    slot, recording the proposers. Votes of the epoch before the upgrade are
    not included, as its committees hold frozen validators.
    """
    fill_prev_epoch = izar_spec.get_previous_epoch(state) >= FORK_EPOCH
    _, signed_blocks, state = next_epoch_with_attestations(
        izar_spec, state, True, fill_prev_epoch
    )
    proposers.update(signed_block.message.proposer_index for signed_block in signed_blocks)
    return state


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=v_early_balances, threshold_fn=activation_threshold)
@spec_test
def test_minority_crosses_and_finalizes(spec, phases, state):
    izar_spec = get_izar_spec(phases)
    registered = range(0, len(state.validators), 2)
    register_xmss_pubkeys(spec, state, registered)
    total = sum(v.effective_balance for v in state.validators)
    live_stake = sum(state.validators[i].effective_balance for i in registered)
    assert live_stake * 100 // total == 3

    state = upgrade(spec, izar_spec, state)
    upgraded_balances = list(state.balances)
    live = set(registered)
    frozen = set(range(len(state.validators))) - live
    for index in frozen:
        validator = state.validators[index]
        assert izar_spec.is_frozen_validator(validator)
        assert validator.exit_epoch == FORK_EPOCH
        assert validator.withdrawable_epoch == izar_spec.FAR_FUTURE_EPOCH
    for index in live:
        assert not izar_spec.is_frozen_validator(state.validators[index])
    assert_duties_live(izar_spec, state, live)

    proposers = set()
    # Epoch F
    state = run_epoch(izar_spec, state, proposers)
    assert_duties_live(izar_spec, state, live)
    assert state.current_justified_checkpoint.epoch == FORK_EPOCH
    # Epoch F + 1: F and F + 1 are justified and F is finalized
    state = run_epoch(izar_spec, state, proposers)
    assert_duties_live(izar_spec, state, live)
    assert state.current_justified_checkpoint.epoch == FORK_EPOCH + 1
    assert state.finalized_checkpoint.epoch == FORK_EPOCH
    # Epoch F + 2
    state = run_epoch(izar_spec, state, proposers)
    assert state.finalized_checkpoint.epoch == FORK_EPOCH + 1
    assert proposers <= live
    for index in frozen:
        assert state.balances[index] == upgraded_balances[index]
        assert state.inactivity_scores[index] == 0
