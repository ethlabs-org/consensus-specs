from eth_consensus_specs.test.context import (
    fork_epochs_at_genesis,
    MINIMAL,
    never_bls,
    only_generator,
    spec_configured_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.fast_confirmation import FCRTest
from eth_consensus_specs.test.helpers.fork_choice import is_ancestor
from eth_consensus_specs.test.helpers.pq.attesting_set import NO_CHURN

# The minimal preset's 64 validators of 32 ETH each, 48 of them in the core and
# the other 16 in the orbit. No entry churn, so the core does not rotate.
CORE_SIZE = 48
CORE_CONFIG = {**fork_epochs_at_genesis(PQ), **NO_CHURN, "CORE_SIZE": CORE_SIZE}

# Core validators of the epoch's past committees that do not vote for the
# current target, with every effective balance at 32 ETH: the honest support
# is then 3/4 of the core's stake less their stake, so 4 of 48 leave exactly
# 2/3 of the core's stake, and 20 of 48 exactly 1/3.
TWO_THIRDS_MISSING = CORE_SIZE // 12
ONE_THIRD_MISSING = 5 * CORE_SIZE // 12


def get_core(spec, store):
    return spec.get_fork_choice_indices(spec.get_pulled_up_head_state(store))


def get_committee_core(spec, store, slot, core):
    return sorted(spec.get_slot_committee(store, slot) & core)


def check_core_estimate(spec, store, missing):
    """
    Check the honest FFG support of the current target against the core's
    stake, independently of the spec's arithmetic: every core validator of a
    past committee except ``missing`` voted for it, so the support is 3/4 of
    the core's stake less the stake of ``missing``. Check that the active
    stake, which also counts the orbit, is larger, so that a reading with it
    as the denominator gives another answer. Return the support.
    """
    balance_source = spec.get_pulled_up_head_state(store)
    core_total = spec.get_total_core_balance(balance_source)
    active_total = spec.get_total_active_balance(balance_source)
    assert len(spec.get_fork_choice_indices(balance_source)) == CORE_SIZE
    assert active_total > core_total
    missing_weight = sum(balance_source.validators[index].effective_balance for index in missing)
    support = spec.compute_honest_ffg_support_for_current_target(store)
    assert 4 * support == 3 * core_total - 4 * missing_weight
    return support, core_total, active_total


def run_current_target_case(spec, state, missing_count):
    """
    Drive ``will_current_target_be_justified`` to the core's two-thirds line,
    with ``missing_count`` core validators of the epoch's past committees not
    voting for the current target. Return whether it is met.
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)
    S = spec.SLOTS_PER_EPOCH

    # Through epoch 0 with full participation, to epoch 1, slot 0
    fcr.run_slots_with_blocks_and_fast_confirmation(S, participation_rate=100)
    confirmed_epoch_0_last_slot = fcr_store.confirmed_root
    assert spec.get_block_epoch(store, confirmed_epoch_0_last_slot) == 0
    core = get_core(spec, store)

    # Slots 0 to 3 of epoch 1: the first core validators of the committees
    # hold back, so that the target is not yet estimated to be justified
    held_back = []
    for i in range(4):
        slot = fcr.current_slot()
        root = fcr.add_and_apply_block(graffiti="chkp" if i == 0 else None)
        if i == 0:
            chkp_root = root
        committee = spec.get_slot_committee(store, slot)
        withheld = get_committee_core(spec, store, slot, core)[
            : max(0, TWO_THIRDS_MISSING + 2 - len(held_back))
        ]
        held_back += [(slot, root, index) for index in withheld]
        fcr.attest(block_root=root, slot=slot, attester_indices=committee - set(withheld))
        fcr.next_slot()
        fcr.run_fast_confirmation()
        assert fcr_store.confirmed_root == confirmed_epoch_0_last_slot
    assert len(held_back) == TWO_THIRDS_MISSING + 2

    # Slot 4: full participation, and the held-back validators vote late but
    # for ``missing_count`` of them
    slot = fcr.current_slot()
    root = fcr.add_and_apply_block()
    fcr.attest(block_root=root, slot=slot)
    for vote_slot, vote_root, index in held_back[missing_count:]:
        fcr.attest(block_root=vote_root, slot=vote_slot, attester_indices={index})

    # To slot 5
    fcr.next_slot()

    missing = [index for _, _, index in held_back[:missing_count]]
    support, core_total, active_total = check_core_estimate(spec, store, missing)

    # Every other condition to confirm the checkpoint block holds
    assert spec.is_one_confirmed(store, spec.get_current_balance_source(fcr_store), chkp_root)
    assert store.unrealized_justifications[
        spec.get_head(store).root
    ].epoch + 1 >= spec.get_current_store_epoch(store)

    is_justified = spec.will_current_target_be_justified(store)
    assert is_justified == (3 * support >= 2 * core_total)
    # Against the active stake the support is short
    assert 3 * support < 2 * active_total

    fcr.run_fast_confirmation()
    if is_justified:
        assert spec.get_block_epoch(store, fcr_store.confirmed_root) == 1
        assert is_ancestor(spec, store, fcr_store.confirmed_root, chkp_root)
    else:
        assert fcr_store.confirmed_root == confirmed_epoch_0_last_slot

    return is_justified, fcr


def run_no_conflicting_checkpoint_case(spec, state, target_vote_count):
    """
    Drive ``will_no_conflicting_checkpoint_be_justified`` to the core's
    one-third line: ``target_vote_count`` core validators of the epoch's
    committees vote for the last block of the previous epoch, whose checkpoint
    in this epoch is not the current target, and the rest for the checkpoint
    block. Return whether no conflicting checkpoint can be justified.
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)
    S = spec.SLOTS_PER_EPOCH

    # Up to epoch 1, last slot
    fcr.run_slots_with_blocks_and_fast_confirmation(2 * S - 1, participation_rate=100)
    confirmed_epoch_1_before_target = fcr_store.confirmed_root

    # Epoch 1, last slot: its committee votes but for one core validator,
    # enough to pass reconfirmation, not to confirm "target"
    slot = fcr.current_slot()
    target_root = fcr.add_and_apply_block(graffiti="target")
    committee = spec.get_slot_committee(store, slot)
    withheld = set(get_committee_core(spec, store, slot, get_core(spec, store))[:1])
    fcr.attest(block_root=target_root, slot=slot, attester_indices=committee - withheld)
    fcr.next_slot()
    fcr.run_fast_confirmation()

    # Epoch 2, slot 0, with no votes, so that "target" is not confirmed
    chkp_root = fcr.next_slot_with_block_and_fast_confirmation(
        participation_rate=0, graffiti="chkp"
    )

    # To epoch 2, slot 4
    for _ in range(3):
        fcr.next_slot()
        fcr.run_fast_confirmation()
    assert fcr_store.confirmed_root == confirmed_epoch_1_before_target

    # The committees of slots 0 to 4 vote: the first ``target_vote_count`` core
    # validators for "target", everyone else for "chkp"
    core = get_core(spec, store)
    start_slot = spec.compute_start_slot_at_epoch(fcr.current_epoch())
    to_target = []
    for slot in range(start_slot, fcr.current_slot() + 1):
        slot = spec.Slot(slot)
        committee = spec.get_slot_committee(store, slot)
        votes = get_committee_core(spec, store, slot, core)[: target_vote_count - len(to_target)]
        to_target += votes
        if votes:
            fcr.attest(block_root=target_root, slot=slot, attester_indices=set(votes))
        if committee - set(votes):
            fcr.attest(block_root=chkp_root, slot=slot, attester_indices=committee - set(votes))
    assert len(to_target) == target_vote_count

    # To epoch 2, slot 5
    fcr.next_slot()

    support, core_total, active_total = check_core_estimate(spec, store, to_target)

    # Every other condition to confirm "target" holds
    assert spec.get_current_target(store) != store.unrealized_justified_checkpoint
    assert spec.is_one_confirmed(store, spec.get_current_balance_source(fcr_store), target_root)
    assert spec.get_voting_source(
        store, fcr_store.previous_slot_head
    ).epoch + 2 >= spec.get_current_store_epoch(store)
    assert store.unrealized_justifications[
        spec.get_head(store).root
    ].epoch + 1 >= spec.get_current_store_epoch(store)
    assert is_ancestor(spec, store, fcr_store.previous_slot_head, target_root)

    no_conflict = spec.will_no_conflicting_checkpoint_be_justified(store)
    assert no_conflict == (3 * support > core_total)
    # Against the active stake the support is short
    assert 3 * support <= active_total

    fcr.run_fast_confirmation()
    if no_conflict:
        assert fcr_store.confirmed_root == target_root
    else:
        assert fcr_store.confirmed_root == confirmed_epoch_1_before_target

    return no_conflict, fcr


