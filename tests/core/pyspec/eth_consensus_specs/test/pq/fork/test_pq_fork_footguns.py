"""
Reproductions of footguns at the upgrade, from the overnight footgun review
(pq-cl investigations/derisking/footguns.md). Each test asserts what the spec
does today, so it passes; its docstring says what goes wrong for whom.
"""

from eth_consensus_specs.test.context import (
    _with_config_overrides_emit,
    spec_test,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.fork import (
    get_registration_pq_data,
    PQ_FORK_TEST_META_TAGS,
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.state import next_epoch, next_slots
from eth_consensus_specs.test.utils import with_meta_tags

ADDRESS = b"\x22" * 20


def set_compounding_credentials(spec, state):
    for validator in state.validators:
        validator.withdrawal_credentials = (
            spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
        )


def get_assignments(spec, state, epoch):
    """
    The slot and committee index of every validator with an attestation duty
    in ``epoch``.
    """
    assignments = {}
    start_slot = spec.compute_start_slot_at_epoch(epoch)
    for slot in range(start_slot, start_slot + spec.SLOTS_PER_EPOCH):
        for committee_index in range(spec.get_committee_count_per_slot(state, epoch)):
            for index in spec.get_beacon_committee(state, slot, committee_index):
                assignments[int(index)] = (slot, committee_index)
    return assignments


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@_with_config_overrides_emit({"CORE_SIZE": 32, "ORBIT_SIZE": 16}, emitted_fork=PQ)
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_upgrade_epoch_duties_depend_on_last_heze_epoch(spec, phases, state):
    """
    The upgrade draws the attesting set and the proposers of its own epoch from
    the state at its start. So one registration processed in the last epoch
    before the upgrade changes who attests and proposes in the upgrade epoch,
    and in which committee, while the block root that the beacon API reports as
    the dependent root of those duties, the last block of the epoch two before,
    stays the same. A validator client that fetched its upgrade-epoch duties
    during the epoch before, and refetches only when the dependent root
    changes, attests in the wrong committee or not at all.
    """
    post_spec = phases[PQ]
    set_compounding_credentials(spec, state)
    late = len(state.validators) - 1
    register_xmss_pubkeys(spec, state, range(late))

    # The upgrade is at epoch 3; move to the middle of epoch 2, the last one
    # before it
    fork_epoch = 3
    next_epoch(spec, state)
    next_epoch(spec, state)
    next_slots(spec, state, spec.SLOTS_PER_EPOCH // 2)
    assert spec.get_current_epoch(state) == fork_epoch - 1

    # One more validator registers in a block of the last epoch before the
    # upgrade
    with_late = state.copy()
    spec.process_validator_pq_registration_request(
        with_late,
        spec.ValidatorPQRegistrationRequest(
            source_address=ADDRESS,
            validator_pubkey=state.validators[late].pubkey,
            pq_data=get_registration_pq_data(xmss_pubkeys[late], get_vrf_root(late)),
        ),
    )
    assert len(with_late.validator_pq_registrations) == len(state.validator_pq_registrations) + 1

    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    spec.process_slots(state, fork_slot)
    spec.process_slots(with_late, fork_slot)

    # The dependent root of the upgrade epoch's duties is the same
    dependent_slot = spec.compute_start_slot_at_epoch(fork_epoch - 1) - 1
    assert spec.get_block_root_at_slot(state, dependent_slot) == spec.get_block_root_at_slot(
        with_late, dependent_slot
    )

    yield "pre", state
    post = post_spec.upgrade_to_pq(state)
    post_with_late = post_spec.upgrade_to_pq(with_late)
    yield "post", post

    # The orbit, the committees and the proposers of the upgrade epoch differ
    orbit = set(post_spec.get_attesting_set(post, fork_epoch).orbit)
    orbit_with_late = set(post_spec.get_attesting_set(post_with_late, fork_epoch).orbit)
    assert orbit != orbit_with_late
    assignments = get_assignments(post_spec, post, fork_epoch)
    assignments_with_late = get_assignments(post_spec, post_with_late, fork_epoch)
    moved = [
        index
        for index in assignments
        if assignments_with_late.get(index) != assignments[index]
    ]
    # The orbit is drawn again from a larger pool, so many of its members lose
    # their duty or move to another slot
    assert len(moved) > 0
    assert set(moved) <= orbit | orbit_with_late
    slots = spec.SLOTS_PER_EPOCH
    assert list(post.proposer_lookahead)[:slots] != list(post_with_late.proposer_lookahead)[:slots]


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_xmss_deposit_applied_before_upgrade_is_burned(spec, phases, state):
    """
    A deposit in the post-upgrade format, the XMSS deposit prefix and an XMSS
    public key, is checked as a BLS deposit if Heze applies it, fails the proof
    of possession, and its ETH is lost. Applied after the upgrade, the same
    deposit creates a registered validator. Which one happens depends on how
    long the deposit queue is when the deposit is made, so a deposit tool must
    not send this format before the upgrade.
    """
    post_spec = phases[PQ]
    register_xmss_pubkeys(spec, state)
    new_index = len(state.validators)
    deposit = spec.PendingDeposit(
        pubkey=post_spec.XMSS_DEPOSIT_PREFIX + xmss_pubkeys[new_index],
        withdrawal_credentials=spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS,
        amount=spec.MIN_ACTIVATION_BALANCE,
        signature=get_vrf_root(new_index) + b"\x00" * 64,
        slot=spec.GENESIS_SLOT,
    )

    # Applied by Heze: consumed, and nothing is credited
    early = state.copy()
    early.pending_deposits.append(deposit)
    total = sum(early.balances)
    spec.process_pending_deposits(early)
    assert len(early.pending_deposits) == 0
    assert len(early.validators) == new_index
    assert sum(early.balances) == total

    # Applied after the upgrade: a registered validator
    late = state.copy()
    late.pending_deposits.append(deposit)
    yield "pre", late
    post = post_spec.upgrade_to_pq(late)
    yield "post", post
    post_spec.process_pending_deposits(post)
    assert len(post.validators) == new_index + 1
    assert post.balances[new_index] == spec.MIN_ACTIVATION_BALANCE
    assert post_spec.get_validator_xmss_pubkey(post, new_index) == xmss_pubkeys[new_index]


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_builder_and_validator_share_an_xmss_key(spec, phases, state):
    """
    Heze checks that a validator key is unique among validators and a builder
    key among builders, but not across them. An operator that registers one
    XMSS key for its validator and its builder signs with it from two programs
    after the upgrade, each tracking its own leaves, so both sign at the same
    leaf, which lets anyone forge signatures at it: slashable votes for the
    validator, and bids that spend the builder's balance.
    """
    post_spec = phases[PQ]
    set_compounding_credentials(spec, state)
    register_xmss_pubkeys(spec, state, range(1, len(state.validators)))
    key = xmss_pubkeys[0]
    spec.process_validator_pq_registration_request(
        state,
        spec.ValidatorPQRegistrationRequest(
            source_address=ADDRESS,
            validator_pubkey=state.validators[0].pubkey,
            pq_data=get_registration_pq_data(key, get_vrf_root(0)),
        ),
    )
    builder = state.builders[0]
    spec.process_builder_pq_registration_request(
        state,
        spec.BuilderPQRegistrationRequest(
            source_address=builder.execution_address,
            builder_pubkey=builder.pubkey,
            pq_data=key,
        ),
    )

    yield "pre", state
    post = post_spec.upgrade_to_pq(state)
    yield "post", post
    assert post_spec.get_validator_xmss_pubkey(post, 0) == key
    assert post_spec.get_builder_xmss_pubkey(post, 0) == key
    assert post.validators[0].exit_epoch == post_spec.FAR_FUTURE_EPOCH
    assert post.builders[0].withdrawable_epoch == post_spec.FAR_FUTURE_EPOCH
