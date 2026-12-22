"""
Izar keeps the Heze ``Validator`` record and holds each validator's XMSS public
key, VRF root and maximum effective balance in ``state.validator_pq_keys`` and
``state.max_effective_balances``. These tests upgrade Heze states with the Izar
spec and call its functions directly. Izar has no test runner of its own, so
they generate no reference vectors.
"""

import importlib

import pytest

from eth_consensus_specs.test.helpers.genesis import create_genesis_state

F = 6
REGISTERED, UNREGISTERED, ETH1, SIGNER, OTHER_SIGNER = 0, 1, 2, 3, 4
SIGNER_SEED = (7).to_bytes(32, "big")
OTHER_SEED = (8).to_bytes(32, "big")
GWEI_PER_ETH = 10**9


@pytest.fixture
def specs(request):
    preset = request.node.callspec.params["preset"]
    heze = importlib.import_module(f"eth_consensus_specs.heze.{preset}")
    izar = importlib.import_module(f"eth_consensus_specs.izar.{preset}")
    return heze, izar


def address(index):
    return bytes([index + 1]) * 20


def pq_data(izar, index):
    """
    A 40-byte XMSS public key and a 40-byte VRF root for ``index``. The two
    signers get keys they can sign with.
    """
    if index == SIGNER:
        pubkey = izar.xmss.SkToPk(SIGNER_SEED)
    elif index == OTHER_SIGNER:
        pubkey = izar.xmss.SkToPk(OTHER_SEED)
    else:
        pubkey = (index + 1).to_bytes(2, "little") * 20
    return bytes(pubkey) + (index + 1).to_bytes(2, "big") * 20


def heze_chain(heze, izar, unregistered=(UNREGISTERED,), thresholds=None):
    """
    A Heze state at the start of epoch F. Every validator has 0x02 credentials,
    except ETH1 with 0x01, and registered for itself at slot 1, finalized,
    except ``unregistered``.
    """
    thresholds = thresholds or {}
    count = max(64, 4 * heze.SLOTS_PER_EPOCH)
    state = create_genesis_state(
        heze, [heze.MIN_ACTIVATION_BALANCE] * count, heze.MIN_ACTIVATION_BALANCE
    )
    for index in range(count):
        prefix = (
            heze.ETH1_ADDRESS_WITHDRAWAL_PREFIX
            if index == ETH1
            else heze.COMPOUNDING_WITHDRAWAL_PREFIX
        )
        state.validators[index].withdrawal_credentials = prefix + b"\x00" * 11 + address(index)
        if index not in unregistered:
            state.validator_pq_registrations.append(
                heze.ValidatorPQRegistration(
                    validator_index=index,
                    pq_data=pq_data(izar, index),
                    target_index=index,
                    sweep_threshold=thresholds.get(index, 32),
                    slot=1,
                )
            )
    heze.process_slots(state, heze.compute_start_slot_at_epoch(F))
    state.finalized_checkpoint = heze.Checkpoint(epoch=F - 2, root=heze.Root())
    return state


def assert_lists_match_registry(state):
    assert len(state.validator_pq_keys) == len(state.validators)
    assert len(state.max_effective_balances) == len(state.validators)
    assert len(state.balances) == len(state.validators)


def jump_to_epoch(izar, state, epoch):
    """
    Move ``state`` to the start of ``epoch`` without processing the epochs in
    between, keeping its attesting sets, so that requests from validators that
    have been active for ``SHARD_COMMITTEE_PERIOD`` epochs can be tested.
    """
    current = izar.get_attesting_set(state, izar.get_current_epoch(state))
    state.slot = izar.compute_start_slot_at_epoch(epoch)
    for offset in (-1, 0, 1):
        state.attesting_sets[(epoch + offset) % izar.ATTESTING_SET_EPOCHS] = izar.AttestingSet(
            epoch=epoch + offset,
            core=current.core,
            orbit=current.orbit,
            orbit_candidate_count=current.orbit_candidate_count,
        )


def xmss_deposit(izar, pubkey, vrf_root, credentials, amount):
    return izar.PendingDeposit(
        pubkey=izar.XMSS_DEPOSIT_PREFIX + pubkey,
        withdrawal_credentials=credentials,
        amount=amount,
        signature=bytes(vrf_root) + b"\x00" * 56,
        slot=0,
    )


