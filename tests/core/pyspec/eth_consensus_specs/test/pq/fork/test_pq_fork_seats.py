from eth_consensus_specs.test.context import (
    spec_test,
    with_phases,
    with_presets,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import HEZE, MINIMAL, PQ
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.fork import (
    get_registration_pq_data,
    PQ_FORK_TEST_META_TAGS,
    register_builder_xmss_pubkeys,
    register_xmss_pubkeys,
    run_fork_test,
)
from eth_consensus_specs.test.helpers.state import next_epoch
from eth_consensus_specs.test.utils import with_meta_tags


@with_phases(phases=[HEZE], other_phases=[PQ])
@with_presets([MINIMAL], reason="seat draws are slow with the mainnet seat count")
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_draws_first_dynasty(spec, phases, state):
    """
    The fork draws ``SEAT_COUNT`` seats from the active validators into every
    entry of the dynasty ring, and the first dynasty is in effect from the fork
    epoch. No dynasty is entered until a checkpoint from the fork epoch or later
    is finalized.
    """
    # Fork after genesis, so the finalized checkpoint is older than the fork
    next_epoch(spec, state)
    next_epoch(spec, state)
    register_xmss_pubkeys(spec, state)
    register_builder_xmss_pubkeys(spec, state)
    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
    epoch = post_spec.get_current_epoch(post_state)
    assert post_state.dynasty == 0
    assert post_state.dynasty_start_epoch == epoch
    seats = list(post_state.dynasty_seats[0])
    assert len(seats) == post_spec.config.SEAT_COUNT
    for entry in post_state.dynasty_seats:
        assert list(entry) == seats
    active = set(post_spec.get_active_validator_indices(post_state, epoch))
    assert set(seats) <= active
    assert post_spec.get_signer_indices(post_state, epoch) == sorted(set(seats))
    # Committees of the fork epoch hold the seat holders, each once
    members = []
    for slot in range(
        post_spec.compute_start_slot_at_epoch(epoch),
        post_spec.compute_start_slot_at_epoch(epoch + 1),
    ):
        for index in range(post_spec.get_committee_count_per_slot(post_state, epoch)):
            members += post_spec.get_beacon_committee(
                post_state, slot, post_spec.CommitteeIndex(index)
            )
    assert sorted(members) == sorted(set(seats))

    assert post_state.finalized_checkpoint.epoch < epoch
    for _ in range(3):
        next_epoch(post_spec, post_state)
    assert post_state.dynasty == 0


@with_phases(phases=[HEZE], other_phases=[PQ])
@with_presets([MINIMAL], reason="seat draws are slow with the mainnet seat count")
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_scales_builder_payment_weights(spec, phases, state):
    """
    Builder payment weights counted in effective balance before the fork are
    scaled to seat weight, so a payment that met the pre-fork quorum still meets
    the PQ quorum and one that held half of it still does not.
    """
    next_epoch(spec, state)
    register_xmss_pubkeys(spec, state)
    register_builder_xmss_pubkeys(spec, state)
    quorum = spec.get_builder_payment_quorum_threshold(state)
    for index, weight in ((0, quorum), (1, quorum // 2)):
        state.builder_pending_payments[index] = spec.BuilderPendingPayment(
            weight=weight,
            withdrawal=spec.BuilderPendingWithdrawal(
                fee_recipient=spec.ExecutionAddress(),
                amount=spec.Gwei(10**9),
                builder_index=index,
            ),
        )
    post_spec = phases[PQ]
    post_state = post_spec.upgrade_to_pq(state.copy())
    yield "pre", state
    yield "post", post_state

    pq_quorum = post_spec.get_builder_payment_quorum_threshold(post_state)
    assert post_state.builder_pending_payments[0].weight >= pq_quorum
    assert post_state.builder_pending_payments[1].weight < pq_quorum


@with_phases(phases=[HEZE], other_phases=[PQ])
@with_presets([MINIMAL], reason="seat draws are slow with the mainnet seat count")
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_keeps_registered_eth1_credential_validator(spec, phases, state):
    """
    A validator with ``0x01`` credentials that registers through its withdrawal
    address keeps its XMSS public key and stays active after the fork, while
    one with ``0x00`` credentials cannot register and is exited.
    """
    next_epoch(spec, state)
    eth1_index, bls_index = 0, 1
    state.validators[eth1_index].withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x11" * 20
    )
    state.validators[bls_index].withdrawal_credentials = (
        spec.BLS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x22" * 20
    )
    for index, address in ((eth1_index, b"\x11" * 20), (bls_index, b"\x22" * 20)):
        spec.process_validator_pq_registration_request(
            state,
            spec.ValidatorPQRegistrationRequest(
                source_address=address,
                validator_pubkey=state.validators[index].pubkey,
                pq_data=get_registration_pq_data(xmss_pubkeys[index], get_vrf_root(index)),
            ),
        )
    register_xmss_pubkeys(spec, state, range(2, len(state.validators)))
    register_builder_xmss_pubkeys(spec, state)
    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
    epoch = post_spec.get_current_epoch(post_state)
    assert post_state.validators[eth1_index].pubkey == xmss_pubkeys[eth1_index]
    assert post_spec.is_active_validator(post_state.validators[eth1_index], epoch)
    assert post_state.validators[bls_index].exit_epoch <= epoch


@with_phases(phases=[HEZE], other_phases=[PQ])
@with_presets([MINIMAL], reason="seat draws are slow with the mainnet seat count")
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_exits_registered_validator_below_activation_balance(spec, phases, state):
    """
    A registered validator that is not in the activation queue and holds less
    than ``MIN_ACTIVATION_BALANCE`` could only be activated after the fork by a
    top-up, so the fork exits it with the short delay. One that holds enough
    stays and can still be queued.
    """
    next_epoch(spec, state)
    small, full = len(state.validators) - 2, len(state.validators) - 1
    for index in (small, full):
        validator = state.validators[index]
        validator.activation_eligibility_epoch = spec.FAR_FUTURE_EPOCH
        validator.activation_epoch = spec.FAR_FUTURE_EPOCH
    state.validators[small].effective_balance = spec.EFFECTIVE_BALANCE_INCREMENT
    state.balances[small] = spec.EFFECTIVE_BALANCE_INCREMENT
    register_xmss_pubkeys(spec, state)
    register_builder_xmss_pubkeys(spec, state)
    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
    epoch = post_spec.get_current_epoch(post_state)
    exited = post_state.validators[small]
    assert exited.exit_epoch == epoch
    assert exited.withdrawable_epoch == epoch + post_spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    assert not post_spec.is_eligible_for_activation_queue(exited)
    kept = post_state.validators[full]
    assert kept.exit_epoch == post_spec.FAR_FUTURE_EPOCH
    assert post_spec.is_eligible_for_activation_queue(kept)


@with_phases(phases=[HEZE], other_phases=[PQ])
@with_presets([MINIMAL], reason="seat draws are slow with the mainnet seat count")
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_refunds_unregistered_validator_never_active(spec, phases, state):
    """
    An unregistered validator that was not yet active at the fork cannot
    rejoin, so the fork exits it with the short delay and the sweep refunds it,
    while an unregistered active one, including one activated at the fork
    epoch, gets the rejoin window.
    """
    next_epoch(spec, state)
    epoch = spec.get_current_epoch(state)
    unregistered = list(range(len(state.validators) - 4, len(state.validators)))
    dormant, scheduled, at_fork, active = unregistered
    state.validators[dormant].activation_epoch = spec.FAR_FUTURE_EPOCH
    state.validators[scheduled].activation_epoch = epoch + 1
    state.validators[at_fork].activation_epoch = epoch
    register_xmss_pubkeys(spec, state, range(len(state.validators) - 4))
    register_builder_xmss_pubkeys(spec, state)
    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
    assert post_spec.get_current_epoch(post_state) == epoch
    short = epoch + post_spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    long = epoch + post_spec.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
    for index, withdrawable in (
        (dormant, short),
        (scheduled, short),
        (at_fork, long),
        (active, long),
    ):
        validator = post_state.validators[index]
        assert validator.exit_epoch == epoch
        assert validator.withdrawable_epoch == withdrawable
