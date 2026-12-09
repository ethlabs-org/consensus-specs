import inspect
import re

from eth_consensus_specs.test.context import single_phase, spec_test, with_all_phases_from
from eth_consensus_specs.test.helpers.constants import PQ

# From PQ on, ``get_active_validator_indices`` and ``get_total_active_balance``
# count the attesting set, while ``is_active_validator`` still means every
# active validator. A function that calls one of them counts the set that the
# name gives it, which is right only if someone decided it should. These are
# the callers that were reviewed. A later upgrade, or an upstream change merged
# into this one, that adds a caller fails here until the caller is reviewed and
# added.
REVIEWED_CALLERS = {
    # Counts the attesting set
    "get_active_validator_indices": {
        "calculate_committee_fraction",
        "get_beacon_committee",
        "get_committee_count_per_slot",
        "get_current_target_score",
        "get_eligible_validator_indices",
        "get_fork_choice_indices",
        "get_total_active_balance",
        "get_unslashed_participating_indices",
        "get_validator_churn_limit",
    },
    # Counts the stake of the attesting set
    "get_total_active_balance": {
        "compute_honest_ffg_support_for_current_target",
        "compute_weak_subjectivity_period",
        "get_activation_churn_limit",
        "get_builder_payment_quorum_threshold",
        "get_consolidation_churn_limit",
        "get_exit_churn_limit",
        "get_flag_index_deltas",
        "process_justification_and_finalization",
        "process_slashings",
        "will_current_target_be_justified",
        "will_no_conflicting_checkpoint_be_justified",
    },
    # Counts every active validator
    "is_active_validator": {
        "check_if_validator_active",
        "get_attesting_candidates",
        "get_total_active_stake",
        "is_valid_switch_to_compounding_request",
        "process_consolidation_request",
        "process_registry_updates",
        "process_voluntary_exit_request",
        "process_withdrawal_request",
    },
}


def get_callers(spec, name):
    pattern = re.compile(r"\b%s\(" % name)
    callers = set()
    for function_name, function in vars(spec).items():
        # The build keeps a cached function's source under its name with a
        # leading "_"
        function_name = function_name.lstrip("_")
        if function_name == name:
            continue
        if inspect.isfunction(function) and function.__module__ == spec.__name__:
            if pattern.search(inspect.getsource(function)):
                callers.add(function_name)
    return callers


@with_all_phases_from(PQ)
@spec_test
@single_phase
def test_callers_of_active_set_functions_are_reviewed(spec):
    for name, reviewed in REVIEWED_CALLERS.items():
        assert get_callers(spec, name) == reviewed, name
