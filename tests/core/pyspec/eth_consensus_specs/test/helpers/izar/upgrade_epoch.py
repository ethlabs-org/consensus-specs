"""
Two branches that cross the upgrade to Izar and whose last block of the epoch two
before it is the same.
"""

from eth_consensus_specs.test.helpers.attestations import state_transition_with_full_block
from eth_consensus_specs.test.helpers.block import build_empty_block
from eth_consensus_specs.test.helpers.constants import IZAR
from eth_consensus_specs.test.helpers.execution_payload import (
    build_signed_execution_payload_envelope,
    commit_bid_to_execution_payload,
)
from eth_consensus_specs.test.helpers.fork_choice import (
    add_execution_payload,
    tick_and_add_block,
)
from eth_consensus_specs.test.helpers.gossip import get_store_from_state
from eth_consensus_specs.test.helpers.izar.fork import enable_cross_fork_dispatch
from eth_consensus_specs.test.helpers.izar.registrations import (
    get_registration_pq_data,
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys
from eth_consensus_specs.test.helpers.proposer_slashings import get_valid_proposer_slashing
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block

ADDRESS = b"\x22" * 20
FORK_EPOCH = 4
OVERRIDES = {
    "IZAR_FORK_EPOCH": FORK_EPOCH,
    "SHARD_COMMITTEE_PERIOD": 0,
    # Fewer than the validators, so that a balance decides who is in the core
    "CORE_SIZE": 32,
    "ORBIT_SIZE": 8,
}
# The validator that only the first branch changes
CHANGED = 11
DUTIES = ("committees", "ptcs", "proposers")


def set_balance(spec, state, index, eth):
    state.balances[index] = eth * spec.EFFECTIVE_BALANCE_INCREMENT
    state.validators[index].effective_balance = state.balances[index]


def setup_validators(spec, state, balances):
    """
    Give each validator compounding credentials and its balance in ETH, 40 if it
    is not in ``balances``. Register all but every eighth.
    """
    for index, validator in enumerate(state.validators):
        validator.withdrawal_credentials = (
            spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
        )
        set_balance(spec, state, index, balances.get(index, 40))
    register_xmss_pubkeys(
        spec, state, [index for index in range(len(state.validators)) if index % 8 != 0]
    )


def setup_registered_consolidation(spec, state):
    """
    Set up the validators, with the registration of a consolidation of a core
    member into one outside the core. The target has credentials that are not
    compounding and registered no sweep threshold. Only the consolidation puts it
    in the core, and only if it does not keep the maximum effective balance of its
    credentials.
    """
    source = CHANGED + 1
    setup_validators(spec, state, {CHANGED: 32, source: 48})
    state.validators[CHANGED].withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    for registration in state.validator_pq_registrations:
        if registration.validator_index == source:
            registration.target_index = CHANGED
            registration.pq_data = spec.Bytes80()


def setup_slashing(spec, state):
    """
    Set up the validators, and return the operations that slash a core member.
    """
    setup_validators(spec, state, {CHANGED: 48})
    proposer_slashing = get_valid_proposer_slashing(
        spec, state, slashed_index=CHANGED, signed_1=True, signed_2=True
    )
    return {"proposer_slashings": proposer_slashing}


def setup_registration_overwrite(spec, state):
    """
    Set up the validators, and return the requests that register another key for a
    core member.
    """
    setup_validators(spec, state, {CHANGED: 48})
    key_index = len(state.validators)
    registration = spec.ValidatorPQRegistrationRequest(
        source_address=ADDRESS,
        validator_pubkey=state.validators[CHANGED].pubkey,
        pq_data=get_registration_pq_data(xmss_pubkeys[key_index], get_vrf_root(key_index)),
    )
    return spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests(data=[registration])
    )


def get_izar_store(spec, phases, state):
    """
    Return the Izar spec, with dispatch across the upgrade, a store of its type
    that starts from the Heze genesis ``state``, and the signed anchor block.
    """
    post_spec = phases[IZAR]
    enable_cross_fork_dispatch(spec, post_spec)
    heze_store, signed_anchor = get_store_from_state(spec, state)
    fields = {name: getattr(heze_store, name) for name in heze_store.__dataclass_fields__}
    return post_spec, post_spec.Store(**fields), signed_anchor


