from eth_consensus_specs.test.helpers.state import next_epoch


def get_dynasty_seats(spec, state, dynasty):
    return list(state.dynasty_seats[dynasty % spec.DYNASTY_SEATS_LENGTH])


def get_seats_per_step(spec, state):
    return max(1, len(state.dynasty_seats[0]) // spec.config.SEAT_ROTATION_QUOTIENT)


def get_unseated_indices(spec, state, epoch):
    signers = set(spec.get_signer_indices(state, epoch))
    return [
        index for index in spec.get_active_validator_indices(state, epoch) if index not in signers
    ]


def make_dynasty_ready(spec, state):
    """
    Pretend a checkpoint from the current dynasty is finalized, so the next epoch
    transition enters the next dynasty.
    """
    assert spec.get_previous_epoch(state) >= state.dynasty_start_epoch
    state.finalized_checkpoint = spec.Checkpoint(
        epoch=state.dynasty_start_epoch,
        root=state.finalized_checkpoint.root,
    )


def advance_past_dynasty_start(spec, state):
    """
    Advance to the epoch after the dynasty's start, the first at which a
    checkpoint at its start can be finalized.
    """
    while spec.get_current_epoch(state) <= state.dynasty_start_epoch:
        next_epoch(spec, state)


def set_participation(spec, state, epoch, participants):
    """
    Give ``participants`` every flag for ``epoch`` and clear everyone else's.
    """
    full_flags = spec.ParticipationFlags(0)
    for flag_index in range(len(spec.PARTICIPATION_FLAG_WEIGHTS)):
        full_flags = spec.add_flag(full_flags, flag_index)
    if epoch == spec.get_current_epoch(state):
        participation = state.current_epoch_participation
    else:
        assert epoch == spec.get_previous_epoch(state)
        participation = state.previous_epoch_participation
    for index in range(len(state.validators)):
        participation[index] = full_flags if index in participants else spec.ParticipationFlags(0)


def seated_participants_for_share(spec, state, epoch, numerator, denominator):
    """
    Return the smallest prefix of the epoch's seat holders, by index, that holds
    at least ``numerator / denominator`` of the in-effect seat weight.
    """
    seats = spec.get_seat_lists(state, epoch)[-1]
    weights = spec.get_seat_weights(state, seats, epoch)
    total = sum(weights)
    chosen = set()
    held = 0
    for index in spec.get_signer_indices(state, epoch):
        if held * denominator >= total * numerator:
            break
        chosen.add(index)
        held += weights[index]
    return chosen
