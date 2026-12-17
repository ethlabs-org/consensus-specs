"""
A FULL V-early transition fixture for clients: every block from slot 2 to the
last slot of F + 2 builds on a FULL parent whose envelope was delivered, the
slot F - 1 Heze payload's requests cross the upgrade in the first Izar block,
and a frozen validator registers late, from an envelope at slot 13.

Same setup as the EMPTY fixture: minimal, F = 2, 32 validators, the 16 even
ones registered at slot 0 (here with 0x01 credentials), the 16 odd ones at
1,024 ETH with 0x02 credentials.

Crypto: real BLS for every Heze signature (blocks, RANDAO reveals,
envelopes, the deposit request); real XMSS for every Izar signature; real
VRF proofs. Payload block hashes come from the RLP/keccak helper. The
execution engine is a no-op.

With ``FULL_FIXTURE_DIR`` set, the run is written there. Run with:

    FULL_FIXTURE_DIR=$PWD/izar-full-fixture REPLAY_PROFILE=freeze \\
        uv run pytest -q tests/core/pyspec/eth_consensus_specs/test/replay/test_full_fixture.py
"""

import json
import os
from pathlib import Path

import pytest
import snappy
import yaml

from eth_consensus_specs.test.helpers.deposits import prepare_deposit_request
from eth_consensus_specs.test.helpers.keys import get_vrf_root, pubkeys, xmss_pubkeys
from eth_consensus_specs.test.replay.cross_fork import CrossForkNode, Recorder
from eth_consensus_specs.test.replay.harness import Chain, crypto, PROFILE
from eth_consensus_specs.utils.ssz.ssz_impl import serialize

ETH = 10**9
F = 2
S = 8
N = 32
LIVE = list(range(0, N, 2))
LATE = 1  # frozen validator that registers late
LATE_REQUEST_SLOT = 13  # in the envelope of this slot, recorded by the next block
CROSSING_SLOT = F * S - 1  # its payload's requests cross the upgrade
LAST_SLOT = (F + 3) * S - 1
# Optional top-ups: deposits naming existing validators' BLS keys, before the
# fork (still pending at F) and after it. Off by default, so the first FULL
# fixture reproduces byte for byte.
TOPUPS = os.environ.get("REPLAY_FIXTURE_TOPUPS") == "1"
TOPUP_PRE_SLOT = 10  # payload slot; validators 3 (frozen) and 2 (live)
TOPUP_POST_SLOT = 20  # payload slot; validator 5 (frozen)
GENESIS_FORKS = ["ALTAIR", "BELLATRIX", "CAPELLA", "DENEB", "ELECTRA", "FULU", "GLOAS", "HEZE"]


def hexs(value):
    return "0x" + bytes(value).hex()


def checkpoint(value):
    return {"epoch": int(value.epoch), "root": hexs(value.root)}


def plain(value):
    if isinstance(value, (bytes, bytearray)) or type(value).__name__.startswith(
        ("Bytes", "Root", "XMSS", "VRF", "BLS", "Hash", "Execution")
    ):
        return hexs(value)
    if isinstance(value, bool) or type(value).__name__ == "Boolean":
        return bool(value)
    if isinstance(value, int):
        return int(value)
    if list(getattr(type(value), "model_fields", {})) == ["data"]:
        return [plain(item) for item in value]
    if hasattr(type(value), "model_fields"):
        return {name: plain(getattr(value, name)) for name in type(value).model_fields}
    return [plain(item) for item in value]


def address(index):
    return bytes([0x10 + index]) * 20