def test_upgrade_keeps_validator_records(specs):
    """
    A validator the upgrade does not exit keeps its record, byte for byte, so
    its hash tree root is the same in Heze and Izar. With every validator
    registered and none exiting, the whole registry root is the same.
    """
    heze, izar = specs
    pre = heze_chain(heze, izar, unregistered=())

    post = izar.upgrade_to_izar(pre.copy())

    for index in (REGISTERED, ETH1, SIGNER):
        assert post.validators[index].encode_bytes() == pre.validators[index].encode_bytes()
        assert post.validators[index].hash_tree_root() == pre.validators[index].hash_tree_root()
    assert post.validators.hash_tree_root() == pre.validators.hash_tree_root()
    assert_lists_match_registry(post)


def test_upgrade_fills_the_lists(specs):
    """
    A registered validator gets its registered key, VRF root and sweep
    threshold. An unregistered one gets keys derived from its BLS public key
    and the Electra maximum of its credentials, and is exited in its record.
    The upgrade does not change the Heze state it reads.
    """
    heze, izar = specs
    pre = heze_chain(heze, izar, unregistered=(UNREGISTERED, ETH1), thresholds={REGISTERED: 100})
    before = pre.hash_tree_root()

    post = izar.upgrade_to_izar(pre)

    assert pre.hash_tree_root() == before
    data = pq_data(izar, REGISTERED)
    assert post.validator_pq_keys[REGISTERED].pubkey == data[:40]
    assert post.validator_pq_keys[REGISTERED].vrf_root == data[40:]
    assert post.max_effective_balances[REGISTERED] == 100 * GWEI_PER_ETH
    for index, maximum in ((UNREGISTERED, 2048), (ETH1, 32)):
        bls_pubkey = pre.validators[index].pubkey
        assert post.validator_pq_keys[index].pubkey == izar.compute_legacy_xmss_pubkey(bls_pubkey)
        assert post.validator_pq_keys[index].vrf_root == izar.compute_legacy_vrf_root(bls_pubkey)
        assert post.max_effective_balances[index] == maximum * GWEI_PER_ETH
        assert post.validators[index].pubkey == bls_pubkey
        assert post.validators[index].exit_epoch == F


def test_upgrade_threshold_out_of_range_uses_the_credentials(specs):
    """
    A registered threshold outside the allowed range falls back to the Electra
    maximum of the credentials, 32 ETH for 0x01 and 2,048 ETH for 0x02.
    """
    heze, izar = specs
    pre = heze_chain(heze, izar, thresholds={REGISTERED: 31, ETH1: 8193})

    post = izar.upgrade_to_izar(pre)

    assert post.max_effective_balances[REGISTERED] == 2048 * GWEI_PER_ETH
    assert post.max_effective_balances[ETH1] == 32 * GWEI_PER_ETH


def test_upgrade_consolidations_fill_up_to_the_target_threshold(specs):
    """
    A consolidation at the upgrade moves as much of the source's balance as
    fits below the target's threshold from the new list. A consolidation into
    an unregistered target moves nothing.
    """
    heze, izar = specs
    target, source, unregistered_source = 10, 11, 12
    pre = heze_chain(heze, izar, thresholds={target: 40})
    for source_index, target_index in ((source, target), (unregistered_source, UNREGISTERED)):
        pre.pending_consolidations.append(
            heze.PendingConsolidation(source_index=source_index, target_index=target_index)
        )

    post = izar.upgrade_to_izar(pre.copy())

    moved = 40 * GWEI_PER_ETH - pre.balances[target]
    assert post.balances[target] == 40 * GWEI_PER_ETH
    assert post.balances[source] == pre.balances[source] - moved
    assert post.balances[UNREGISTERED] == pre.balances[UNREGISTERED]
    assert post.balances[unregistered_source] == pre.balances[unregistered_source]
    assert post.validators[target].effective_balance == 40 * GWEI_PER_ETH


def test_new_deposit_appends_to_every_list(specs):
    """
    A deposit after the upgrade creates a validator whose record holds its XMSS
    key in deposit form and its credentials with the threshold bytes cleared.
    Its key, VRF root and requested threshold go to the new lists.
    """
    heze, izar = specs
    post = izar.upgrade_to_izar(heze_chain(heze, izar))
    count = len(post.validators)
    pubkey, vrf_root = b"\x5a" * 40, b"\xa5" * 40
    plain = izar.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x42" * 20
    requested = plain[:1] + (100).to_bytes(2, "little") + plain[3:]

    izar.apply_pending_deposit(
        post, xmss_deposit(izar, pubkey, vrf_root, requested, 64 * GWEI_PER_ETH)
    )

    assert_lists_match_registry(post)
    assert post.validators[count].pubkey == izar.XMSS_DEPOSIT_PREFIX + pubkey
    assert post.validators[count].withdrawal_credentials == plain
    assert post.validators[count].effective_balance == 64 * GWEI_PER_ETH
    assert post.validator_pq_keys[count] == izar.ValidatorPQKey(pubkey=pubkey, vrf_root=vrf_root)
    assert post.max_effective_balances[count] == 100 * GWEI_PER_ETH
    assert izar.get_execution_address(post.validators[count]) == b"\x42" * 20


