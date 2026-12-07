from eth_consensus_specs.test.context import dump_skipping_message
from eth_consensus_specs.test.helpers.state import next_epoch

REWARDS_PER_VALIDATOR = (
    "expects every active validator to attest and be paid on its own flags, "
    "but only seat holders attest"
)
SCORES_PER_VALIDATOR = (
    "expects every active validator's inactivity score to follow its own votes, "
    "but a validator without a seat counts as having voted"
)
FFG_IN_BALANCE = "measures justification in balances, but it is measured in seat weight"
SLASHINGS_IN_BALANCE = (
    "measures the correlation penalty against the active balance, "
    "but it is measured against the seat holders' balance"
)
PAYMENT_IN_BALANCE = "expects builder payment weight in effective balance, but it is seat weight"
FCR_IN_BALANCE = "measures fast confirmation weights in balances, but they are seat weights"
EXITS_AS_SET = (
    "expects a validator's exit to take effect at the epoch set, "
    "but a seat holder's exit waits until rotation replaces its seats"
)
WSP_IN_SEATS = (
    "expects the weak subjectivity period from churn in stake, "
    "but with seats it is the withdrawability delay"
)
COMMITTEES_OF_ALL = (
    "expects every active validator in a committee or several committees per slot, "
    "but committees hold only seat holders"
)


def skip_with_seats(spec, reason):
    """
    Skip a test inherited from an earlier fork that checks a rule the seats
    replace.
    """
    if hasattr(spec, "get_signer_indices"):
        dump_skipping_message(f"seats: {reason}")


def get_unseated_index(spec, state, indices):
    """
    Return the first of ``indices`` that holds no stored seat, or the first of
    ``indices`` before seats exist.
    """
    if not hasattr(spec, "get_signer_indices"):
        return indices[0]
    seated = set(state.previous_dynasty_seats) | set(state.current_dynasty_seats)
    return next(index for index in indices if index not in seated)


def get_dynasty_seats(spec, state, dynasty):
    """
    Return the stored seats of ``dynasty``, the current one or the one before.
    """
    if dynasty == state.dynasty:
        return list(state.current_dynasty_seats)
    assert dynasty + 1 == state.dynasty
    return list(state.previous_dynasty_seats)


def set_dynasty_seats(spec, state, seats):
    """
    Store ``seats`` as the seats of both the current dynasty and the one before.
    """
    state.previous_dynasty_seats = spec.Seats(data=seats)
    state.current_dynasty_seats = spec.Seats(data=seats)


def get_seats_per_step(spec, state):
    return max(1, len(state.current_dynasty_seats) // spec.config.SEAT_ROTATION_QUOTIENT)


def seat_leaver(spec, state):
    """
    Give the seats that the first rotation replaces, in both stored seat lists,
    to a validator without a seat, so that it holds seats only until the first
    dynasty switch. Return it.
    """
    seats = get_dynasty_seats(spec, state, 0)
    leaver = next(index for index in range(len(state.validators)) if index not in seats)
    step = get_seats_per_step(spec, state)
    seats[:step] = [leaver] * step
    set_dynasty_seats(spec, state, seats)
    return leaver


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


def has_seat_quorum(spec, state, epoch):
    """
    Return whether the unslashed validators with a timely target vote for
    ``epoch`` hold two thirds of the seat weight in effect at ``epoch``, which
    is what ``process_justification_and_finalization`` checks for each epoch.
    """
    total = spec.get_total_seat_weight(state, epoch)
    target = spec.get_participating_seat_weight(state, spec.TIMELY_TARGET_FLAG_INDEX, epoch)
    return 3 * target >= 2 * total


def seated_participants_for_share(spec, state, epoch, numerator, denominator):
    """
    Return the smallest prefix of the epoch's seat holders, by index, that holds
    at least ``numerator / denominator`` of the in-effect seat weight.
    """
    weights = spec.get_seat_weights(state, epoch)
    total = sum(weights)
    chosen = set()
    held = 0
    for index in spec.get_signer_indices(state, epoch):
        if held * denominator >= total * numerator:
            break
        chosen.add(index)
        held += weights[index]
    return chosen