def build_chain():
    balances = [32 * ETH if i % 2 == 0 else 1024 * ETH for i in range(N)]
    chain = Chain(balances, fork_epoch=F)
    pre = chain.pre
    for i in LIVE:
        chain.state.validators[i].withdrawal_credentials = (
            pre.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + address(i)
        )
    chain.register(LIVE, slot=0)
    late = chain.state.validators[LATE]
    assert pre.has_compounding_withdrawal_credential(late)
    chain.requests_at[LATE_REQUEST_SLOT] = pre.ExecutionRequests(
        validator_pq_registrations=[
            pre.ValidatorPQRegistrationRequest(
                source_address=late.withdrawal_credentials[12:],
                validator_pubkey=late.pubkey,
                pq_data=xmss_pubkeys[LATE] + get_vrf_root(LATE),
                sweep_threshold=0,
            )
        ]
    )
    # A deposit for a new validator, BLS-signed, in the last Heze payload
    chain.requests_at[CROSSING_SLOT] = pre.ExecutionRequests(
        deposits=[
            prepare_deposit_request(
                pre, N, pre.MIN_ACTIVATION_BALANCE, pubkey=pubkeys[N], signed=True
            )
        ]
    )
    if TOPUPS:
        chain.requests_at[TOPUP_PRE_SLOT] = pre.ExecutionRequests(
            deposits=[
                prepare_deposit_request(pre, i, ETH, pubkey=pubkeys[i], signed=True) for i in (3, 2)
            ]
        )
        post = chain.post
        heze_deposits = pre.DepositRequests(
            data=[prepare_deposit_request(pre, 5, ETH, pubkey=pubkeys[5], signed=True)]
        )
        chain.requests_at[TOPUP_POST_SLOT] = post.ExecutionRequests(
            deposits=post.ssz_deserialize(post.DepositRequests, pre.ssz_serialize(heze_deposits))
        )
    chain.full_pre_fork = set(range(1, F * S))
    chain.full_payloads = True
    return chain