def build_heze_branches(spec, state, requests=None, operations=None, finalize=False):
    """
    Build two branches from ``state`` up to the upgrade that share every block up
    to the end of ``FORK_EPOCH - 2``. In ``FORK_EPOCH - 1`` only the first branch
    applies ``requests``, from the payload of the last shared block, and
    ``operations``. With ``finalize``, only the first branch finalizes epoch
    ``FORK_EPOCH - 2``.

    Return the signed blocks, each with its payload envelope or ``None``, and the
    state of each branch.
    """
    if requests is None:
        requests = spec.ExecutionRequests()
    fork_slot = int(spec.compute_start_slot_at_epoch(FORK_EPOCH))
    first_slot = fork_slot - int(spec.SLOTS_PER_EPOCH)
    blocks = []

    # The shared blocks. The last one has a payload
    if finalize:
        for slot in range(first_slot - int(spec.SLOTS_PER_EPOCH), first_slot - 1):
            block = build_empty_block(spec, state, slot=slot)
            signed_block = state_transition_with_full_block(
                spec, state, fill_cur_epoch=True, fill_prev_epoch=False, block=block
            )
            blocks.append((signed_block, None))
    block = build_empty_block(spec, state, slot=first_slot - 1)
    bid = block.body.signed_execution_payload_bid.message
    bid.execution_requests_root = spec.hash_tree_root(requests)
    commit_bid_to_execution_payload(spec, state, block, requests)
    signed_block = state_transition_and_sign_block(spec, state, block)
    root = signed_block.message.hash_tree_root()
    envelope = build_signed_execution_payload_envelope(spec, state, root, signed_block, requests)
    blocks.append((signed_block, envelope))

    # Only the first branch has a block in the last slot before the upgrade
    changed, unchanged = state, state.copy()
    for slot in range(first_slot, fork_slot):
        if finalize or slot in (first_slot, fork_slot - 1):
            block = build_empty_block(spec, changed, slot=slot)
            if slot == first_slot:
                block.body.signed_execution_payload_bid.message.parent_block_hash = (
                    changed.latest_execution_payload_bid.block_hash
                )
                block.body.parent_execution_requests = requests
                for field, operation in (operations or {}).items():
                    getattr(block.body, field).append(operation)
            signed_block = state_transition_with_full_block(
                spec, changed, fill_cur_epoch=finalize, fill_prev_epoch=False, block=block
            )
            blocks.append((signed_block, None))
        if slot in (first_slot, fork_slot - 2):
            block = build_empty_block(spec, unchanged, slot=slot)
            blocks.append((state_transition_and_sign_block(spec, unchanged, block), None))
    return blocks, (changed, unchanged)


def add_blocks(spec, store, blocks, steps):
    for signed_block, envelope in blocks:
        yield from tick_and_add_block(spec, store, signed_block, steps)
        if envelope is not None:
            yield from add_execution_payload(spec, store, envelope, steps)


def build_izar_block(spec, state, slot, attestations):
    block = build_empty_block(spec, state, slot=slot)
    block.body.attestations = spec.Attestations(data=attestations)
    return state_transition_and_sign_block(spec, state, block)


def get_duties(spec, state, slots, ptc_size):
    """
    The committees, the PTC and the proposer of each of ``slots``, all in the
    current or the next epoch of ``state``.
    """
    epoch = spec.compute_epoch_at_slot(slots[0])
    lookahead_start = spec.compute_start_slot_at_epoch(spec.get_current_epoch(state))
    committee_count = spec.get_committee_count_per_slot(state, epoch)
    duties = {"committees": [], "ptcs": [], "proposers": []}
    for slot in slots:
        committees = []
        for index in range(committee_count):
            committees.append(list(spec.get_beacon_committee(state, slot, index)))
        duties["committees"].append(committees)
        duties["ptcs"].append(list(spec.get_ptc(state, slot))[:ptc_size])
        duties["proposers"].append(state.proposer_lookahead[slot - lookahead_start])
    return duties
