"""
A V-early transition fixture for clients: a Heze pre-state with finalized
registrations, the signed blocks of the upgrade epoch F and the two after it,
and what a node should compute from them.

The test checks the run. With ``V_EARLY_FIXTURE_DIR`` set, it also writes the
fixture there:

- ``config.yaml``: the runtime config.
- ``pre.ssz`` and ``pre.ssz_snappy``: the Heze state at genesis, with the even
  validators registered at slot 0, which genesis finality covers.
- ``pre.json``: its validators, balances, registrations and checkpoints.
- ``blocks_<slot>.ssz``: the signed blocks, slots F to the last slot of F + 2.
  Slots 1 to F - 1 are empty. Every block builds on an EMPTY parent, so there are
  no envelopes.
- ``expected.yaml`` and ``expected.json``: per block, the head, the post-state
  root and the state's and store's checkpoints; the live and frozen sets; the
  proposers and payload timeliness committees of F and F + 1; and the root of
  every validator record at F.
- ``schema.txt``: the Heze registration types and the Heze and Izar state fields.
"""

import json
import os
from pathlib import Path

import snappy
import yaml

from eth_consensus_specs.test.context import (
    spec_test,
    with_custom_state,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import state_transition_with_full_block
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR, MINIMAL
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store_and_block
from eth_consensus_specs.test.helpers.pq.fork import enable_cross_fork_dispatch
from eth_consensus_specs.test.helpers.pq.registrations import register_xmss_pubkeys
from eth_consensus_specs.test.izar.test_v_early import (
    activation_threshold,
    FORK_EPOCH,
    get_izar_spec,
    v_early_balances,
)
from eth_consensus_specs.utils.ssz.ssz_impl import serialize


def hexs(value):
    return "0x" + bytes(value).hex()


def checkpoint(value):
    return {"epoch": int(value.epoch), "root": hexs(value.root)}


def field_names(container):
    return list(container.model_fields)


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


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="test keys")
@with_custom_state(balances_fn=v_early_balances, threshold_fn=activation_threshold)
@spec_test
def test_v_early_transition_fixture(spec, phases, state):
    izar_spec = get_izar_spec(phases)
    enable_cross_fork_dispatch(
        spec,
        izar_spec,
        upgrade=lambda post_spec, pre: post_spec.upgrade_to_izar(pre),
        fork_epoch=FORK_EPOCH,
    )
    live = sorted(range(0, len(state.validators), 2))
    register_xmss_pubkeys(spec, state, live)
    pre_state = state.copy()
    heze_store, _ = get_genesis_forkchoice_store_and_block(spec, state)
    fields = {name: getattr(heze_store, name) for name in heze_store.__dataclass_fields__}
    store = izar_spec.Store(**fields)

    slots_per_epoch = int(izar_spec.SLOTS_PER_EPOCH)
    fork_slot = FORK_EPOCH * slots_per_epoch
    last_slot = (FORK_EPOCH + 3) * slots_per_epoch - 1

    # Empty Heze slots up to the one before the upgrade. The first block, at F,
    # crosses the upgrade.
    spec.process_slots(state, fork_slot - 1)
    upgraded = state.copy()
    spec.process_slots(upgraded, fork_slot)
    upgraded = izar_spec.upgrade_to_izar(upgraded)
    frozen = [i for i, v in enumerate(upgraded.validators) if izar_spec.is_frozen_validator(v)]
    assert frozen == [i for i in range(len(upgraded.validators)) if i % 2 == 1]
    assert sorted(izar_spec.get_active_validator_indices(upgraded, FORK_EPOCH)) == live

    duties = {}
    for offset, epoch in enumerate((FORK_EPOCH, FORK_EPOCH + 1)):
        start = epoch * slots_per_epoch
        duties[epoch] = {
            "proposers": {
                start + i: int(upgraded.proposer_lookahead[offset * slots_per_epoch + i])
                for i in range(slots_per_epoch)
            },
            "ptc": {
                start + i: [int(x) for x in upgraded.ptc_window[(offset + 1) * slots_per_epoch + i]]
                for i in range(slots_per_epoch)
            },
        }
        for proposer in duties[epoch]["proposers"].values():
            assert proposer in live
        for members in duties[epoch]["ptc"].values():
            assert set(members) <= set(live)

    blocks = {}
    per_block = []
    while state.slot < last_slot:
        izar_spec.on_tick(
            store, izar_spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot + 1)
        )
        fill_prev_epoch = (
            state.slot >= fork_slot and izar_spec.get_previous_epoch(state) >= FORK_EPOCH
        )
        signed = state_transition_with_full_block(
            izar_spec,
            state,
            fill_cur_epoch=state.slot >= fork_slot,
            fill_prev_epoch=fill_prev_epoch,
        )
        slot = int(signed.message.slot)
        izar_spec.on_block(store, signed)
        for attestation in signed.message.body.attestations:
            izar_spec.on_attestation(store, attestation, is_from_block=True)
        root = signed.message.hash_tree_root()
        head = izar_spec.get_head(store)
        assert head.root == root
        blocks[slot] = signed
        per_block.append(
            {
                "slot": slot,
                "block_root": hexs(root),
                "parent_payload": "EMPTY",
                "head_root": hexs(head.root),
                "post_state_root": hexs(state.hash_tree_root()),
                "state_justified": checkpoint(state.current_justified_checkpoint),
                "state_finalized": checkpoint(state.finalized_checkpoint),
                "store_justified": checkpoint(store.justified_checkpoint),
                "store_finalized": checkpoint(store.finalized_checkpoint),
                "proposer_index": int(signed.message.proposer_index),
                "attesting_signatures": sum(
                    len(a.signature) for a in signed.message.body.attestations
                ),
            }
        )
        assert int(signed.message.proposer_index) in live

    # F is justified at the end of F and finalized at the end of F + 1
    by_slot = {entry["slot"]: entry for entry in per_block}
    assert by_slot[fork_slot + slots_per_epoch]["state_justified"]["epoch"] == FORK_EPOCH
    assert by_slot[fork_slot + 2 * slots_per_epoch]["state_finalized"]["epoch"] == FORK_EPOCH
    for index in frozen:
        assert state.balances[index] == upgraded.balances[index]

    directory = os.environ.get("V_EARLY_FIXTURE_DIR")
    if not directory:
        return
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)

    # The Izar config. Genesis is a Heze state, so every fork up to Heze is at
    # epoch 0.
    genesis_forks = ["ALTAIR", "BELLATRIX", "CAPELLA", "DENEB", "ELECTRA", "FULU", "GLOAS", "HEZE"]
    config = {}
    for k, v in izar_spec.config._asdict().items():
        if k in [f"{fork}_FORK_EPOCH" for fork in genesis_forks]:
            v = 0
        config[k] = plain(v) if not isinstance(v, (str, list, tuple)) else v
    config = {k: (list(v) if isinstance(v, tuple) else v) for k, v in config.items()}
    (out / "config.yaml").write_text(yaml.safe_dump(json.loads(json.dumps(config, default=str))))
    pre_bytes = serialize(pre_state)
    (out / "pre.ssz").write_bytes(pre_bytes)
    (out / "pre.ssz_snappy").write_bytes(snappy.compress(pre_bytes))
    (out / "pre.json").write_text(
        json.dumps(
            {
                "fork": "heze",
                "slot": int(pre_state.slot),
                "genesis_validators_root": hexs(pre_state.genesis_validators_root),
                "validators": plain(pre_state.validators),
                "balances": [int(b) for b in pre_state.balances],
                "validator_pq_registrations": plain(pre_state.validator_pq_registrations),
                "builder_pq_registrations": plain(pre_state.builder_pq_registrations),
                "current_justified_checkpoint": checkpoint(pre_state.current_justified_checkpoint),
                "finalized_checkpoint": checkpoint(pre_state.finalized_checkpoint),
            },
            indent=1,
        )
    )
    for slot, signed in blocks.items():
        (out / f"blocks_{slot}.ssz").write_bytes(serialize(signed))

    expected = {
        "head_sha_note": "generated from consensus-specs work/fastest-off-bls/minimal-izar",
        "preset": "minimal",
        "fork_epoch": FORK_EPOCH,
        "fork_slot": fork_slot,
        "last_slot": last_slot,
        "empty_slots": list(range(1, fork_slot)),
        "envelopes": "none: every block builds on an EMPTY parent",
        "upgraded_state_root": hexs(upgraded.hash_tree_root()),
        "live_indices": live,
        "frozen_indices": frozen,
        "duties": {
            int(epoch): {
                "proposers": {int(s): p for s, p in d["proposers"].items()},
                "ptc": {int(s): m for s, m in d["ptc"].items()},
            }
            for epoch, d in duties.items()
        },
        "validator_roots_at_fork": [hexs(v.hash_tree_root()) for v in upgraded.validators],
        "blocks": per_block,
        "final": {
            "state_root": hexs(state.hash_tree_root()),
            "state_justified": checkpoint(state.current_justified_checkpoint),
            "state_finalized": checkpoint(state.finalized_checkpoint),
            "store_justified": checkpoint(store.justified_checkpoint),
            "store_finalized": checkpoint(store.finalized_checkpoint),
        },
    }
    (out / "expected.json").write_text(json.dumps(expected, indent=1))
    (out / "expected.yaml").write_text(yaml.safe_dump(expected, sort_keys=False))

    schema = [
        "Heze ValidatorPQRegistrationRequest: "
        + ", ".join(field_names(spec.ValidatorPQRegistrationRequest)),
        "Heze ValidatorPQRegistration: " + ", ".join(field_names(spec.ValidatorPQRegistration)),
        "Heze Validator: " + ", ".join(field_names(spec.Validator)),
        "Heze BeaconState: " + ", ".join(field_names(spec.BeaconState)),
        "Izar Validator: " + ", ".join(field_names(izar_spec.Validator)),
        "Izar BeaconState: " + ", ".join(field_names(izar_spec.BeaconState)),
        "Izar Attestation: " + ", ".join(field_names(izar_spec.Attestation)),
        "Izar ExecutionRequests: " + ", ".join(field_names(izar_spec.ExecutionRequests)),
    ]
    (out / "schema.txt").write_text("\n".join(schema) + "\n")