@pytest.mark.skipif(PROFILE != "freeze", reason="V-early rules only")
def test_full_transition_fixture():
    with crypto(real_xmss=True, real_bls=True):
        chain = build_chain()
        chain.run(LAST_SLOT, voters=lambda s: set() if s < F * S else set(LIVE))
        pre, post = chain.pre, chain.post
        envelopes = {slot: chain.envelope(slot) for slot in sorted(chain.payloads)}
        anchor_state = chain.genesis_state.copy()
        anchor_block = pre.BeaconBlock(state_root=anchor_state.hash_tree_root())
        anchor_block.body.signed_execution_payload_bid.message = (
            anchor_state.latest_execution_payload_bid
        )
        assert anchor_block.hash_tree_root() == chain.blocks[0].message.parent_root

        # A node follows from genesis: each block at the start of its slot,
        # then its envelope in the same slot
        recorder = Recorder()
        per_block, per_envelope = [], []
        with recorder.active():
            node = CrossForkNode(chain, anchor_state, anchor_block)
            store = node.store
            for signed in chain.blocks:
                slot = int(signed.message.slot)
                recorder.label = "pre" if slot < F * S else "post"
                node.on_block(signed)
                spec = node.spec_for_slot(slot)
                for att in signed.message.body.attestations:
                    spec.on_attestation(store, att, is_from_block=True)
                root = signed.message.hash_tree_root()
                state = chain.post_block_states[slot]
                head = node.post.get_head(store)
                bid = signed.message.body.signed_execution_payload_bid.message
                parent_full = bool(
                    slot > 1
                    and bid.parent_block_hash
                    == chain.post_block_states[slot - 1].latest_execution_payload_bid.block_hash
                )
                per_block.append(
                    {
                        "slot": slot,
                        "fork": "heze" if slot < F * S else "izar",
                        "block_root": hexs(root),
                        "parent_payload": "FULL" if parent_full else "EMPTY",
                        "head_root": hexs(head.root),
                        "head_payload_status": int(head.payload_status),
                        "post_state_root": hexs(state.hash_tree_root()),
                        "state_justified": checkpoint(state.current_justified_checkpoint),
                        "state_finalized": checkpoint(state.finalized_checkpoint),
                        "store_justified": checkpoint(store.justified_checkpoint),
                        "store_finalized": checkpoint(store.finalized_checkpoint),
                        "proposer_index": int(signed.message.proposer_index),
                        "attesting_signatures": sum(
                            len(a.signature)
                            for a in signed.message.body.attestations
                            if slot >= F * S
                        ),
                        "parent_execution_requests_root": hexs(
                            signed.message.body.parent_execution_requests.hash_tree_root()
                        ),
                    }
                )
                assert head.root == root
                if slot in envelopes:
                    recorder.label = "envelope_pre" if slot < F * S else "envelope_post"
                    node.on_envelope(envelopes[slot], at_slot=slot)
                    head = node.post.get_head(store)
                    env = envelopes[slot].message
                    per_envelope.append(
                        {
                            "slot": slot,
                            "fork": "heze" if slot < F * S else "izar",
                            "beacon_block_root": hexs(env.beacon_block_root),
                            "envelope_root": hexs(env.hash_tree_root()),
                            "payload_block_hash": hexs(env.payload.block_hash),
                            "execution_requests_root": hexs(
                                env.execution_requests.hash_tree_root()
                            ),
                            "post_state_root": hexs(state.hash_tree_root()),
                            "post_state_note": "unchanged: a payload is applied by the next block",
                            "head_root": hexs(head.root),
                            "head_payload_status": int(head.payload_status),
                            "store_justified": checkpoint(store.justified_checkpoint),
                            "store_finalized": checkpoint(store.finalized_checkpoint),
                        }
                    )

    by_slot = {e["slot"]: e for e in per_block}
    # Every block from slot 2 builds on a FULL parent, across the upgrade too
    assert all(by_slot[s]["parent_payload"] == "FULL" for s in range(2, LAST_SLOT + 1))
    assert by_slot[1]["parent_payload"] == "EMPTY"
    # The deposit in the slot F-1 payload crosses the upgrade in block F
    f_block = next(b for b in chain.blocks if b.message.slot == F * S).message
    assert len(f_block.body.parent_execution_requests.deposits) == 1
    before = chain.post_block_states[F * S - 1]
    after = chain.post_block_states[F * S]
    assert len(after.pending_deposits) == len(before.pending_deposits) + 1
    # The late registration is recorded at slot 14, is not finalized at F,
    # so its validator is frozen, and its record survives the upgrade
    up = chain.upgraded_state
    late_records = [r for r in up.validator_pq_registrations if int(r.validator_index) == LATE]
    assert [int(r.slot) for r in late_records] == [LATE_REQUEST_SLOT + 1]
    live = sorted(i for i, v in enumerate(up.validators) if not post.is_frozen_validator(v))
    frozen = sorted(i for i, v in enumerate(up.validators) if post.is_frozen_validator(v))
    assert live == LIVE
    assert LATE in frozen
    topups = {}
    if TOPUPS:
        # A deposit naming a validator's BLS key is queued for that validator's
        # key: its registered XMSS key if live, else the key derived from its
        # BLS key. Expected values come from the keys, not from the spec.
        def deposit_key(index):
            if index in LIVE:
                return b"\x00" * 8 + bytes(xmss_pubkeys[index])
            return b"\x00" * 8 + bytes(post.compute_legacy_xmss_pubkey(pubkeys[index]))

        at_fork = [bytes(d.pubkey) for d in up.pending_deposits]
        for index in (3, 2):
            assert deposit_key(index) in at_fork, index
        f_post = chain.post_block_states[TOPUP_POST_SLOT + 1]
        queued = [bytes(d.pubkey) for d in f_post.pending_deposits]
        assert queued[-1] == deposit_key(5)
        topups = {
            "pre_fork_payload_slot": TOPUP_PRE_SLOT,
            "post_fork_payload_slot": TOPUP_POST_SLOT,
            "expected_pending_pubkeys": {i: hexs(deposit_key(i)) for i in (3, 2, 5)},
            "pending_deposits_root_at_fork": hexs(up.pending_deposits.hash_tree_root()),
            "pending_deposits_root_after_post_fork_topup": hexs(
                f_post.pending_deposits.hash_tree_root()
            ),
        }
    # F is justified at the end of F and finalized at the end of F + 1
    assert by_slot[(F + 1) * S]["state_justified"]["epoch"] == F
    assert by_slot[(F + 2) * S]["state_finalized"]["epoch"] == F
    # No BLS after the upgrade
    assert recorder.of("bls", {"post", "envelope_post"}) == []
    assert len(recorder.of("bls", {"pre", "envelope_pre"})) > 0

    directory = os.environ.get("FULL_FIXTURE_DIR")
    if not directory:
        return
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    config = {}
    for k, v in post.config._asdict().items():
        if k in [f"{fork}_FORK_EPOCH" for fork in GENESIS_FORKS]:
            v = 0
        config[k] = plain(v) if not isinstance(v, (str, list, tuple)) else v
    config = {k: (list(v) if isinstance(v, tuple) else v) for k, v in config.items()}
    (out / "config.yaml").write_text(yaml.safe_dump(json.loads(json.dumps(config, default=str))))
    pre_bytes = serialize(anchor_state)
    (out / "pre.ssz").write_bytes(pre_bytes)
    (out / "pre.ssz_snappy").write_bytes(snappy.compress(pre_bytes))
    (out / "anchor_block.ssz").write_bytes(serialize(anchor_block))
    (out / "pre.json").write_text(
        json.dumps(
            {
                "fork": "heze",
                "slot": int(anchor_state.slot),
                "genesis_validators_root": hexs(anchor_state.genesis_validators_root),
                "validators": plain(anchor_state.validators),
                "balances": [int(b) for b in anchor_state.balances],
                "validator_pq_registrations": plain(anchor_state.validator_pq_registrations),
                "builder_pq_registrations": plain(anchor_state.builder_pq_registrations),
                "current_justified_checkpoint": checkpoint(
                    anchor_state.current_justified_checkpoint
                ),
                "finalized_checkpoint": checkpoint(anchor_state.finalized_checkpoint),
            },
            indent=1,
        )
    )
    states = out / "pyspec_states"
    states.mkdir(exist_ok=True)
    for signed in chain.blocks:
        slot = int(signed.message.slot)
        (out / f"blocks_{slot}.ssz").write_bytes(serialize(signed))
        (states / f"post_{slot}.ssz").write_bytes(serialize(chain.post_block_states[slot]))
    for slot, envelope in envelopes.items():
        (out / f"envelopes_{slot}.ssz").write_bytes(serialize(envelope))
    (states / f"upgraded_{F * S}.ssz").write_bytes(serialize(up))

    expected = {
        "head_sha_note": os.environ.get(
            "FULL_FIXTURE_SPEC_NOTE",
            "generated on consensus-specs minimal-izar v6 6b5492f90 with the replay harness",
        ),
        "preset": "minimal",
        "fork_epoch": F,
        "fork_slot": F * S,
        "last_slot": LAST_SLOT,
        "empty_slots": [],
        "envelopes_note": (
            "every block from slot 1 has a FULL payload and an envelope; block 1 builds on "
            "the genesis block as EMPTY, every later block on a FULL parent. Deliver each "
            "envelope after its block, in the same slot, before the next block."
        ),
        "anchor_block_root": hexs(anchor_block.hash_tree_root()),
        "upgraded_state_root": hexs(up.hash_tree_root()),
        "live_indices": live,
        "frozen_indices": frozen,
        "late_registration": {
            "validator_index": LATE,
            "requested_in_envelope_slot": LATE_REQUEST_SLOT,
            "recorded_at_slot": LATE_REQUEST_SLOT + 1,
            "record_root": hexs(late_records[0].hash_tree_root()),
        },
        "crossing_requests": {
            "heze_payload_slot": CROSSING_SLOT,
            "applied_in_izar_block_slot": F * S,
            "deposits": 1,
            "pending_deposits_before": len(before.pending_deposits),
            "pending_deposits_after": len(after.pending_deposits),
        },
        "validator_pq_registrations_root_at_fork": hexs(
            up.validator_pq_registrations.hash_tree_root()
        ),
        "validator_roots_at_fork": [hexs(v.hash_tree_root()) for v in up.validators],
        "blocks": per_block,
        "envelopes": per_envelope,
        "final": {
            "state_root": hexs(chain.state.hash_tree_root()),
            "state_justified": checkpoint(chain.state.current_justified_checkpoint),
            "state_finalized": checkpoint(chain.state.finalized_checkpoint),
            "store_justified": checkpoint(store.justified_checkpoint),
            "store_finalized": checkpoint(store.finalized_checkpoint),
        },
        "crypto": {
            "heze": "real BLS: block signatures, RANDAO reveals, envelope signatures, deposit signature",
            "izar": "real XMSS (py-lean-pq, pruned test keys, leaf 2**15); real VRF proofs",
            "block_hashes": "compute_el_block_hash_for_envelope (RLP/keccak)",
            "mocked": "execution engine (verify_and_notify_new_payload accepts); data availability",
            "not_exercised": "Heze attestations (no pre-fork votes), PTC messages, blobs, p2p",
        },
    }
    if topups:
        expected["topups"] = topups
    (out / "expected.json").write_text(json.dumps(expected, indent=1))
    (out / "expected.yaml").write_text(yaml.safe_dump(expected, sort_keys=False))
