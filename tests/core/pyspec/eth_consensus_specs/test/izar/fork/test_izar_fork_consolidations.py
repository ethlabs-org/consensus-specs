from eth_consensus_specs.test.context import (
    default_activation_threshold,
    default_balances_electra,
    spec_test,
    with_custom_state,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR
from eth_consensus_specs.test.helpers.izar.fork import IZAR_FORK_TEST_META_TAGS, run_fork_test
from eth_consensus_specs.test.helpers.izar.registrations import (
    get_registration_pq_data,
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys
from eth_consensus_specs.test.helpers.state import next_epoch
from eth_consensus_specs.test.helpers.withdrawals import (
    set_compounding_withdrawal_credential_with_balance,
)
from eth_consensus_specs.test.heze.block_processing.test_process_validator_pq_registration_request import (
    prepare_validator_pq_consolidation_request,
    prepare_validator_pq_registration_request,
)
from eth_consensus_specs.test.utils import with_meta_tags


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_no_consolidations(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    assert len(state.pending_consolidations) == 0

    post = yield from run_fork_test(phases[IZAR], state)

    assert post.balances == state.balances


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_consolidation_without_pq_consolidations(spec, phases, state):
    source, target = 0, 1
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 8192
    spec.initiate_validator_consolidation(state, source, target)

    post = yield from run_fork_test(phases[IZAR], state)

    assert len(post.pending_consolidations) == 0
    assert post.balances[source] == 0
    assert post.balances[target] == state.balances[source] + state.balances[target]


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pq_consolidation_without_pending_consolidations(spec, phases, state):
    source, target = 0, 1
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 8192
    request = prepare_validator_pq_consolidation_request(spec, state, source, target)
    spec.process_validator_pq_registration_request(state, request)
    assert len(state.pending_consolidations) == 0

    post = yield from run_fork_test(phases[IZAR], state)

    assert post.balances[source] == 0
    assert post.balances[target] == state.balances[source] + state.balances[target]


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pq_consolidation_requires_activated_source(spec, phases, state):
    activating, waiting, target = 0, 1, 2
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 8192
    for source in (activating, waiting):
        request = prepare_validator_pq_consolidation_request(spec, state, source, target)
        spec.process_validator_pq_registration_request(state, request)
    next_epoch(spec, state)
    epoch = spec.get_current_epoch(state)
    state.validators[activating].activation_epoch = epoch
    state.validators[waiting].activation_epoch = epoch + 1

    post = yield from run_fork_test(phases[IZAR], state)

    assert post.balances[activating] == 0
    assert post.balances[waiting] == state.balances[waiting]
    assert post.balances[target] == state.balances[activating] + state.balances[target]


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pq_consolidation_ignores_unfinalized_registration(spec, phases, state):
    source, target = 0, 1
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 8192
    state.slot += 1
    request = prepare_validator_pq_consolidation_request(spec, state, source, target)
    spec.process_validator_pq_registration_request(state, request)
    state.slot = spec.SLOTS_PER_EPOCH

    post = yield from run_fork_test(phases[IZAR], state)

    assert post.balances[source] == state.balances[source]
    assert post.balances[target] == state.balances[target]


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pq_consolidation_late_exiting_source(spec, phases, state):
    source, target = 0, 1
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 8192
    request = prepare_validator_pq_consolidation_request(spec, state, source, target)
    spec.process_validator_pq_registration_request(state, request)
    spec.initiate_validator_exit(state, source)
    # Heze retains the PQ consolidation even though the source is now exiting.
    assert state.validator_pq_registrations[source].target_index == target

    post = yield from run_fork_test(phases[IZAR], state)

    # The last epoch of Heze could have initiated the exit, so it is ignored.
    assert post.balances[source] == 0
    assert post.balances[target] == state.balances[source] + state.balances[target]


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_consolidation_ignores_slashed_source(spec, phases, state):
    source, target = 0, 1
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 8192
    spec.initiate_validator_consolidation(state, source, target)
    spec.slash_validator(state, source)

    post = yield from run_fork_test(phases[IZAR], state)

    assert post.balances[source] == state.balances[source]
    assert post.balances[target] == state.balances[target]


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pq_consolidation_ignores_slashed_source(spec, phases, state):
    source, target = 0, 1
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 8192
    request = prepare_validator_pq_consolidation_request(spec, state, source, target)
    spec.process_validator_pq_registration_request(state, request)
    spec.slash_validator(state, source)

    post = yield from run_fork_test(phases[IZAR], state)

    assert post.balances[source] == state.balances[source]
    assert post.balances[target] == state.balances[target]


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pq_consolidation_late_exiting_target(spec, phases, state):
    source, target = 0, 1
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 8192
    request = prepare_validator_pq_consolidation_request(spec, state, source, target)
    spec.process_validator_pq_registration_request(state, request)
    spec.initiate_validator_exit(state, target)

    post = yield from run_fork_test(phases[IZAR], state)

    # The last epoch of Heze could have initiated the exit, so it is ignored.
    assert post.validators[target].pubkey == xmss_pubkeys[target]
    assert post.validators[target].exit_epoch == state.validators[target].exit_epoch
    assert post.balances[source] == 0
    assert post.balances[target] == state.balances[source] + state.balances[target]
    # The stake it receives does not leave before that of legacy validators
    delay = phases[IZAR].config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
    delayed_epoch = phases[IZAR].get_current_epoch(post) + delay
    assert state.validators[target].withdrawable_epoch < delayed_epoch
    assert post.validators[target].withdrawable_epoch == delayed_epoch


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_consolidation_late_exiting_target(spec, phases, state):
    source, target, full_source, full_target = 0, 1, 2, 3
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 8192
    spec.initiate_validator_consolidation(state, source, target)
    spec.initiate_validator_consolidation(state, full_source, full_target)
    for index in (target, full_target):
        spec.initiate_validator_exit(state, index)

    post = yield from run_fork_test(phases[IZAR], state)

    delay = phases[IZAR].config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
    delayed_epoch = phases[IZAR].get_current_epoch(post) + delay
    assert post.balances[target] == state.balances[source] + state.balances[target]
    assert post.validators[target].withdrawable_epoch == delayed_epoch
    # An exiting target without room receives nothing and is not delayed.
    assert post.balances[full_target] == state.balances[full_target]
    pre_target = state.validators[full_target]
    assert post.validators[full_target].withdrawable_epoch == pre_target.withdrawable_epoch


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_consolidation_late_exiting_target_replaces_its_balance(spec, phases, state):
    source, intermediate, target = 0, 1, 2
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 8192
    request = prepare_validator_pq_consolidation_request(spec, state, source, intermediate)
    spec.process_validator_pq_registration_request(state, request)
    spec.initiate_validator_consolidation(state, intermediate, target)

    post = yield from run_fork_test(phases[IZAR], state)

    # The intermediate gives its balance away, then receives as much. Neither its
    # balance nor its effective balance changes, but the stake it holds is new.
    delay = phases[IZAR].config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
    delayed_epoch = phases[IZAR].get_current_epoch(post) + delay
    assert post.balances[source] == 0
    assert post.balances[intermediate] == state.balances[intermediate]
    assert post.validators[intermediate].withdrawable_epoch == delayed_epoch


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pq_consolidation_ignores_slashed_target(spec, phases, state):
    source, target = 0, 1
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 8192
    request = prepare_validator_pq_consolidation_request(spec, state, source, target)
    spec.process_validator_pq_registration_request(state, request)
    spec.slash_validator(state, target)

    post = yield from run_fork_test(phases[IZAR], state)

    # The target would become withdrawable before the source does.
    assert post.balances[source] == state.balances[source]
    assert post.balances[target] == state.balances[target]
    source_epoch = post.validators[source].withdrawable_epoch
    assert post.validators[target].withdrawable_epoch < source_epoch


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pq_consolidation_ignores_consolidating_target(spec, phases, state):
    source, intermediate, target = 0, 1, 2
    balance = 1024 * spec.EFFECTIVE_BALANCE_INCREMENT
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 8192
    # The intermediate has room, so only its legacy status blocks the source.
    set_compounding_withdrawal_credential_with_balance(spec, state, intermediate, balance=balance)
    request = prepare_validator_pq_consolidation_request(spec, state, source, intermediate)
    spec.process_validator_pq_registration_request(state, request)
    request = prepare_validator_pq_consolidation_request(spec, state, intermediate, target)
    spec.process_validator_pq_registration_request(state, request)

    post = yield from run_fork_test(phases[IZAR], state)

    assert phases[IZAR].is_legacy_validator(state, post, intermediate)
    assert post.balances[source] == state.balances[source]
    assert post.balances[intermediate] == 0
    assert post.balances[target] == state.balances[intermediate] + state.balances[target]


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pq_consolidation_ignores_target_reregistered_after_finality(spec, phases, state):
    source, target = 0, 1
    balance = 1024 * spec.EFFECTIVE_BALANCE_INCREMENT
    register_xmss_pubkeys(spec, state)
    # The target has room, so only its legacy status blocks the source.
    set_compounding_withdrawal_credential_with_balance(spec, state, target, balance=balance)
    request = prepare_validator_pq_consolidation_request(spec, state, source, target)
    spec.process_validator_pq_registration_request(state, request)
    # An update after the finalized slot overwrites the finalized registration.
    state.slot += 1
    pq_data = get_registration_pq_data(xmss_pubkeys[target], get_vrf_root(target))
    request = prepare_validator_pq_registration_request(spec, state, target, pq_data)
    spec.process_validator_pq_registration_request(state, request)
    state.slot = spec.SLOTS_PER_EPOCH

    post = yield from run_fork_test(phases[IZAR], state)

    assert phases[IZAR].is_legacy_validator(state, post, target)
    assert post.balances[source] == state.balances[source]
    assert post.balances[target] == state.balances[target]


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pq_consolidations_fill_target_in_registration_order(spec, phases, state):
    target, first, second, third = 0, 3, 1, 2
    sources = (first, second, third)
    others = [index for index in range(len(state.validators)) if index not in sources]
    register_xmss_pubkeys(spec, state, others)
    state.validator_pq_registrations[target].sweep_threshold = 5120
    # Each source registers for the first time, so its registration is appended.
    for source in sources:
        request = prepare_validator_pq_consolidation_request(spec, state, source, target)
        spec.process_validator_pq_registration_request(state, request)

    post = yield from run_fork_test(phases[IZAR], state)

    # The first two transfers consume all 3072 ETH of capacity.
    unit = spec.EFFECTIVE_BALANCE_INCREMENT
    assert post.balances[first] == 0
    assert post.balances[second] == 1024 * unit
    assert post.balances[third] == state.balances[third]
    assert post.balances[target] == post.validators[target].effective_balance == 5120 * unit
    assert sum(post.balances) == sum(state.balances)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_consolidations_fill_target_to_max_effective_balance(spec, phases, state):
    first, second, third, fourth, fifth, target = 3, 4, 0, 1, 2, 5
    unit = spec.EFFECTIVE_BALANCE_INCREMENT
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 8192
    set_compounding_withdrawal_credential_with_balance(spec, state, target, balance=1024 * unit)
    for source in (first, second):
        spec.initiate_validator_consolidation(state, source, target)
    for source in (third, fourth, fifth):
        request = prepare_validator_pq_consolidation_request(spec, state, source, target)
        spec.process_validator_pq_registration_request(state, request)

    post = yield from run_fork_test(phases[IZAR], state)

    # The sources offer 10240 ETH, but the target has only 7168 ETH of capacity.
    max_effective_balance = phases[IZAR].MAX_EFFECTIVE_BALANCE_IZAR
    assert post.balances[first] == post.balances[second] == post.balances[third] == 0
    assert post.balances[fourth] == 1024 * unit
    assert post.balances[fifth] == state.balances[fifth]
    assert post.balances[target] == post.validators[target].effective_balance
    assert post.balances[target] == max_effective_balance
    assert sum(post.balances) == sum(state.balances)
