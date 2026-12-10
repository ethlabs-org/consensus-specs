"""
RC113: one `transition` vector per reader of the total active balance at the
end of the upgrade epoch F, on the two skip-end-of-F trials, minimal:
`pq-fast/gloas-min-skip-end-of-f-trial` 58c7ef642 (gloas-min) and
`gloas-min-ring-v2-skip-end-of-f-trial` 32a811761 (the ring). Each vector's
post-state differs when that reader takes Heze's active total S, which a client
could carry across the upgrade, instead of the upgraded total T (the attesting
set's stake).

Heze -> PQ at F = 4, 64 validators with compounding credentials, the even half
registered, so T is about 1,024 ETH and S about 2,048 ETH (the ring exits the
unregistered half at the upgrade; gloas-min keeps it in the reserve). Each case
writes its condition into the Heze state at slot 30, as epoch-processing tests
do; one Heze block at slot 31; PQ blocks in F where a registered proposer was
drawn; `post` after the first block of F+1, so after F's epoch processing.

- ``ejections``: nine registered validators fall to 16 ETH at the end of F-1
  and are ejected at F. The ninth exits at F+7 under T's exit churn and at F+6
  under S's.
- ``slashings``: a slashed validator whose proportional penalty is due at F.
- ``pending_deposits``: a queue of 64-ETH top-ups to registered validators;
  F's activation churn applies one under T and two under S.
- ``builder_quorum``: a registered builder's payment of F-1 whose weight lies
  between T's and S's quorum, paid only under T.
- ``entry``: a registered validator, eligible at genesis, that activates at
  F+2. On gloas-min the upgrade activates it at F without a record, so it is a
  seat candidate at F; the consolidation churn is 32 ETH under T, so the seat
  gate keeps seat updates off, and 64 ETH under S, which gives it a seat. On the
  ring it is a candidate of the attesting set of F+2, fixed at the end of F; the
  core's entry budget is 16 ETH under T, so it waits, and 32 ETH under S, so it
  enters the core. An unregistered validator with 64 ETH raises S to 2,080
  ETH, so that S's budget is not rounded below 32 ETH.

Each test asserts the spec's outcome and that the S outcome differs, by the
reader's own arithmetic. Usage, from a consensus-specs checkout of the trial,
with this file in tests/core/pyspec/eth_consensus_specs/test/pq/transition/:
    uv run pytest -q --fork=pq --preset=minimal -k total_reader <path>
"""

