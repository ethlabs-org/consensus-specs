"""
V-early gossip across the upgrade: every node subscribes to every attestation
subnet, blocks over the signature bounds are rejected on gossip, and the votes
and payload timeliness messages of frozen validators are rejected.
"""

import pytest

from eth_consensus_specs.test.context import (
    spec_test,
    with_custom_state,
    with_phases,
    with_presets,
    with_state,
)
from eth_consensus_specs.test.helpers.attestations import build_attestation_data
from eth_consensus_specs.test.helpers.block import sign_block
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR, MINIMAL
from eth_consensus_specs.test.helpers.gossip import get_seen, run_validate_gossip
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.signatures import sign
from eth_consensus_specs.test.izar.test_v_early import (
    activation_threshold,
    FORK_EPOCH,
    get_izar_spec,
    v_early_balances,
)
from eth_consensus_specs.test.izar.test_v_early_fork_choice import (
    block_at,
    setup_v_early_store,
    tick_to,
)


def setup_fork_block(spec, phases, state):
    """
    Import a block at the first slot of the upgrade epoch on the Heze genesis.
    Return the Izar spec, the store, the signed block, its post-state, the live
    validators and the time of its slot.
    """
    # The payload timeliness committee reads the Gloas fork epoch
    izar_spec, store, _, live = setup_v_early_store(
        spec, phases, state, GLOAS_FORK_EPOCH=0, HEZE_FORK_EPOCH=0
    )
    fork_slot = izar_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    tick_to(izar_spec, store, fork_slot)
    signed, post_state = block_at(spec, izar_spec, state, fork_slot)
    izar_spec.on_block(store, signed)
    assert izar_spec.get_head(store).root == signed.message.hash_tree_root()
    time_ms = izar_spec.compute_time_at_slot_ms(store.genesis_time_ms, fork_slot)
    return izar_spec, store, signed, post_state, live, time_ms


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@spec_test
@with_state
def test_every_node_subscribes_to_every_attestation_subnet(spec, phases, state):
    izar_spec = get_izar_spec(phases)
    every_subnet = list(range(izar_spec.config.ATTESTATION_SUBNET_COUNT))
    for node_id in (0, 1, 2**255 + 12345, 2**256 - 1):
        for epoch in (FORK_EPOCH, FORK_EPOCH + izar_spec.config.EPOCHS_PER_SUBNET_SUBSCRIPTION):
            subnets = izar_spec.compute_subscribed_subnets(
                izar_spec.NodeID(node_id), izar_spec.Epoch(epoch)
            )
            assert sorted(subnets) == every_subnet


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=v_early_balances, threshold_fn=activation_threshold)
@spec_test
def test_block_gossip_checks_attestation_signature_counts(spec, phases, state):
    """
    A block whose attester slashings carry one more signature than
    ``MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK`` is rejected on gossip,
    before any of its operations is processed. At the bound it passes.
    """
    izar_spec, store, _ = setup_v_early_store(spec, phases, state)[:3]
    fork_slot = izar_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    tick_to(izar_spec, store, fork_slot)
    signed, post_state = block_at(spec, izar_spec, state, fork_slot)
    time_ms = izar_spec.compute_time_at_slot_ms(store.genesis_time_ms, fork_slot)
    limit = int(izar_spec.MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK)

    def with_slashing_signatures(count):
        block = signed.message.copy()
        data = izar_spec.AttestationData(slot=fork_slot)
        block.body.attester_slashings = [
            izar_spec.AttesterSlashing(
                attestation_1=izar_spec.IndexedAttestation(
                    attesting_indices=list(range(count // 2)), data=data
                ),
                attestation_2=izar_spec.IndexedAttestation(
                    attesting_indices=list(range(count - count // 2)), data=data
                ),
            )
        ]
        return sign_block(izar_spec, post_state, block, block.proposer_index)

    def validate(signed_block):
        return run_validate_gossip(
            izar_spec,
            seen=get_seen(izar_spec),
            store=store,
            signed_beacon_block=signed_block,
            current_time_ms=time_ms,
        )

    assert validate(signed) == ("valid", None)
    assert validate(with_slashing_signatures(limit)) == ("valid", None)
    assert validate(with_slashing_signatures(limit + 1)) == (
        "reject",
        "too many attestation signatures",
    )


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=v_early_balances, threshold_fn=activation_threshold)
@spec_test
def test_attestation_gossip_against_live_set(spec, phases, state):
    """
    A live committee member's XMSS vote for the upgrade epoch is valid. The vote
    of a frozen validator is rejected, as are a bad signature and one of the
    wrong length, and a vote for the epoch before the upgrade is ignored.
    """
    izar_spec, store, signed, post_state, live, time_ms = setup_fork_block(spec, phases, state)
    slot = signed.message.slot
    committee_index = izar_spec.CommitteeIndex(0)
    committee = izar_spec.get_beacon_committee(post_state, slot, committee_index)
    assert len(committee) > 0
    assert set(committee) <= live
    frozen = next(i for i in range(len(post_state.validators)) if i not in live)
    assert izar_spec.is_frozen_validator(post_state.validators[frozen])

    data = build_attestation_data(
        izar_spec, post_state, slot, committee_index, signed.message.hash_tree_root()
    )
    domain = izar_spec.get_domain(post_state, izar_spec.DOMAIN_BEACON_ATTESTER, FORK_EPOCH)
    signing_root = izar_spec.compute_signing_root(data, domain)
    committees_per_slot = izar_spec.get_committee_count_per_slot(post_state, FORK_EPOCH)
    subnet_id = izar_spec.compute_subnet_for_attestation(committees_per_slot, slot, committee_index)

    def vote(attester_index, attestation_data=data, root=signing_root):
        return izar_spec.SingleAttestation(
            committee_index=committee_index,
            attester_index=attester_index,
            data=attestation_data,
            signature=sign(izar_spec, privkeys[attester_index], root),
        )

    def validate(attestation):
        return run_validate_gossip(
            izar_spec,
            seen=get_seen(izar_spec),
            store=store,
            attestation=attestation,
            current_time_ms=time_ms,
            subnet_id=subnet_id,
            block_payload_statuses={},
        )

    assert validate(vote(committee[0])) == ("valid", None)
    assert validate(vote(frozen)) == ("reject", "attester is not a member of the committee")

    other_data = data.copy()
    other_data.index = 1
    other_root = izar_spec.compute_signing_root(other_data, domain)
    assert validate(vote(committee[0], root=other_root)) == (
        "reject",
        "invalid attestation signature",
    )

    # A signature is exactly XMSS_SIGNATURE_SIZE (= 2,264) bytes
    assert izar_spec.XMSS_SIGNATURE_SIZE == 2264
    encoded = vote(committee[0]).encode_bytes()
    for wrong_length in (encoded[:-1], encoded + b"\x00"):
        with pytest.raises(ValueError, match="SingleAttestation spans"):
            izar_spec.SingleAttestation.decode_bytes(wrong_length)

    pre_data = data.copy()
    pre_data.target = izar_spec.Checkpoint(epoch=FORK_EPOCH - 1, root=data.target.root)
    assert validate(vote(committee[0], attestation_data=pre_data)) == (
        "ignore",
        "attestation epoch is before the izar upgrade",
    )


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=v_early_balances, threshold_fn=activation_threshold)
@spec_test
def test_payload_attestation_gossip_rejects_frozen_validator(spec, phases, state):
    """
    The payload timeliness committee of the upgrade epoch is drawn from the
    live validators, so a member's message is valid and a frozen validator's
    is rejected.
    """
    izar_spec, store, signed, post_state, live, time_ms = setup_fork_block(spec, phases, state)
    slot = signed.message.slot
    ptc = list(izar_spec.get_ptc(post_state, slot))
    assert set(ptc) <= live
    frozen = next(i for i in range(len(post_state.validators)) if i not in live)

    data = izar_spec.PayloadAttestationData(
        beacon_block_root=signed.message.hash_tree_root(),
        slot=slot,
        payload_present=True,
        blob_data_available=True,
    )
    domain = izar_spec.get_domain(post_state, izar_spec.DOMAIN_PTC_ATTESTER, FORK_EPOCH)
    signing_root = izar_spec.compute_signing_root(data, domain)

    def validate(validator_index):
        message = izar_spec.PayloadAttestationMessage(
            validator_index=validator_index,
            data=data,
            signature=sign(izar_spec, privkeys[validator_index], signing_root),
        )
        return run_validate_gossip(
            izar_spec,
            seen=get_seen(izar_spec),
            store=store,
            payload_attestation_message=message,
            current_time_ms=time_ms,
        )

    assert validate(ptc[0]) == ("valid", None)
    assert validate(frozen) == (
        "reject",
        "validator is not in the payload timeliness committee",
    )
