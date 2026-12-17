"""
Independent replay of the switch off BLS. Each test states one invariant that
the fastest viable transition must hold; see harness.py for the targets and
profiles. Run with:

    REPLAY_TARGET=izar REPLAY_PROFILE=freeze uv run pytest -n 8 \
        tests/core/pyspec/eth_consensus_specs/test/replay
"""

import pytest

from eth_consensus_specs.test.helpers.keys import pubkeys
from eth_consensus_specs.test.replay.harness import (
    can_sign,
    Chain,
    crypto,
    duty_holders,
    has_attestation_signatures,
    PROFILE,
    TARGET,
)

ETH = 10**9
N = 64
F = 4
S = 8  # SLOTS_PER_EPOCH, minimal
ADDRESS = b"\x22" * 20


@pytest.fixture(autouse=True)
def stub_crypto():
    with crypto():
        yield


def compounding(spec, address=ADDRESS):
    return spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + address


def post_votes(registered):
    """Everyone votes before the fork; after it, only ``registered``."""
    registered = set(registered)
    return lambda chain_slot: None if chain_slot < F * S else registered


def make_chain(registered, balances=None, fork_epoch=F, **kw):
    chain = Chain(balances or [32 * ETH] * N, fork_epoch=fork_epoch, **kw)
    chain.register(registered)
    return chain


def live_set(chain):
    state = chain.state
    return {i for i in range(len(state.validators)) if can_sign(state, i)}


def is_frozen(chain, validator):
    spec = chain.post
    if PROFILE == "freeze":
        return (
            validator.exit_epoch == chain.fork_epoch
            and validator.withdrawable_epoch == spec.FAR_FUTURE_EPOCH
        )
    return validator.exit_epoch <= chain.fork_epoch


def run_epochs(chain, epochs, registered, produce=None):
    reg = set(registered)
    fork_slot = chain.fork_slot
    chain.run(
        epochs * S,
        produce=produce,
        voters=lambda slot: None if slot < fork_slot else reg,
    )


# 1. Fork boundary, with skipped slots around it


SKIPS = {
    "none": set(),
    "fork_slot": {F * S},
    "around_fork": {F * S - 3, F * S - 2, F * S - 1, F * S, F * S + 1, F * S + 2},
    "fork_epoch": set(range(F * S, (F + 1) * S)),
    "last_pre_epoch": set(range((F - 1) * S + 1, F * S)),
}


@pytest.mark.parametrize("skip", list(SKIPS))
def test_fork_boundary_and_skipped_slots(skip):
    registered = range(32)
    chain = make_chain(registered)
    run_epochs(chain, F + 4, registered, produce=lambda slot: slot not in SKIPS[skip])
    pre, post = chain.pre, chain.post
    state = chain.state
    # The upgrade ran at the first slot of the fork epoch, whatever the blocks
    assert chain.pre_fork_state.slot == F * S
    assert chain.upgraded_state.fork.previous_version in (
        pre.config.HEZE_FORK_VERSION,
        chain.izar.config.IZAR_FORK_VERSION,
    )
    assert chain.upgraded_state.fork.epoch == F
    assert chain.upgraded_state.fork.current_version == chain.post.config.__getattribute__(
        chain.post.fork.upper() + "_FORK_VERSION"
    )
    # Blocks before the fork are Heze blocks, after it post-fork blocks
    for signed in chain.blocks:
        expected = pre if signed.message.slot < F * S else post
        assert isinstance(signed, expected.SignedBeaconBlock)
    # The chain is one chain: each block's parent is the block before it
    roots = [b.message.hash_tree_root() for b in chain.blocks]
    for parent, child in zip(roots, chain.blocks[1:], strict=False):
        assert child.message.parent_root == parent
    # First PQ finality is reached despite the skipped slots
    assert state.finalized_checkpoint.epoch >= F + 1


# 2. History