"""
Test will_current_target_be_justified against the core's stake
"""


@only_generator("too slow")
@with_phases([PQ])
@with_presets([MINIMAL], reason="too slow")
@spec_configured_state_test(CORE_CONFIG)
@never_bls
def test_will_current_target_be_justified_passes_at_two_thirds_of_core(spec, state):
    """
    With 48 of 64 validators in the core, 44 core validators of the epoch's
    past committees vote for the current target and 4 do not. The honest
    support is then 3/4 of the core's 1,536 ETH less 128 ETH, 1,024 ETH,
    exactly 2/3 of the core's stake but short of 2/3 of the 2,048 ETH of
    active stake, which also counts the orbit. The target is estimated to be
    justified, and the checkpoint block is confirmed.
    """
    is_justified, fcr = run_current_target_case(spec, state, TWO_THIRDS_MISSING)
    assert is_justified
    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_phases([PQ])
@with_presets([MINIMAL], reason="too slow")
@spec_configured_state_test(CORE_CONFIG)
@never_bls
def test_will_current_target_be_justified_fails_one_vote_short_of_two_thirds_of_core(spec, state):
    """
    As the passing case, with one more core validator, 5 of 48, not voting for
    the current target: the honest support is 992 ETH, one vote short of 2/3
    of the core's 1,536 ETH. The target is not estimated to be justified, and
    the checkpoint block stays unconfirmed. Estimating the remaining honest
    weight from the 2,048 ETH of active stake would give 1,376 ETH, over 2/3
    of either total.
    """
    is_justified, fcr = run_current_target_case(spec, state, TWO_THIRDS_MISSING + 1)
    assert not is_justified
    yield from fcr.get_test_artefacts()


