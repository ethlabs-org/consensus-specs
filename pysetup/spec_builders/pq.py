from pysetup.constants import PQ

from .base import BaseSpecBuilder


class PQSpecBuilder(BaseSpecBuilder):
    fork: str = PQ

    @classmethod
    def imports(cls, preset_name: str):
        return f"""
from eth_consensus_specs.heze import {preset_name} as heze
from eth_consensus_specs.utils import xmss
from eth_consensus_specs.utils.ssz.bytes import Bytes16
"""

    @classmethod
    def sundry_functions(cls) -> str:
        # Committees depend on the seats, so the caches inherited from phase0
        # are rekeyed on them.
        return """
def _seat_key(state):
    # EIP-8453 builds on PQ without the seats
    if not hasattr(state, "dynasty_seats"):
        return ()
    return (state.dynasty_seats.hash_tree_root(), state.dynasty_start_epoch, state.dynasty)


_get_signer_indices = get_signer_indices
get_signer_indices = cache_this(
    lambda state, epoch: (state.validators.hash_tree_root(), _seat_key(state), epoch),
    _get_signer_indices, lru_size=SLOTS_PER_EPOCH * 3)

_get_committee_count_per_slot = get_committee_count_per_slot
get_committee_count_per_slot = cache_this(
    lambda state, epoch: (state.validators.hash_tree_root(), _seat_key(state), epoch),
    _get_committee_count_per_slot.__wrapped__, lru_size=SLOTS_PER_EPOCH * 3)

_get_beacon_committee = get_beacon_committee
get_beacon_committee = cache_this(
    lambda state, slot, index: (
        state.validators.hash_tree_root(), state.randao_mixes.hash_tree_root(),
        _seat_key(state), slot, index
    ),
    _get_beacon_committee.__wrapped__, lru_size=SLOTS_PER_EPOCH * MAX_COMMITTEES_PER_SLOT_PQ * 3)

_get_attesting_indices = get_attesting_indices
get_attesting_indices = cache_this(
    lambda state, attestation: (
        state.randao_mixes.hash_tree_root(), state.validators.hash_tree_root(),
        _seat_key(state), attestation.hash_tree_root()
    ),
    _get_attesting_indices.__wrapped__, lru_size=SLOTS_PER_EPOCH * MAX_COMMITTEES_PER_SLOT_PQ * 3)
"""

    @classmethod
    def deprecate_constants(cls) -> set[str]:
        return {
            "CURRENT_SYNC_COMMITTEE_GINDEX_GLOAS",
            "DOMAIN_AGGREGATE_AND_PROOF",
            "DOMAIN_BLS_TO_EXECUTION_CHANGE",
            "DOMAIN_CONTRIBUTION_AND_PROOF",
            "DOMAIN_SYNC_COMMITTEE",
            "DOMAIN_SYNC_COMMITTEE_SELECTION_PROOF",
            "DOMAIN_VOLUNTARY_EXIT",
            "G2_POINT_AT_INFINITY",
            "MAX_REQUEST_LIGHT_CLIENT_UPDATES",
            "NEXT_SYNC_COMMITTEE_GINDEX_GLOAS",
            "SYNC_COMMITTEE_SUBNET_COUNT",
            "TARGET_AGGREGATORS_PER_COMMITTEE",
            "TARGET_AGGREGATORS_PER_SYNC_SUBCOMMITTEE",
        }

    @classmethod
    def deprecate_presets(cls) -> set[str]:
        return {
            "EPOCHS_PER_SYNC_COMMITTEE_PERIOD",
            "MAX_ATTESTATIONS_ELECTRA",
            "MAX_ATTESTER_SLASHING_SIZE",
            "MAX_BLS_TO_EXECUTION_CHANGES",
            "MAX_COMMITTEES_PER_SLOT",
            "MAX_PAYLOAD_ATTESTATIONS",
            "MAX_SIGNED_AGGREGATE_AND_PROOF_SIZE",
            "MAX_SIGNED_EXECUTION_PAYLOAD_BID_SIZE",
            "MAX_VOLUNTARY_EXITS",
            "MIN_ATTESTATION_INCLUSION_DELAY",
            "MIN_SYNC_COMMITTEE_PARTICIPANTS",
            "SYNC_COMMITTEE_SIZE",
            "UPDATE_TIMEOUT",
        }

    @classmethod
    def deprecate_config_vars(cls) -> set[str]:
        return {
            "AGGREGATE_DUE_BPS_GLOAS",
            "CONTRIBUTION_DUE_BPS_GLOAS",
            "SYNC_MESSAGE_DUE_BPS_GLOAS",
        }

    @classmethod
    def deprecate_containers(cls) -> set[str]:
        return {
            "AggregateAndProof",
            "BLSToExecutionChange",
            "BLSToExecutionChanges",
            "BuilderPQRegistration",
            "BuilderPQRegistrations",
            "ContributionAndProof",
            "CurrentSyncCommitteeBranch",
            "ExecutionBranch",
            "FastConfirmationStore",
            "FinalityBranch",
            "IndexedPayloadAttestation",
            "LightClientBootstrap",
            "LightClientFinalityUpdate",
            "LightClientHeader",
            "LightClientOptimisticUpdate",
            "LightClientStore",
            "LightClientUpdate",
            "LightClientUpdates",
            "NextSyncCommitteeBranch",
            "PayloadAttestation",
            "PayloadAttestations",
            "PayloadTimelinessCommitteeBits",
            "PayloadTimelinessCommitteeIndices",
            "SignedAggregateAndProof",
            "SignedBLSToExecutionChange",
            "SignedContributionAndProof",
            "SignedVoluntaryExit",
            "SyncAggregate",
            "SyncAggregatorSelectionData",
            "SyncCommittee",
            "SyncCommitteeBits",
            "SyncCommitteeContribution",
            "SyncCommitteeMessage",
            "SyncCommitteePubkeys",
            "SyncSubcommitteeBits",
            "Syncnets",
            "ValidatorPQRegistration",
            "ValidatorPQRegistrations",
            "VoluntaryExit",
            "VoluntaryExits",
        }

    @classmethod
    def deprecate_functions(cls) -> set[str]:
        return {
            "apply_light_client_update",
            "block_should_be_finalized",
            "block_to_light_client_header",
            "bls_aggregate_signatures",
            "compute_adversarial_weight",
            "compute_committee_weight_between_slots",
            "compute_empty_slot_support_discount",
            "compute_honest_ffg_support_for_current_target",
            "compute_on_chain_aggregate",
            "compute_safety_threshold",
            "compute_subnets_for_sync_committee",
            "compute_sync_committee_period",
            "compute_sync_committee_period_at_slot",
            "create_light_client_bootstrap",
            "create_light_client_finality_update",
            "create_light_client_optimistic_update",
            "create_light_client_update",
            "current_sync_committee_gindex_at_slot",
            "eth_aggregate_pubkeys",
            "eth_fast_aggregate_verify",
            "finalized_root_gindex_at_slot",
            "find_latest_confirmed_descendant",
            "get_adversarial_weight",
            "get_aggregate_and_proof",
            "get_aggregate_and_proof_signature",
            "get_aggregate_due_ms",
            "get_aggregate_signature",
            "get_ancestor_roots",
            "get_block_epoch",
            "get_block_slot",
            "get_checkpoint_for_block",
            "get_contribution_and_proof",
            "get_contribution_and_proof_signature",
            "get_contribution_due_ms",
            "get_current_balance_source",
            "get_current_target",
            "get_current_target_score",
            "get_epoch_signature",
            "get_equivocation_score",
            "get_fast_confirmation_store",
            "get_indexed_payload_attestation",
            "get_latest_confirmed",
            "get_lc_execution_root",
            "get_next_sync_committee",
            "get_next_sync_committee_indices",
            "get_node_for_root",
            "get_node_support_between_slots",
            "get_previous_balance_source",
            "get_pulled_up_head_state",
            "get_restart_resilient_confirmed_root",
            "get_safe_execution_block_hash",
            "get_safety_threshold",
            "get_slot_committee",
            "get_slot_signature",
            "get_support_discount",
            "get_sync_committee_message",
            "get_sync_committee_selection_proof",
            "get_sync_message_due_ms",
            "get_sync_subcommittee_pubkeys",
            "initialize_light_client_store",
            "is_aggregator",
            "is_assigned_to_sync_committee",
            "is_better_update",
            "is_confirmed_chain_safe",
            "is_finality_update",
            "is_full_validator_set_covered",
            "is_next_sync_committee_known",
            "is_non_strict_superset",
            "is_one_confirmed",
            "is_start_slot_at_epoch",
            "is_sync_committee_aggregator",
            "is_sync_committee_update",
            "is_valid_builder_deposit_signature",
            "is_valid_deposit_signature",
            "is_valid_indexed_payload_attestation",
            "is_valid_light_client_header",
            "next_sync_committee_gindex_at_slot",
            "notify_ptc_messages",
            "on_fast_confirmation",
            "onboard_builders_from_pending_deposits",
            "process_bls_to_execution_change",
            "process_builder_pq_registration_request",
            "process_light_client_finality_update",
            "process_light_client_optimistic_update",
            "process_light_client_store_force_update",
            "process_light_client_update",
            "process_payload_attestation",
            "process_sync_aggregate",
            "process_sync_committee_contributions",
            "process_sync_committee_updates",
            "process_validator_pq_registration_request",
            "process_voluntary_exit",
            "remove_builder_pq_registration",
            "remove_validator_pq_registration",
            "update_fast_confirmation_variables",
            "upgrade_attestation_to_gloas",
            "upgrade_attester_slashing_to_gloas",
            "upgrade_indexed_attestation_to_gloas",
            "upgrade_lc_bootstrap_to_gloas",
            "upgrade_lc_finality_update_to_gloas",
            "upgrade_lc_header_to_gloas",
            "upgrade_lc_optimistic_update_to_gloas",
            "upgrade_lc_store_to_gloas",
            "upgrade_lc_update_to_gloas",
            "upgrade_to_heze",
            "validate_beacon_aggregate_and_proof_gossip",
            "validate_bls_to_execution_change_gossip",
            "validate_light_client_update",
            "validate_sync_committee_contribution_and_proof_gossip",
            "validate_sync_committee_message_gossip",
            "validate_voluntary_exit_gossip",
            "will_current_target_be_justified",
            "will_no_conflicting_checkpoint_be_justified",
        }