def test_history_preserved_across_fork():
    # Minimal SLOTS_PER_HISTORICAL_ROOT is 64, so a fork at epoch 8 puts the
    # historical summary boundary exactly on the fork slot
    fork_epoch = 8
    registered = range(32)
    chain = make_chain(registered, fork_epoch=fork_epoch)
    reg = set(registered)
    chain.run(fork_epoch * S + 2, voters=lambda s: None if s < fork_epoch * S else reg)
    pre_state, up = chain.pre_fork_state, chain.upgraded_state
    assert up.block_roots == pre_state.block_roots
    assert up.state_roots == pre_state.state_roots
    assert up.historical_summaries == pre_state.historical_summaries
    assert up.historical_roots == pre_state.historical_roots
    assert up.randao_mixes == pre_state.randao_mixes
    assert up.latest_block_header == pre_state.latest_block_header
    assert len(up.historical_summaries) == 1
    spec, state = chain.post, chain.state
    for slot, root in chain.block_root_at.items():
        if slot < state.slot and state.slot <= slot + spec.SLOTS_PER_HISTORICAL_ROOT:
            assert spec.get_block_root_at_slot(state, slot) == root
    # The next period's summary is appended by the post-fork spec
    chain.run(2 * fork_epoch * S + 1, voters=lambda s: reg)
    assert len(chain.state.historical_summaries) == 2


# 3. Registered stake far below 2/3 of the total justifies and finalizes


@pytest.mark.parametrize("count", [32, 16, 8, 4, 1])
def test_sparse_registrations_finalize(count):
    registered = range(count)
    chain = make_chain(registered)
    run_epochs(chain, F + 4, registered)
    state = chain.state
    assert live_set(chain) == set(registered)
    assert state.current_justified_checkpoint.epoch >= F + 2
    assert state.finalized_checkpoint.epoch >= F + 1


def test_skewed_registered_small_stake_finalizes():
    """
    40 registered validators at 32 ETH; 24 frozen ones hold 2048 ETH each, so
    the registered stake is 2.5% of the total.
    """
    max_eb = 2048 * ETH
    balances = [32 * ETH] * 40 + [max_eb] * 24
    chain = Chain(balances, fork_epoch=F)
    for i in range(40, N):
        chain.state.validators[i].withdrawal_credentials = compounding(chain.pre)
    registered = range(40)
    chain.register(registered)
    run_epochs(chain, F + 4, registered)
    assert chain.state.finalized_checkpoint.epoch >= F + 1


def test_skewed_registered_large_stake_finalizes():
    """8 registered validators at 2048 ETH and 56 frozen ones at 32 ETH."""
    balances = [2048 * ETH] * 8 + [32 * ETH] * 56
    chain = Chain(balances, fork_epoch=F)
    registered = range(8)
    chain.register(registered)
    run_epochs(chain, F + 4, registered)
    assert chain.state.finalized_checkpoint.epoch >= F + 1


# 4. First PQ justification and finalization


def test_first_pq_justification_and_finalization_timing():
    registered = range(16)
    chain = make_chain(registered)
    seen = {}

    def on_slot(c):
        st = c.state
        if st.slot % S == 0 and st.slot >= F * S:
            seen[int(st.slot) // S] = (
                int(st.current_justified_checkpoint.epoch),
                int(st.finalized_checkpoint.epoch),
            )

    reg = set(registered)
    chain.run((F + 3) * S, voters=lambda s: None if s < F * S else reg, on_slot=on_slot)
    # Epoch processing at the end of F justifies F, at the end of F+1
    # finalizes F
    assert seen[F + 1][0] == F, seen
    assert seen[F + 2] == (F + 1, F), seen


# 5. Frozen validators have no duties and no rewards