"""
Test will_no_conflicting_checkpoint_be_justified against the core's stake
"""


@only_generator("too slow")
@with_phases([PQ])
@with_presets([MINIMAL], reason="too slow")
@spec_configured_state_test(CORE_CONFIG)
@never_bls
def test_will_no_conflicting_checkpoint_be_justified_fails_at_one_third_of_core(spec, state):
    """
    With 48 of 64 validators in the core, 20 core validators of the epoch's
    past committees vote for a block whose checkpoint is not the current
    target, and the rest for the target. The honest support is then 3/4 of
    the core's 1,536 ETH less 640 ETH, 512 ETH, exactly 1/3 of the core's
    stake, which is not more than 1/3: a conflicting checkpoint is not ruled
    out, and "target" stays unconfirmed. Estimating the remaining honest weight
    from the 2,048 ETH of active stake would give 896 ETH, over 1/3 of either
    total.
    """
    no_conflict, fcr = run_no_conflicting_checkpoint_case(spec, state, ONE_THIRD_MISSING)
    assert not no_conflict
    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_phases([PQ])
@with_presets([MINIMAL], reason="too slow")
@spec_configured_state_test(CORE_CONFIG)
@never_bls
def test_will_no_conflicting_checkpoint_be_justified_passes_one_vote_over_one_third_of_core(
    spec, state
):
    """
    As the failing case, with one fewer core validator, 19 of 48, voting away
    from the current target: the honest support is 544 ETH, one vote over 1/3
    of the core's 1,536 ETH but not over 1/3 of the 2,048 ETH of active stake.
    No conflicting checkpoint can be justified, and "target" is confirmed.
    """
    no_conflict, fcr = run_no_conflicting_checkpoint_case(spec, state, ONE_THIRD_MISSING - 1)
    assert no_conflict
    yield from fcr.get_test_artefacts()