def test_legacy_pending_deposit_creates_an_exited_validator(specs):
    """
    A pending deposit that still names a BLS key creates a validator under the
    key derived from it, which is exited. Its record holds the derived key in
    deposit form, not the BLS key, so record keys stay unique.
    """
    heze, izar = specs
    post = izar.upgrade_to_izar(heze_chain(heze, izar))
    count = len(post.validators)
    bls_pubkey = b"\xb1" + b"\x01" * 47
    credentials = izar.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x43" * 20
    deposit = izar.PendingDeposit(
        pubkey=bls_pubkey,
        withdrawal_credentials=credentials,
        amount=32 * GWEI_PER_ETH,
        signature=b"\x00" * 96,
        slot=0,
    )

    izar.apply_pending_deposit(post, deposit)

    assert_lists_match_registry(post)
    derived = izar.compute_deposit_pubkey(bls_pubkey, credentials)
    assert post.validator_pq_keys[count].pubkey == derived
    assert post.validators[count].pubkey == izar.XMSS_DEPOSIT_PREFIX + derived
    assert post.validators[count].exit_epoch == F


def test_top_up_finds_the_validator_by_its_xmss_key(specs):
    """
    A deposit naming a validator's XMSS key tops it up without changing the
    lists. A deposit request naming its BLS key is ignored, as in #6050.
    """
    heze, izar = specs
    post = izar.upgrade_to_izar(heze_chain(heze, izar))
    count = len(post.validators)
    key = post.validator_pq_keys[REGISTERED]
    keys_root = post.validator_pq_keys.hash_tree_root()
    maxima_root = post.max_effective_balances.hash_tree_root()
    balance = post.balances[REGISTERED]
    credentials = post.validators[REGISTERED].withdrawal_credentials

    izar.apply_pending_deposit(
        post, xmss_deposit(izar, key.pubkey, b"\x00" * 40, credentials, GWEI_PER_ETH)
    )
    izar.process_deposit_request(
        post,
        izar.DepositRequest(
            pubkey=post.validators[REGISTERED].pubkey,
            withdrawal_credentials=credentials,
            amount=GWEI_PER_ETH,
            signature=b"\x00" * 96,
            index=0,
        ),
    )

    assert len(post.validators) == count
    assert post.balances[REGISTERED] == balance + GWEI_PER_ETH
    assert post.validator_pq_keys.hash_tree_root() == keys_root
    assert post.max_effective_balances.hash_tree_root() == maxima_root
    assert len(post.pending_deposits) == 0


def test_threshold_request_updates_only_the_list(specs):
    """
    A sweep threshold request from the validator's execution address changes
    its entry in ``max_effective_balances`` and leaves the record as it is. A
    request from another address changes nothing.
    """
    heze, izar = specs
    post = izar.upgrade_to_izar(heze_chain(heze, izar))
    record_root = post.validators[REGISTERED].hash_tree_root()
    pubkey = post.validator_pq_keys[REGISTERED].pubkey
    before = post.max_effective_balances[REGISTERED]

    def request(source, threshold):
        izar.process_set_sweep_threshold_request(
            post,
            izar.SetSweepThresholdRequest(
                source_address=source,
                validator_pubkey=pubkey,
                threshold=threshold * GWEI_PER_ETH,
            ),
        )

    request(address(ETH1), 64)
    assert post.max_effective_balances[REGISTERED] == before

    request(address(REGISTERED), 100)
    assert post.max_effective_balances[REGISTERED] == 100 * GWEI_PER_ETH
    assert post.validators[REGISTERED].hash_tree_root() == record_root