def test_frozen_never_hold_duties():
    registered = range(0, N, 3)
    chain = make_chain(registered)
    reg = set(registered)
    holders = {}
    proposers = set()

    def on_slot(c):
        st = c.state
        if st.slot >= F * S and st.slot % S == 0:
            epoch = int(st.slot) // S
            holders[epoch] = duty_holders(c, epoch)
            eligible = {int(i) for i in c.post.get_eligible_validator_indices(st)}
            holders[epoch] += (eligible,)

    chain.run((F + 4) * S, voters=lambda s: None if s < F * S else reg, on_slot=on_slot)
    for signed in chain.blocks:
        if signed.message.slot >= F * S:
            proposers.add(int(signed.message.proposer_index))
    assert proposers <= reg
    for epoch, (props, attesters, ptc, eligible) in holders.items():
        assert props <= reg, (epoch, props - reg)
        assert attesters <= reg, (epoch, attesters - reg)
        assert ptc <= reg, (epoch, ptc - reg)
        if epoch >= F + 1:
            assert eligible <= reg, (epoch, eligible - reg)
    for i in set(range(N)) - reg:
        assert is_frozen(chain, chain.state.validators[i])


def lookahead_duties(chain):
    """
    The proposers and PTC members that the upgraded state already fixes for
    F and F+1: the redrawn lookahead and PTC window.
    """
    spec, up = chain.post, chain.upgraded_state
    proposers = {int(i) for i in up.proposer_lookahead}
    ptc = set()
    start = spec.compute_start_slot_at_epoch(spec.Epoch(F))
    for offset in range(2 * S):
        ptc |= {int(i) for i in spec.get_ptc(up, spec.Slot(start + offset))}
    return proposers, ptc


def test_upgrade_lookahead_and_ptc_only_live():
    """
    Every proposer and PTC member that the upgrade fixes for F and F+1 is a
    live validator.
    """
    registered = range(0, N, 3)
    chain = make_chain(registered)
    run_epochs(chain, F + 1, registered)
    proposers, ptc = lookahead_duties(chain)
    live = live_set(chain)
    assert proposers <= live, proposers - live
    assert ptc <= live, ptc - live


def test_frozen_balances_isolated_from_live_behaviour():
    """
    Frozen balances do not depend on what the live validators do after the
    fork; under the freeze profile they do not change at all.
    """
    registered = range(16)
    results = []
    for post_voters in (set(registered), set()):
        chain = make_chain(registered)
        chain.run((F + 4) * S, voters=lambda s, pv=post_voters: None if s < F * S else pv)
        results.append(chain)
    full, idle = results
    frozen = range(16, N)
    for i in frozen:
        assert full.state.balances[i] == idle.state.balances[i], i
        if PROFILE == "freeze":
            assert full.state.balances[i] == full.upgraded_state.balances[i], i


@pytest.mark.xfail(
    TARGET == "izar" and PROFILE == "exit",
    reason="known gap: bare upstream Izar does not verify attestation signatures",
    strict=True,
)
def test_forged_vote_of_frozen_validator_rejected():
    registered = range(16)
    chain = make_chain(registered)
    run_epochs(chain, F + 1, registered)
    spec, state = chain.post, chain.state
    frozen = 40
    # A frozen validator sits on no committee, so the only way to claim its
    # vote is an indexed attestation, as in an attester slashing
    indexed = spec.IndexedAttestation(attesting_indices=[frozen], data=chain.vote_data(state.slot))
    if has_attestation_signatures(spec):
        indexed.signature = spec.XMSSSignatures(data=[spec.XMSSSignature()])
    with crypto(real_xmss=True):
        assert not spec.is_valid_indexed_attestation(state, indexed)


# 6. Registered validators that exit or are slashed before the fork


