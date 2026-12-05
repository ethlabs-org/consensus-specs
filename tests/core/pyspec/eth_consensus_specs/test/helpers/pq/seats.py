from collections import Counter

from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with


def count_seats(spec, state, epoch):
    """
    The seats each validator holds at ``epoch``, counted from ``state.seats``
    directly: a seat belongs to ``holder`` from ``start_epoch`` on and to
    ``previous_holder`` before, and counts only while its holder is active.
    """
    counts = Counter()
    for seat in state.seats:
        holder = seat.holder if epoch >= seat.start_epoch else seat.previous_holder
        if spec.is_active_validator(state.validators[holder], epoch):
            counts[int(holder)] += 1
    return counts


def find_holders_with_seats(spec, state, epoch, seats, exclude=()):
    """
    The validators that hold exactly ``seats`` seats at ``epoch``, none of
    them with a change after ``epoch``.
    """
    counts = count_seats(spec, state, epoch)
    holders = []
    for index in sorted(counts):
        if counts[index] != seats or index in exclude:
            continue
        involved = [seat for seat in state.seats if index in (seat.holder, seat.previous_holder)]
        settled = all(seat.start_epoch <= epoch for seat in involved)
        if settled and sum(seat.holder == index for seat in involved) == seats:
            holders.append(index)
    return holders


def find_holder_with_seats(spec, state, epoch, seats, exclude=()):
    holders = find_holders_with_seats(spec, state, epoch, seats, exclude)
    assert len(holders) > 0, f"no validator holds exactly {seats} settled seats"
    return holders[0]


def find_unseated(spec, state, epochs, exclude=()):
    """
    An active, unslashed validator that holds no seat, and is due no seat, in
    any of ``epochs``.
    """
    seated = {int(seat.holder) for seat in state.seats}
    for epoch in epochs:
        seated |= set(count_seats(spec, state, epoch))
    for index in range(len(state.validators)):
        validator = state.validators[index]
        if (
            index not in seated
            and index not in exclude
            and not validator.slashed
            and all(spec.is_active_validator(validator, epoch) for epoch in epochs)
        ):
            return index
    raise AssertionError("every validator holds a seat")


def hand_over_seats(spec, state, old_holder, new_holder, start_epoch):
    """
    Move every seat of ``old_holder`` to ``new_holder`` from ``start_epoch``
    on, as ``process_seat_rotation`` would have done ``MAX_SEED_LOOKAHEAD + 1``
    epochs before ``start_epoch``. Return the positions of the seats moved.
    """
    positions = []
    for position, seat in enumerate(state.seats):
        if seat.holder == old_holder:
            assert seat.start_epoch < start_epoch
            state.seats[position] = spec.Seat(
                holder=new_holder, previous_holder=old_holder, start_epoch=start_epoch
            )
            positions.append(position)
    assert len(positions) > 0
    return positions


def run_epoch_processing_capturing(spec, state, process_name, capture):
    """
    ``run_epoch_processing_with``, calling ``capture(state)`` on the state
    just before ``process_name`` runs.
    """
    for item in run_epoch_processing_with(spec, state, process_name):
        if item[0] == "pre":
            capture(state)
        yield item