from eth_consensus_specs.test.context import (
    ForkMeta,
    get_copy_of_spec,
    never_bls,
    spec_with_config_overrides,
    with_fork_metas,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.pq.fork import (
    register_builder_xmss_pubkeys,
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block

ADDRESS = b"\x22" * 20
ETH = 10**9
EJECTED = [2, 4, 6, 8, 10, 12, 14, 16, 18]
SLASHED = 1
TOPPED_UP = [2, 4, 6, 8, 10]
CANDIDATE = 1
RICH = 3


def _is_ring(spec):
    return hasattr(spec, "get_attesting_set")


def _set_up_case(case, spec, state, fork_epoch):
    """
    Write the case's condition into the Heze state at the second-to-last slot of F-1.
    """
    if case == "ejections":
        # Effective balance falls to 16 ETH at the end of F-1, after its ejection check
        for index in EJECTED:
            state.balances[index] = 16 * ETH + ETH // 2
    elif case == "slashings":
        validator = state.validators[SLASHED]
        validator.slashed = True
        validator.exit_epoch = fork_epoch - 1
        validator.withdrawable_epoch = fork_epoch + spec.EPOCHS_PER_SLASHINGS_VECTOR // 2
        state.slashings[(fork_epoch - 1) % spec.EPOCHS_PER_SLASHINGS_VECTOR] = 32 * ETH
    elif case == "pending_deposits":
        for index in TOPPED_UP:
            validator = state.validators[index]
            state.pending_deposits.append(
                spec.PendingDeposit(
                    pubkey=validator.pubkey,
                    withdrawal_credentials=validator.withdrawal_credentials,
                    amount=64 * ETH,
                    slot=spec.GENESIS_SLOT,
                )
            )
    elif case == "builder_quorum":
        # A payment for the first slot of F-1, processed at the end of F; its
        # weight is set between the two quorums once T and S are known
        # The ring clears the payments of unregistered builders at the upgrade
        register_builder_xmss_pubkeys(spec, state, [0])
        state.builder_pending_payments[spec.SLOTS_PER_EPOCH] = spec.BuilderPendingPayment(
            weight=0,
            withdrawal=spec.BuilderPendingWithdrawal(
                fee_recipient=ADDRESS, amount=ETH, builder_index=0
            ),
        )
    elif case == "entry":
        # Registered, eligible at genesis, activating at F+2
        validator = state.validators[CANDIDATE]
        validator.activation_epoch = fork_epoch + 2
        validator.activation_eligibility_epoch = spec.GENESIS_EPOCH
        register_xmss_pubkeys(spec, state, [CANDIDATE])
        # An unregistered validator with 64 ETH lifts S, not T, so that S's
        # entry budget on the ring covers the candidate's 32 ETH
        state.validators[RICH].effective_balance = 64 * ETH
        state.balances[RICH] = 64 * ETH


def _check_before_end_of_f(case, spec, state, t, s):
    """
    Assert, before F's epoch processing, that the reader's result differs
    between T and S.
    """
    if case == "ejections":
        # The ninth ejection exits one epoch later under T's exit churn
        exit_churn_t = max(
            spec.config.MIN_PER_EPOCH_CHURN_LIMIT_ELECTRA,
            t // spec.config.CHURN_LIMIT_QUOTIENT_GLOAS,
        )
        exit_churn_s = max(
            spec.config.MIN_PER_EPOCH_CHURN_LIMIT_ELECTRA,
            s // spec.config.CHURN_LIMIT_QUOTIENT_GLOAS,
        )
        exit_churn_t -= exit_churn_t % spec.EFFECTIVE_BALANCE_INCREMENT
        exit_churn_s -= exit_churn_s % spec.EFFECTIVE_BALANCE_INCREMENT
        assert exit_churn_t == spec.get_exit_churn_limit(state)
        ejected = sum(int(state.validators[index].effective_balance) for index in EJECTED)
        assert all(
            state.validators[index].effective_balance <= spec.config.EJECTION_BALANCE
            for index in EJECTED
        )
        # The upgrade left one epoch of T's churn at F+5; the rest needs two more
        # epochs under T and one under S
        consumed = int(state.exit_balance_to_consume)
        assert consumed + exit_churn_t < ejected <= consumed + exit_churn_s
    elif case == "slashings":
        sum_slashings = (
            sum(int(amount) for amount in state.slashings)
            * spec.PROPORTIONAL_SLASHING_MULTIPLIER_BELLATRIX
        )
        increments = (
            int(state.validators[SLASHED].effective_balance) // spec.EFFECTIVE_BALANCE_INCREMENT
        )
        penalty_t = min(sum_slashings, t) // (t // spec.EFFECTIVE_BALANCE_INCREMENT) * increments
        penalty_s = min(sum_slashings, s) // (s // spec.EFFECTIVE_BALANCE_INCREMENT) * increments
        assert penalty_t != penalty_s
        return penalty_t
    elif case == "pending_deposits":
        churn_t = spec.get_activation_churn_limit(state) + state.deposit_balance_to_consume
        churn_s = min(
            spec.config.MAX_PER_EPOCH_ACTIVATION_CHURN_LIMIT_GLOAS,
            max(
                spec.config.MIN_PER_EPOCH_CHURN_LIMIT_ELECTRA,
                s // spec.config.CHURN_LIMIT_QUOTIENT_GLOAS,
            ),
        )
        churn_s += state.deposit_balance_to_consume
        first, second = (int(deposit.amount) for deposit in state.pending_deposits[:2])
        assert first <= churn_t < first + second <= churn_s
    elif case == "builder_quorum":
        assert state.builder_pending_payments[0].withdrawal.amount == ETH
    elif case == "entry":
        churn_s = s // spec.config.CONSOLIDATION_CHURN_LIMIT_QUOTIENT
        churn_s -= churn_s % spec.EFFECTIVE_BALANCE_INCREMENT
        if _is_ring(spec):
            # The entry budget is half the consolidation churn
            balance = state.validators[CANDIDATE].effective_balance
            assert (
                CANDIDATE
                not in spec.get_attesting_set(state, spec.get_current_epoch(state) + 1).core
            )
            assert spec.get_core_entry_churn_limit(state) < balance <= churn_s // 2
            return spec.get_core_entry_churn_limit(state)
        else:
            assert spec.is_seat_candidate(state, CANDIDATE)
            assert CANDIDATE not in spec.get_seat_holders(state)
            assert (
                spec.get_consolidation_churn_limit(state) <= spec.MIN_ACTIVATION_BALANCE < churn_s
            )


def _run(case, state, fork_epoch, spec, post_spec, pre_tag, post_tag):
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"PQ_FORK_EPOCH": fork_epoch}
    )
    count = len(state.validators)
    for index in range(count):
        state.validators[index].withdrawal_credentials = (
            spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
        )
    registered = {index for index in range(count) if index % 2 == 0}
    register_xmss_pubkeys(spec, state, sorted(registered))
    start_f = spec.compute_start_slot_at_epoch(fork_epoch)
    spec.process_slots(state, start_f - 2)
    _set_up_case(case, spec, state, fork_epoch)
    if case == "builder_quorum":
        # S and T are the active totals Heze and PQ will compute at F: nothing
        # changes an effective balance or the registry before then
        s = int(spec.get_total_active_balance(state))
        t = sum(int(state.validators[index].effective_balance) for index in registered)
        quorum_t = (
            t
            // spec.SLOTS_PER_EPOCH
            * spec.BUILDER_PAYMENT_THRESHOLD_NUMERATOR
            // spec.BUILDER_PAYMENT_THRESHOLD_DENOMINATOR
        )
        quorum_s = (
            s
            // spec.SLOTS_PER_EPOCH
            * spec.BUILDER_PAYMENT_THRESHOLD_NUMERATOR
            // spec.BUILDER_PAYMENT_THRESHOLD_DENOMINATOR
        )
        assert quorum_t < quorum_s
        state.builder_pending_payments[spec.SLOTS_PER_EPOCH].weight = (quorum_t + quorum_s) // 2
    yield "pre", state

    blocks = [
        pre_tag(
            state_transition_and_sign_block(
                spec, state, build_empty_block_for_next_slot(spec, state)
            )
        )
    ]
    spec.process_slots(state, start_f)
    s = int(spec.get_total_active_balance(state))
    state = post_spec.upgrade_to_pq(state)
    t = int(post_spec.get_total_active_balance(state))
    assert t < s
    expected = _check_before_end_of_f(case, post_spec, state, t, s)

    missed = {
        start_f + offset
        for offset, index in enumerate(state.proposer_lookahead[: spec.SLOTS_PER_EPOCH])
        if index
        not in {registration.validator_index for registration in state.validator_pq_registrations}
    }
    pre_balance = int(state.balances[SLASHED])
    while post_spec.get_current_epoch(state) == fork_epoch:
        if state.slot + 1 in missed:
            post_spec.process_slots(state, state.slot + 1)
            continue
        block = build_empty_block_for_next_slot(post_spec, state)
        blocks.append(post_tag(state_transition_and_sign_block(post_spec, state, block)))

    # After F's epoch processing, the spec's result with T
    if case == "ejections":
        exits = [int(state.validators[index].exit_epoch) for index in EJECTED]
        assert exits == [fork_epoch + 5] * 4 + [fork_epoch + 6] * 4 + [fork_epoch + 7]
    elif case == "slashings":
        # T's penalty, plus at most 0.01 ETH of attestation penalties where the
        # spec applies them at F (the ring without the skip); S's is 1.5 ETH less
        other = pre_balance - expected - int(state.balances[SLASHED])
        assert 0 <= other < spec.EFFECTIVE_BALANCE_INCREMENT // 100
    elif case == "pending_deposits":
        assert [deposit.pubkey for deposit in state.pending_deposits] == [
            state.validators[index].pubkey for index in TOPPED_UP[3:]
        ]
    elif case == "builder_quorum":
        assert [
            (w.fee_recipient, w.amount, w.builder_index) for w in state.builder_pending_withdrawals
        ] == [(ADDRESS, ETH, 0)]
    elif case == "entry":
        if _is_ring(post_spec):
            assert CANDIDATE not in post_spec.get_attesting_set(state, fork_epoch + 2).core
            assert state.core_entry_balance == expected
        else:
            assert CANDIDATE not in post_spec.get_attester_indices(state)
    yield "blocks", blocks
    yield "post", state


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=4)])
@never_bls
def test_transition_end_of_upgrade_epoch_total_reader_ejections(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    yield from _run("ejections", state, fork_epoch, spec, post_spec, pre_tag, post_tag)


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=4)])
@never_bls
def test_transition_end_of_upgrade_epoch_total_reader_slashings(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    yield from _run("slashings", state, fork_epoch, spec, post_spec, pre_tag, post_tag)


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=4)])
@never_bls
def test_transition_end_of_upgrade_epoch_total_reader_pending_deposits(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    yield from _run("pending_deposits", state, fork_epoch, spec, post_spec, pre_tag, post_tag)


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=4)])
@never_bls
def test_transition_end_of_upgrade_epoch_total_reader_builder_quorum(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    yield from _run("builder_quorum", state, fork_epoch, spec, post_spec, pre_tag, post_tag)


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=4)])
@never_bls
def test_transition_end_of_upgrade_epoch_total_reader_entry(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    yield from _run("entry", state, fork_epoch, spec, post_spec, pre_tag, post_tag)
