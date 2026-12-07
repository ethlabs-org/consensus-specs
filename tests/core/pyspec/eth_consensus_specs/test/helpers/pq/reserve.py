ADDRESS = b"\x22" * 20


def move_to_reserve(spec, state, index, registered=True):
    """
    Leave the validator at ``index`` as the fork leaves one that stays but does
    not sign: active, with an execution withdrawal address and outside the
    attesting set. One that did not register has no XMSS key, so it is never
    promoted.
    """
    validator = state.validators[index]
    validator.withdrawal_credentials = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    state.attester_activation_epochs[index] = spec.FAR_FUTURE_EPOCH
    state.attester_exit_epochs[index] = spec.FAR_FUTURE_EPOCH
    if not registered:
        state.validator_pq_registrations = spec.ValidatorPQRegistrations(
            data=[
                registration
                for registration in state.validator_pq_registrations
                if registration.validator_index != index
            ]
        )


def set_fork_in_past(spec, state, epochs=3):
    """
    Advance ``epochs`` epochs and make the fork the epoch before the current
    one, finalized.
    """
    for _ in range(epochs):
        spec.process_slots(state, state.slot + spec.SLOTS_PER_EPOCH)
    state.fork.epoch = spec.get_current_epoch(state) - 1
    assert state.fork.epoch == spec.config.PQ_FORK_EPOCH
    state.finalized_checkpoint.epoch = state.fork.epoch


def free_places(spec, state, indices):
    """
    Exit the validators at ``indices`` at the current epoch, so that their
    seats in the attesting set are free.
    """
    current_epoch = spec.get_current_epoch(state)
    for index in indices:
        state.validators[index].exit_epoch = current_epoch
        state.validators[index].withdrawable_epoch = current_epoch + 1


def set_previous_participation(spec, state, participants):
    all_flags = spec.ParticipationFlags(0)
    for flag_index in range(len(spec.PARTICIPATION_FLAG_WEIGHTS)):
        all_flags = spec.add_flag(all_flags, flag_index)
    for index in range(len(state.validators)):
        state.previous_epoch_participation[index] = (
            all_flags if index in participants else spec.ParticipationFlags(0)
        )
