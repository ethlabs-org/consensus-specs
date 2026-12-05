def set_seat_holders(spec, state, holders):
    """
    Give the seats of every dynasty in the window to ``holders`` in turn.
    """
    seats = spec.DynastySeats(
        data=[holders[i % len(holders)] for i in range(spec.config.DYNASTY_SEAT_COUNT)]
    )
    for i in range(spec.DYNASTY_SEATS_WINDOW_LENGTH):
        state.dynasty_seats[i] = seats


def seat_half(spec, state):
    """
    Give every seat to the first half of the validators, so that the others
    have no finality duty.
    """
    holders = [spec.ValidatorIndex(i) for i in range(len(state.validators) // 2)]
    set_seat_holders(spec, state, holders)
