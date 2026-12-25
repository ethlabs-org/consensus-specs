from eth_consensus_specs.test.context import (
    fork_epochs_at_genesis,
    MINIMAL,
    never_bls,
    only_generator,
    spec_configured_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import IZAR
from eth_consensus_specs.test.helpers.fast_confirmation import FCRTest
from eth_consensus_specs.test.helpers.fork_choice import is_ancestor
from eth_consensus_specs.test.helpers.izar.attesting_set import NO_CHURN

# The minimal preset's 64 validators of 32 ETH each: 48 in the core and the
# other 16 in the orbit, so the attesting set, the active stake, is 64. No
# entry churn, so the core does not rotate.
CORE_SIZE = 48
ORBIT_SIZE = 16
CORE_CONFIG = {
    **fork_epochs_at_genesis(IZAR),
    **NO_CHURN,
    "CORE_SIZE": CORE_SIZE,
    "ORBIT_SIZE": ORBIT_SIZE,
}

# The totals, by hand: 48 and 64 validators of 32 ETH
ETH = 10**9
CORE_TOTAL = 48 * 32 * ETH
ACTIVE_TOTAL = 64 * 32 * ETH

# Core validators of the epoch's past committees that do not vote for the
# current target. With no equivocation, a past committee weight W of the core,
# a target score of W less their stake, and 25% Byzantine, the honest support
# is (W - missing - W/4) + 3/4 (CORE_TOTAL - W) = 3/4 CORE_TOTAL - missing,
# whatever W: 1,152 ETH less 32 ETH each. So 4 of 48 leave exactly 2/3 of the
# core's stake, 1,024 ETH, and 20 of 48 exactly 1/3, 512 ETH. Read against the
# active stake, the same votes give 3/4 ACTIVE_TOTAL - missing, 1,536 ETH less
# 32 ETH each.
TWO_THIRDS_MISSING = 4
ONE_THIRD_MISSING = 20


def core_support(missing_count):
    return 3 * CORE_TOTAL // 4 - missing_count * 32 * ETH


def active_support(missing_count):
    return 3 * ACTIVE_TOTAL // 4 - missing_count * 32 * ETH


def get_core(spec, store):
    return spec.get_fork_choice_indices(spec.get_pulled_up_head_state(store))


def get_committee_core(spec, store, slot, core):
    return sorted(spec.get_slot_committee(store, slot) & core)


def check_core_estimate(spec, store, missing):
    """
    Check the setup the hand-derived values assume: a balance source with a
    core of 48 and an orbit of 16, every validator at 32 ETH, and ``missing``
    core validators. Then check the honest FFG support of the current target
    against the value derived by hand from the core's stake: every core
    validator of a past committee except ``missing`` voted for it.
    """
    balance_source = spec.get_pulled_up_head_state(store)
    attesting_set = spec.get_attesting_set(balance_source, spec.get_current_epoch(balance_source))
    assert len(attesting_set.core) == CORE_SIZE
    assert len(attesting_set.orbit) == ORBIT_SIZE
    assert all(v.effective_balance == 32 * ETH for v in balance_source.validators)
    assert set(missing) <= set(attesting_set.core)
    assert spec.get_total_core_balance(balance_source) == CORE_TOTAL
    assert spec.get_total_active_balance(balance_source) == ACTIVE_TOTAL
    assert spec.compute_honest_ffg_support_for_current_target(store) == core_support(len(missing))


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
    check_core_estimate(spec, store, missing)

    # Every other condition to confirm the checkpoint block holds
    assert spec.is_one_confirmed(store, spec.get_current_balance_source(fcr_store), chkp_root)
    assert store.unrealized_justifications[
        spec.get_head(store).root
    ].epoch + 1 >= spec.get_current_store_epoch(store)

    is_justified = spec.will_current_target_be_justified(store)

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

    check_core_estimate(spec, store, to_target)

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
@with_phases([IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_configured_state_test(CORE_CONFIG)
@never_bls
def test_will_current_target_be_justified_passes_at_two_thirds_of_core(spec, state):
    """
    With 48 of 64 validators in the core, all but four core validators in the
    past committees vote for the current target. The honest support is then
    3/4 of the core's 1,536 ETH less 128 ETH, 1,024 ETH, exactly 2/3 of the
    core's stake: the target is estimated to be justified, and the checkpoint
    block is confirmed. Against 2/3 of the 2,048 ETH of active stake, which
    also counts the orbit, the same support would fall short.
    """
    support = core_support(TWO_THIRDS_MISSING)
    assert support == 1024 * ETH
    assert 3 * support >= 2 * CORE_TOTAL
    assert not 3 * support >= 2 * ACTIVE_TOTAL

    is_justified, fcr = run_current_target_case(spec, state, TWO_THIRDS_MISSING)
    assert is_justified
    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_phases([IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_configured_state_test(CORE_CONFIG)
@never_bls
def test_will_current_target_be_justified_fails_one_vote_short_of_two_thirds_of_core(spec, state):
    """
    As the passing case, with one more core validator, 5 of 48, not voting for
    the current target: the honest support is 992 ETH, one vote short of 2/3
    of the core's 1,536 ETH. The target is not estimated to be justified, and
    the checkpoint block stays unconfirmed. Estimating the remaining honest
    weight from the 2,048 ETH of active stake would give 1,376 ETH, at least
    2/3 of the active stake, and the target would be estimated justified.
    """
    support = core_support(TWO_THIRDS_MISSING + 1)
    assert support == 992 * ETH
    assert not 3 * support >= 2 * CORE_TOTAL
    assert active_support(TWO_THIRDS_MISSING + 1) == 1376 * ETH
    assert 3 * active_support(TWO_THIRDS_MISSING + 1) >= 2 * ACTIVE_TOTAL

    is_justified, fcr = run_current_target_case(spec, state, TWO_THIRDS_MISSING + 1)
    assert not is_justified
    yield from fcr.get_test_artefacts()


"""
Test will_no_conflicting_checkpoint_be_justified against the core's stake
"""


@only_generator("too slow")
@with_phases([IZAR])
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
    out, and "target" stays unconfirmed. Estimating the remaining honest
    weight from the 2,048 ETH of active stake would give 896 ETH, over 1/3 of
    the active stake, and a conflicting checkpoint would be ruled out.
    """
    support = core_support(ONE_THIRD_MISSING)
    assert support == 512 * ETH
    assert not 3 * support > CORE_TOTAL
    assert active_support(ONE_THIRD_MISSING) == 896 * ETH
    assert 3 * active_support(ONE_THIRD_MISSING) > ACTIVE_TOTAL

    no_conflict, fcr = run_no_conflicting_checkpoint_case(spec, state, ONE_THIRD_MISSING)
    assert not no_conflict
    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_phases([IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_configured_state_test(CORE_CONFIG)
@never_bls
def test_will_no_conflicting_checkpoint_be_justified_passes_one_vote_over_one_third_of_core(
    spec, state
):
    """
    As the failing case, with one fewer core validator, 19 of 48, voting away
    from the current target: the honest support is 544 ETH, one vote over 1/3
    of the core's 1,536 ETH. No conflicting checkpoint can be justified, and
    "target" is confirmed. Against 1/3 of the 2,048 ETH of active stake the
    same support would not be enough.
    """
    support = core_support(ONE_THIRD_MISSING - 1)
    assert support == 544 * ETH
    assert 3 * support > CORE_TOTAL
    assert not 3 * support > ACTIVE_TOTAL

    no_conflict, fcr = run_no_conflicting_checkpoint_case(spec, state, ONE_THIRD_MISSING - 1)
    assert no_conflict
    yield from fcr.get_test_artefacts()