def test_registered_exiting_or_slashed_before_fork():
    registered = range(24)
    chain = make_chain(registered)
    exiting, slashed = 3, 5
    pre = chain.pre
    chain.run((F - 2) * S)
    pre.initiate_validator_exit(chain.state, pre.ValidatorIndex(exiting))
    pre.slash_validator(chain.state, pre.ValidatorIndex(slashed))
    exit_before = chain.state.validators[exiting].exit_epoch
    withdrawable_slashed = chain.state.validators[slashed].withdrawable_epoch
    live = set(registered) - {exiting, slashed}
    run_epochs(chain, F + 4, live)
    state = chain.state
    assert state.finalized_checkpoint.epoch >= F + 1
    v_exit, v_slash = state.validators[exiting], state.validators[slashed]
    assert v_slash.slashed
    # No claim lost: the slashed validator keeps its withdrawable epoch, so
    # the correlation penalty still applies, and the exiting one does not
    # lose its exit
    assert v_slash.withdrawable_epoch == withdrawable_slashed
    assert v_exit.exit_epoch <= max(exit_before, F)
    props, attesters, ptc = duty_holders(chain, F + 4)
    assert slashed not in props | attesters | ptc
    if v_exit.exit_epoch <= F + 4:
        assert exiting not in props | attesters | ptc


# 7. Pending deposits, consolidations and withdrawals lose no claim


def claims(state, pubkey_to_index=None):
    return sum(int(b) for b in state.balances) + sum(int(d.amount) for d in state.pending_deposits)


def test_pending_queues_lose_no_claim_at_upgrade():
    registered = list(range(24))
    chain = make_chain(registered)
    pre = chain.pre
    for i in (0, 1, 30, 31):
        chain.state.validators[i].withdrawal_credentials = compounding(pre, bytes([i]) * 20)
    chain.run((F - 1) * S)
    state = chain.state
    slot = state.slot
    new_eth1 = pre.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x33" * 20
    new_bls = pre.BLS_WITHDRAWAL_PREFIX + b"\x44" * 31
    deposits = [
        (state.validators[2].pubkey, state.validators[2].withdrawal_credentials),  # live
        (state.validators[40].pubkey, state.validators[40].withdrawal_credentials),  # frozen
        (pubkeys[N + 1], new_eth1),  # new validator, 0x01
        (pubkeys[N + 2], new_bls),  # new validator, 0x00
    ]
    for pubkey, cred in deposits:
        state.pending_deposits.append(
            pre.PendingDeposit(
                pubkey=pubkey,
                withdrawal_credentials=cred,
                amount=ETH,
                signature=pre.BLSSignature(),
                slot=slot,
            )
        )
    # Partial withdrawal of a live compounding validator with excess balance
    state.balances[0] += 5 * ETH
    state.pending_partial_withdrawals.append(
        pre.PendingPartialWithdrawal(validator_index=0, amount=2 * ETH, withdrawable_epoch=F + 1)
    )
    # Consolidations: frozen source into live target, live source into frozen
    state.pending_consolidations.append(pre.PendingConsolidation(source_index=30, target_index=1))
    state.pending_consolidations.append(pre.PendingConsolidation(source_index=0, target_index=31))
    run_epochs(chain, F + 4, registered)
    before, after = chain.pre_fork_state, chain.upgraded_state
    # The upgrade itself creates and destroys nothing
    assert claims(after) == claims(before), (claims(before), claims(after))
    assert len(after.pending_deposits) == len(before.pending_deposits)
    assert list(after.pending_partial_withdrawals) == list(before.pending_partial_withdrawals)
    # A deposit for a new validator is still a claim four epochs later:
    # pending, or held by a validator that pays out to its address. A deposit
    # for an existing validator is credited to it when dequeued.
    end = chain.state
    for _pubkey, cred in deposits[2:]:
        if any(bytes(d.withdrawal_credentials) == bytes(cred) for d in end.pending_deposits):
            continue
        holders = [
            i
            for i, v in enumerate(end.validators)
            if bytes(cred)[:1] != bytes(pre.BLS_WITHDRAWAL_PREFIX)
            and bytes(v.execution_address) == bytes(cred)[12:]
        ]
        assert holders, ("deposit lost", bytes(cred)[:1].hex())