def test_effective_balance_and_sweep_read_the_list(specs):
    """
    Effective balance updates cap at the threshold in the list, whatever the
    credential prefix, and the sweep withdraws the excess above it to the
    address in the credentials.
    """
    heze, izar = specs
    post = izar.upgrade_to_izar(heze_chain(heze, izar, thresholds={ETH1: 40, REGISTERED: 64}))
    post.balances[ETH1] = 45 * GWEI_PER_ETH
    post.balances[REGISTERED] = 50 * GWEI_PER_ETH

    izar.process_effective_balance_updates(post)

    assert post.validators[ETH1].effective_balance == 40 * GWEI_PER_ETH
    assert post.validators[REGISTERED].effective_balance == 50 * GWEI_PER_ETH

    post.next_withdrawal_validator_index = 0
    withdrawals, _, _ = izar.get_validators_sweep_withdrawals(post, 0, [])
    by_index = {withdrawal.validator_index: withdrawal for withdrawal in withdrawals}
    assert by_index[ETH1].amount == 5 * GWEI_PER_ETH
    assert by_index[ETH1].address == address(ETH1)
    assert REGISTERED not in by_index


def test_exits_find_the_validator_by_its_xmss_key(specs):
    """
    A voluntary exit request and a full-exit withdrawal request naming XMSS
    keys exit their validators. A withdrawal request naming a BLS key is
    ignored, as in #6050.
    """
    heze, izar = specs
    post = izar.upgrade_to_izar(heze_chain(heze, izar))
    jump_to_epoch(izar, post, F + izar.config.SHARD_COMMITTEE_PERIOD)
    bls_named = 20

    izar.process_voluntary_exit_request(
        post, izar.VoluntaryExitRequest(pubkey=post.validator_pq_keys[REGISTERED].pubkey)
    )
    for index, pubkey in (
        (ETH1, izar.XMSS_DEPOSIT_PREFIX + post.validator_pq_keys[ETH1].pubkey),
        (bls_named, post.validators[bls_named].pubkey),
    ):
        izar.process_withdrawal_request(
            post,
            izar.WithdrawalRequest(
                source_address=address(index),
                validator_pubkey=pubkey,
                amount=izar.FULL_EXIT_REQUEST_AMOUNT,
            ),
        )

    assert post.validators[REGISTERED].exit_epoch != izar.FAR_FUTURE_EPOCH
    assert post.validators[ETH1].exit_epoch != izar.FAR_FUTURE_EPOCH
    assert post.validators[bls_named].exit_epoch == izar.FAR_FUTURE_EPOCH


def test_signatures_are_checked_against_the_key_list(specs):
    """
    Block, proposer slashing header and attestation signatures verify against
    the XMSS key in ``validator_pq_keys``, and fail once that entry holds
    another key. The record's BLS key plays no part.
    """
    heze, izar = specs
    post = izar.upgrade_to_izar(heze_chain(heze, izar))
    signer_key = post.validator_pq_keys[SIGNER]
    assert signer_key.pubkey == izar.xmss.SkToPk(SIGNER_SEED)

    block = izar.BeaconBlock(slot=post.slot, proposer_index=SIGNER)
    block_root = izar.compute_signing_root(
        block, izar.get_domain(post, izar.DOMAIN_BEACON_PROPOSER)
    )
    signed_block = izar.SignedBeaconBlock(
        message=block, signature=izar.xmss_sign(SIGNER_SEED, 1, block_root)
    )

    data = izar.AttestationData(slot=post.slot, target=izar.Checkpoint(epoch=F))
    domain = izar.get_domain(post, izar.DOMAIN_BEACON_ATTESTER, F)
    attestation_root = izar.compute_signing_root(data, domain)
    attestation = izar.IndexedAttestation(
        attesting_indices=[SIGNER, OTHER_SIGNER],
        data=data,
        signature=[
            izar.xmss_sign(SIGNER_SEED, 2, attestation_root),
            izar.xmss_sign(OTHER_SEED, 2, attestation_root),
        ],
    )

    headers = []
    for leaf, body_root in ((3, b"\x01" * 32), (4, b"\x02" * 32)):
        header = izar.BeaconBlockHeader(slot=post.slot, proposer_index=SIGNER, body_root=body_root)
        header_root = izar.compute_signing_root(
            header, izar.get_domain(post, izar.DOMAIN_BEACON_PROPOSER)
        )
        headers.append(
            izar.SignedBeaconBlockHeader(
                message=header, signature=izar.xmss_sign(SIGNER_SEED, leaf, header_root)
            )
        )
    slashing = izar.ProposerSlashing(signed_header_1=headers[0], signed_header_2=headers[1])
    swapped = post.copy()
    swapped.validator_pq_keys[SIGNER] = swapped.validator_pq_keys[OTHER_SIGNER]

    slashed = post.copy()
    izar.process_proposer_slashing(slashed, slashing)
    assert slashed.validators[SIGNER].slashed
    with pytest.raises(AssertionError):
        izar.process_proposer_slashing(swapped, slashing)

    assert izar.verify_block_signature(post, signed_block)
    assert izar.is_valid_indexed_attestation(post, attestation)

    post.validators[SIGNER].pubkey = post.validators[REGISTERED].pubkey
    assert izar.verify_block_signature(post, signed_block)

    post.validator_pq_keys[SIGNER] = post.validator_pq_keys[OTHER_SIGNER]
    assert not izar.verify_block_signature(post, signed_block)
    assert not izar.is_valid_indexed_attestation(post, attestation)


