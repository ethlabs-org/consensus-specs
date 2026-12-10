from eth_consensus_specs.test.context import (
    MINIMAL,
    never_bls,
    spec_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.fast_confirmation import FCRTest


@with_phases([PQ])
@spec_state_test
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_fast_confirm_with_slashed_member_seated(spec, state):
    """
    A slashed validator keeps its seat until it exits, and its votes are not
    counted. Fast confirmation leaves it out of the committee weight as well,
    so with everyone else voting each block is still one-confirmed.
    """
    slashed = next(
        index for index in range(len(state.validators)) if index not in state.proposer_lookahead
    )
    state.validators[slashed].slashed = True
    fcr_test = FCRTest(spec, seed=1)
    store, fcr_store = fcr_test.initialize(state)
    in_committee = False
    for _ in range(spec.SLOTS_PER_EPOCH):
        slot = fcr_test.current_slot()
        in_committee |= slashed in spec.get_slot_committee(store, slot)
        fcr_test.next_slot_with_block_and_fast_confirmation(participation_rate=100)
        assert fcr_store.confirmed_root == fcr_test.head_root()
    assert in_committee

    yield from fcr_test.get_test_artefacts()