def test_frozen_claims_unchanged_by_queues():
    """
    A frozen validator's claim is not changed by a partial-withdrawal sweep or
    by being a consolidation target.
    """
    registered = list(range(24))
    chain = make_chain(registered)
    pre = chain.pre
    for i in (0, 40, 41):
        chain.state.validators[i].withdrawal_credentials = compounding(pre, bytes([i]) * 20)
    chain.run((F - 1) * S)
    state = chain.state
    state.balances[40] += 3 * ETH
    state.pending_partial_withdrawals.append(
        pre.PendingPartialWithdrawal(validator_index=40, amount=2 * ETH, withdrawable_epoch=F)
    )
    state.pending_consolidations.append(pre.PendingConsolidation(source_index=0, target_index=41))
    run_epochs(chain, F + 4, registered)
    up, end = chain.upgraded_state, chain.state
    claim = lambda st, i: int(st.balances[i])  # noqa: E731
    # The partial withdrawal is not paid from a frozen validator
    if PROFILE == "freeze":
        assert claim(end, 40) == claim(up, 40)
    # The live source's stake is not lost into the frozen target: the sum is kept
    assert claim(end, 0) + claim(end, 41) >= claim(up, 0) + claim(up, 41) - 2 * ETH


# 8. Registrations whose last write is after the finalized slot


def test_late_registration_is_dropped():
    registered = list(range(16))
    chain = make_chain(registered)
    late = 20
    reg = set(registered)
    chain.run((F - 1) * S + 2, voters=None)
    finalized_slot = chain.pre.compute_start_slot_at_epoch(chain.state.finalized_checkpoint.epoch)
    chain.register([late], slot=chain.state.slot)
    assert chain.state.slot > finalized_slot
    chain.run((F + 2) * S, voters=lambda s: None if s < F * S else reg)
    assert late not in live_set(chain)
    assert is_frozen(chain, chain.state.validators[late])


def test_registration_exactly_at_finalized_slot_counts():
    registered = list(range(16))
    chain = make_chain(registered)
    edge = 20
    chain.run(F * S - 1)
    finalized_slot = chain.pre.compute_start_slot_at_epoch(chain.state.finalized_checkpoint.epoch)
    chain.register([edge], slot=finalized_slot)
    reg = set(registered) | {edge}
    chain.run((F + 2) * S, voters=lambda s: None if s < F * S else reg)
    assert edge in live_set(chain)


# 9. Live set cap (V-early only)


@pytest.mark.skipif(PROFILE != "freeze", reason="LIVE_VALIDATOR_LIMIT is V-early only")
def test_live_set_capped_by_effective_balance_then_index():
    limit = 10
    balances = [32 * ETH] * N
    for i in (7, 9, 11):
        balances[i] = 64 * ETH
    chain = Chain(balances, fork_epoch=F, extra_config={"LIVE_VALIDATOR_LIMIT": limit})
    for i in (7, 9, 11):
        chain.state.validators[i].withdrawal_credentials = compounding(chain.pre)
    registered = list(range(16))
    chain.register(registered)
    expected = {7, 9, 11} | set(sorted(set(registered) - {7, 9, 11})[: limit - 3])
    run_epochs(chain, F + 3, expected)
    assert live_set(chain) == expected
    # Registrants above the limit are frozen before the F and F+1 duties
    # are drawn, so none of them proposes or sits on a PTC
    proposers, ptc = lookahead_duties(chain)
    assert proposers <= expected, proposers - expected
    assert ptc <= expected, ptc - expected
    for i in set(registered) - expected:
        assert is_frozen(chain, chain.state.validators[i])
    assert chain.state.finalized_checkpoint.epoch >= F + 1


# 10. Restart convergence


