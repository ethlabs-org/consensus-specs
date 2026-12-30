from eth_consensus_specs.test.context import single_phase, spec_test, with_izar_and_later


def get_field_positions(container):
    """
    Return the field name for each position that is not empty.
    """
    names = iter(container.model_fields)
    return {
        position: next(names) for position, active in enumerate(container.ACTIVE_FIELDS) if active
    }


@with_izar_and_later
@spec_test
@single_phase
def test_removed_fields_leave_their_position_empty(spec):
    """
    A field keeps its position across the upgrade, a removed one leaves it empty,
    and a new one comes after all the others, as EIP-7688 requires.
    """
    for pre, post in (
        (spec.heze.BeaconState, spec.BeaconState),
        (spec.heze.BeaconBlockBody, spec.BeaconBlockBody),
    ):
        pre_fields = get_field_positions(pre)
        for position, name in get_field_positions(post).items():
            if position < len(pre.ACTIVE_FIELDS):
                assert pre_fields.get(position) == name
            else:
                assert name not in pre_fields.values()


@with_izar_and_later
@spec_test
@single_phase
def test_pending_validator_deposits_position(spec):
    """
    Position 34 of ``pending_deposits`` is empty, and the new queue is at 50. That
    is leaf 29 of the subtree of 64 fields with index 46, after 1 + 4 + 16 fields.
    """
    assert get_field_positions(spec.heze.BeaconState)[34] == "pending_deposits"
    fields = get_field_positions(spec.BeaconState)
    assert 34 not in fields
    assert fields[50] == "pending_validator_deposits"
    index = spec.get_generalized_index(spec.BeaconState, "pending_validator_deposits")
    assert index == 46 * 64 + 29
