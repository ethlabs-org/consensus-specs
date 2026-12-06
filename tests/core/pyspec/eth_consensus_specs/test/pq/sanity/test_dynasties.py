from itertools import pairwise

from eth_consensus_specs.test.context import (
    never_bls,
    spec_configured_state_test,
    spec_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import (
    get_valid_attestations_at_slot,
    merge_committee_attestations,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.seats import get_dynasty_seats
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block

SLOW_MAINNET = "seat draws are slow with the mainnet seat count"


def build_block_with_attestations(spec, state, participation_fn):
    """
    Build the next block with the attestations ``state_transition_with_full_block``
    would include, leaving out a slot whose committees all stay offline.
    """
    block = build_empty_block_for_next_slot(spec, state)
    delay = spec.MIN_ATTESTATION_INCLUSION_DELAY_PQ
    slots = []
    if state.slot >= delay:
        slot = state.slot - delay + 1
        if slot >= spec.compute_start_slot_at_epoch(spec.get_current_epoch(state)):
            slots.append(slot)
    if state.slot >= spec.SLOTS_PER_EPOCH:
        slots.append(state.slot - spec.SLOTS_PER_EPOCH + 1)
    for slot in slots:
        attestations = get_valid_attestations_at_slot(
            state, spec, slot, participation_fn=participation_fn
        )
        if attestations:
            block.body.attestations.append(merge_committee_attestations(spec, attestations))
    return block


def run_epochs(spec, state, epochs, participation_fn=None):
    """
    Run ``epochs`` epochs of blocks carrying attestations, and record the
    dynasty, its start and the finalized epoch after each.
    """
    history = []
    blocks = []
    for _ in range(epochs):
        for _ in range(spec.SLOTS_PER_EPOCH):
            block = build_block_with_attestations(spec, state, participation_fn)
            blocks.append(state_transition_and_sign_block(spec, state, block))
        history.append(
            (
                spec.get_current_epoch(state),
                int(state.dynasty),
                int(state.dynasty_start_epoch),
                int(state.finalized_checkpoint.epoch),
            )
        )
        # After every epoch transition no dynasty is ready, since entering one
        # moves its start past the finalized checkpoint
        assert state.dynasty_start_epoch > state.finalized_checkpoint.epoch
    return history, blocks


def get_entry_epochs(history):
    """
    Return the epochs whose transitions entered a dynasty.
    """
    return [later[0] - 1 for earlier, later in pairwise(history) if later[1] != earlier[1]]


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
@never_bls
def test_dynasty_follows_finality(spec, state):
    """
    With full participation, a new dynasty is entered once finality reaches the
    start of the current one. A dynasty starts ``1 + MAX_SEED_LOOKAHEAD`` epochs
    after it is entered and is finalized one epoch after that, so dynasties are
    entered every ``2 + MAX_SEED_LOOKAHEAD`` epochs.
    """
    yield "pre", state
    history, blocks = run_epochs(spec, state, 20)
    yield "blocks", blocks
    yield "post", state

    entered_at = get_entry_epochs(history)
    assert len(entered_at) >= 2
    gaps = [later - earlier for earlier, later in pairwise(entered_at)]
    assert all(gap == 2 + spec.MAX_SEED_LOOKAHEAD for gap in gaps)
    assert state.finalized_checkpoint.epoch + 2 >= spec.get_current_epoch(state)


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
@never_bls
def test_no_dynasty_in_stall(spec, state):
    """
    Without finality no dynasty is entered, however long the stall lasts.
    """
    run_epochs(spec, state, 8)
    dynasty = state.dynasty
    start_epoch = state.dynasty_start_epoch
    yield "pre", state

    blocks = []
    for _ in range(3 * spec.SLOTS_PER_EPOCH * 4):
        block = build_empty_block_for_next_slot(spec, state)
        blocks.append(state_transition_and_sign_block(spec, state, block))

    yield "blocks", blocks
    yield "post", state
    assert spec.is_in_inactivity_leak(state)
    assert state.dynasty == dynasty
    assert state.dynasty_start_epoch == start_epoch


def get_offline_set(spec, state, share_numerator, share_denominator):
    """
    Return validators, by index, that hold more than the given share of seats in
    every stored seat list.
    """
    lists = [
        get_dynasty_seats(spec, state, dynasty) for dynasty in range(spec.DYNASTY_SEATS_LENGTH)
    ]
    offline = set()
    for index in range(len(state.validators)):
        shares_met = all(
            sum(1 for holder in seats if holder in offline) * share_denominator
            > len(seats) * share_numerator
            for seats in lists
        )
        if shares_met:
            break
        offline.add(index)
    return offline


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_configured_state_test({"SEAT_INACTIVITY_SCORE_CAP": 48})
@never_bls
def test_stall_heals_through_seat_discount(spec, state):
    """
    Holders of more than 40% of the seats go offline, so justification stops
    and no dynasty is entered. In the leak their inactivity scores grow by
    ``INACTIVITY_SCORE_BIAS`` each epoch and their seats lose weight, until the
    online seats hold two thirds again and finality resumes. A small
    ``SEAT_INACTIVITY_SCORE_CAP`` makes this take tens of epochs instead of
    thousands. A validator that holds no seat keeps its score.
    """
    # Enter the first dynasty and let it take effect, so the stall is measured
    # in settled seats
    run_epochs(spec, state, 7)
    offline = get_offline_set(spec, state, 2, 5)

    def participation_fn(slot, index, committee):
        return {member for member in committee if member not in offline}

    unseated = [
        index
        for index in spec.get_active_validator_indices(state, spec.get_current_epoch(state))
        if all(
            index not in get_dynasty_seats(spec, state, dynasty)
            for dynasty in range(spec.DYNASTY_SEATS_LENGTH)
        )
    ]
    # One validator without a seat goes offline too, and has no duty to miss
    unseated_offline = unseated[-1]
    offline.add(unseated_offline)
    finalized_before = state.finalized_checkpoint.epoch
    dynasty_before = state.dynasty
    yield "pre", state

    history = []
    blocks = []
    max_offline_score = 0
    for _ in range(30):
        epoch_history, epoch_blocks = run_epochs(spec, state, 1, participation_fn)
        history += epoch_history
        blocks += epoch_blocks
        max_offline_score = max(
            [max_offline_score]
            + [
                int(state.inactivity_scores[index])
                for index in offline
                if index != unseated_offline
            ]
        )

    yield "blocks", blocks
    yield "post", state
    stalled = [entry for entry in history if entry[3] == finalized_before]
    assert len(stalled) > spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY
    # Finality came back and a dynasty followed it
    assert state.finalized_checkpoint.epoch > finalized_before + 4
    assert state.dynasty > dynasty_before
    # More than 40% of the seats were offline, so they had to lose more than a
    # quarter of their weight, which takes a score of half the cap
    assert max_offline_score >= spec.config.SEAT_INACTIVITY_SCORE_CAP // 2
    if all(
        unseated_offline not in get_dynasty_seats(spec, state, dynasty)
        for dynasty in range(spec.DYNASTY_SEATS_LENGTH)
    ):
        assert state.inactivity_scores[unseated_offline] == 0


@with_phases([PQ])
@with_presets([MINIMAL], reason=SLOW_MAINNET)
@spec_state_test
@never_bls
def test_stall_without_discount_never_heals(spec, state):
    """
    Control for ``test_stall_heals_through_seat_discount``: with the discount at
    its default cap the same outage keeps finality stalled over the same span,
    since seats lose weight only after thousands of epochs.
    """
    run_epochs(spec, state, 7)
    offline = get_offline_set(spec, state, 2, 5)

    def participation_fn(slot, index, committee):
        return {member for member in committee if member not in offline}

    finalized_before = state.finalized_checkpoint.epoch
    dynasty_before = state.dynasty
    yield "pre", state
    _, blocks = run_epochs(spec, state, 30, participation_fn)
    yield "blocks", blocks
    yield "post", state
    assert state.finalized_checkpoint.epoch == finalized_before
    assert state.dynasty == dynasty_before