"""
Test the FFG estimates with a balance source whose core is empty
"""


@only_generator("too slow")
@with_phases([PQ])
@with_presets([MINIMAL], reason="too slow")
@spec_configured_state_test({**fork_epochs_at_genesis(PQ), **NO_CHURN})
@never_bls
def test_ffg_estimates_with_empty_core(spec, state):
    """
    Every validator is in the orbit and none in the core, which stays empty
    with no entry churn; the orbit attests in full. ``get_total_balance``
    floors every total at ``EFFECTIVE_BALANCE_INCREMENT``, 1 ETH, so the
    spec does this:

    1. At the first slot of epoch 2, the core's stake is 1 ETH and no
       committee has passed: the honest support is 75% of 1 ETH, and both
       ``will_current_target_be_justified`` and
       ``will_no_conflicting_checkpoint_be_justified`` return true.
    2. At slot 1, the committee weight of slot 0 floors at 1 ETH and takes
       the whole of the core's floored stake: the honest support is 0, and
       both return false.
    3. Once a block of epoch 2 is processed, the head's unrealized
       justification is epoch 2 with no core vote, since the core's target
       balance also floors at 1 ETH and 3 * 1 ETH >= 2 * 1 ETH. The honest
       support stays 0, so ``will_current_target_be_justified`` returns false,
       while ``will_no_conflicting_checkpoint_be_justified`` returns true
       because the target is unrealized justified.

    Slot 0 of epoch 2 has no block: by the same floor, ``on_block`` would
    justify the block's own epoch in ``compute_pulled_up_tip`` and fail
    ``get_block_root``'s assertion for it.
    """
    # Every validator in the orbit, none in the core
    n = len(state.validators)
    for i, attesting_set in enumerate(state.attesting_sets):
        state.attesting_sets[i] = spec.AttestingSet(
            epoch=attesting_set.epoch, orbit=list(range(n)), orbit_candidate_count=n
        )
    state.core_entry_balance = spec.Gwei(0)

    fcr = FCRTest(spec, seed=1)
    store, _ = fcr.initialize(state)
    S = spec.SLOTS_PER_EPOCH
    increment = spec.EFFECTIVE_BALANCE_INCREMENT

    def check_empty_core():
        balance_source = spec.get_pulled_up_head_state(store)
        assert len(spec.get_fork_choice_indices(balance_source)) == 0
        assert spec.get_total_core_balance(balance_source) == increment
        assert spec.get_total_active_balance(balance_source) > increment
        return balance_source

    # To epoch 2, slot 0
    fcr.run_slots_with_blocks_and_fast_confirmation(2 * S, participation_rate=100)
    assert fcr.current_epoch() == 2
    check_empty_core()
    assert spec.get_current_target(store) != store.unrealized_justified_checkpoint
    assert spec.compute_honest_ffg_support_for_current_target(store) == increment // 100 * 75
    assert spec.will_current_target_be_justified(store)
    assert spec.will_no_conflicting_checkpoint_be_justified(store)

    # To slot 1, with no block at slot 0
    fcr.attest()
    fcr.next_slot()
    fcr.run_fast_confirmation()
    balance_source = check_empty_core()
    start_slot = spec.compute_start_slot_at_epoch(fcr.current_epoch())
    assert (
        spec.compute_committee_weight_between_slots(store, balance_source, start_slot, start_slot)
        == increment
    )
    assert spec.get_current_target(store) != store.unrealized_justified_checkpoint
    assert spec.compute_honest_ffg_support_for_current_target(store) == 0
    assert not spec.will_current_target_be_justified(store)
    assert not spec.will_no_conflicting_checkpoint_be_justified(store)

    # A block at slot 1, to slot 2
    fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)
    balance_source = check_empty_core()
    head = spec.get_head(store).root
    assert spec.get_core_target_balance(balance_source, fcr.current_epoch()) == increment
    assert store.unrealized_justifications[head] == spec.get_current_target(store)
    assert spec.compute_honest_ffg_support_for_current_target(store) == 0
    assert not spec.will_current_target_be_justified(store)
    assert spec.will_no_conflicting_checkpoint_be_justified(store)

    yield from fcr.get_test_artefacts()