def test_vrf_proof_is_checked_against_the_key_list(specs):
    """
    A RANDAO reveal is checked against the VRF root in ``validator_pq_keys``.
    """
    heze, izar = specs
    post = izar.upgrade_to_izar(heze_chain(heze, izar))
    slot = post.slot
    proof = [bytes([height]) * 40 for height in range(izar.VRF_TREE_DEPTH + 1)]
    root = izar.compute_vrf_leaf(proof[0], slot)
    for height in range(izar.VRF_TREE_DEPTH):
        if slot // 2**height % 2:
            root = izar.shake256(proof[height + 1] + root)
        else:
            root = izar.shake256(root + proof[height + 1])

    assert not izar.is_valid_vrf_proof(post, ETH1, slot, proof)
    post.validator_pq_keys[REGISTERED].vrf_root = root
    assert not izar.is_valid_vrf_proof(post, ETH1, slot, proof)
    post.validator_pq_keys[ETH1].vrf_root = root
    assert izar.is_valid_vrf_proof(post, ETH1, slot, proof)


def test_lists_keep_the_registry_length_across_epochs(specs):
    """
    The lists have as many entries as the registry after the upgrade, after
    deposits create validators, and after epoch processing.
    """
    heze, izar = specs
    post = izar.upgrade_to_izar(heze_chain(heze, izar))
    assert_lists_match_registry(post)
    count = len(post.validators)
    credentials = izar.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x44" * 20
    for index in range(3):
        izar.apply_pending_deposit(
            post,
            xmss_deposit(
                izar, bytes([index + 1]) * 40, b"\x00" * 40, credentials, 32 * GWEI_PER_ETH
            ),
        )
        assert len(post.validators) == count + index + 1
        assert_lists_match_registry(post)

    izar.process_slots(post, post.slot + 2 * izar.SLOTS_PER_EPOCH)

    assert_lists_match_registry(post)


def test_requests_naming_the_derived_key_find_unregistered_validators(specs):
    """
    An unregistered validator's entry in ``validator_pq_keys`` holds the XMSS
    key derived from its BLS key, and requests naming that key find it. As the
    upgrade exits it, a top-up waits until it is withdrawable and is then
    credited. If it were active, as in a design that froze it instead, the
    same lookup would let a request from its execution address exit it.
    """
    heze, izar = specs
    pre = heze_chain(heze, izar)
    post = izar.upgrade_to_izar(pre.copy())
    derived = izar.compute_legacy_xmss_pubkey(pre.validators[UNREGISTERED].pubkey)
    assert post.validator_pq_keys[UNREGISTERED].pubkey == derived
    count = len(post.validators)

    # A top-up naming the derived key is postponed, not a new validator
    credentials = post.validators[UNREGISTERED].withdrawal_credentials
    post.pending_deposits.append(
        xmss_deposit(izar, derived, b"\x00" * 40, credentials, GWEI_PER_ETH)
    )
    izar.process_pending_deposits(post)
    assert len(post.validators) == count
    assert len(post.pending_deposits) == 1

    # Once withdrawable, the same deposit tops it up
    balance = post.balances[UNREGISTERED]
    post.validators[UNREGISTERED].withdrawable_epoch = F
    izar.process_pending_deposits(post)
    assert post.balances[UNREGISTERED] == balance + GWEI_PER_ETH
    assert len(post.validators) == count

    # With the exit undone, a full-exit request naming the derived key exits it
    jump_to_epoch(izar, post, F + izar.config.SHARD_COMMITTEE_PERIOD)
    post.validators[UNREGISTERED].exit_epoch = izar.FAR_FUTURE_EPOCH
    post.validators[UNREGISTERED].withdrawable_epoch = izar.FAR_FUTURE_EPOCH
    izar.process_withdrawal_request(
        post,
        izar.WithdrawalRequest(
            source_address=address(UNREGISTERED),
            validator_pubkey=izar.XMSS_DEPOSIT_PREFIX + derived,
            amount=izar.FULL_EXIT_REQUEST_AMOUNT,
        ),
    )
    assert post.validators[UNREGISTERED].exit_epoch != izar.FAR_FUTURE_EPOCH