def test_restart_from_ssz_snapshot_converges():
    registered = range(16)
    reference = make_chain(registered)
    run_epochs(reference, F + 3, registered)
    blocks = reference.blocks
    for snapshot_slot in (F * S - 3, F * S + 5):
        node = make_chain(registered)
        reg = set(registered)
        node.run(snapshot_slot, voters=lambda s, reg=reg: None if s < F * S else reg)
        spec = node.spec
        node.state = spec.BeaconState.decode_bytes(node.state.encode_bytes())
        for signed in blocks:
            if signed.message.slot > node.state.slot:
                node.apply(signed)
        assert node.state.hash_tree_root() == reference.state.hash_tree_root()


@pytest.mark.xfail(
    reason="pre-existing: Gloas get_head from a non-genesis anchor raises KeyError in "
    "get_parent_payload_status (anchor's parent not in store); same on a pure Heze chain",
    raises=KeyError,
    strict=True,
)
def test_restart_from_first_pq_finalized_checkpoint_fork_choice():
    registered = range(16)
    reference = make_chain(registered)
    states = {}

    def on_slot(c):
        states[int(c.state.slot)] = c.state.copy()

    reg = set(registered)
    reference.run((F + 4) * S, voters=lambda s: None if s < F * S else reg, on_slot=on_slot)
    spec = reference.post
    anchor_slot = F * S
    anchor_block = next(b for b in reference.blocks if b.message.slot == anchor_slot).message
    anchor_state = states[anchor_slot]
    store = spec.get_forkchoice_store(anchor_state, anchor_block)
    for signed in reference.blocks:
        if signed.message.slot <= anchor_slot:
            continue
        time = spec.compute_time_at_slot_ms(store.genesis_time_ms, signed.message.slot)
        spec.on_tick(store, time) if hasattr(spec, "on_tick") else None
        spec.on_block(store, signed)
    head = spec.get_head(store)
    head_root = head.root if hasattr(head, "root") else head
    assert head_root == reference.blocks[-1].message.hash_tree_root()
    assert store.finalized_checkpoint.epoch >= F + 1


# 11. Real cryptography


def test_real_xmss_finality_run():
    registered = range(16)
    with crypto(real_xmss=True):
        chain = make_chain(registered)
        run_epochs(chain, F + 3, registered)
    assert chain.state.finalized_checkpoint.epoch >= F + 1


def test_real_xmss_block_signed_by_wrong_key_rejected():
    registered = range(16)
    chain = make_chain(registered)
    run_epochs(chain, F + 1, registered)
    with crypto(real_xmss=True):
        signed = chain.build_block(chain.state.slot + 1)
        other = (int(signed.message.proposer_index) + 1) % 16
        spec = chain.post
        work, _, _ = chain.advance(chain.state.copy(), signed.message.slot)
        forged = chain.sign(spec, work, signed.message, signer=other)
        assert not spec.verify_block_signature(work, forged)
        assert spec.verify_block_signature(work, signed)


@pytest.mark.xfail(
    TARGET == "izar" and PROFILE == "exit",
    reason="known gap: bare upstream Izar does not verify attestation signatures",
    strict=True,
)
def test_real_xmss_bad_attestation_signature_rejected():
    """
    A block whose attestation carries one corrupted XMSS signature is invalid.
    Without a signature field (bare upstream Izar) nothing can be checked.
    """
    registered = range(16)
    chain = make_chain(registered)
    run_epochs(chain, F + 1, registered)
    chain.queue_votes(set(registered))

    if not has_attestation_signatures(chain.post):
        pytest.fail("post-fork attestations carry no signatures to verify")

    def corrupt(spec, work, block):
        att = block.body.attestations[0]
        sig = bytes(att.signature[0])
        att.signature[0] = spec.XMSSSignature(sig[:100] + bytes([sig[100] ^ 1]) + sig[101:])

    with crypto(real_xmss=True):
        # The unmodified block is valid
        chain.build_block(chain.state.slot + 1)
        with pytest.raises(AssertionError):
            chain.build_block(chain.state.slot + 1, mutate=corrupt)
