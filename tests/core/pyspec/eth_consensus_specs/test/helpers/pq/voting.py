from eth_consensus_specs.test.context import dump_skipping_message
from eth_consensus_specs.test.helpers.forks import is_post_pq


def skip_non_voters_credited(spec):
    """
    Skip a test inherited from an earlier fork that expects every validator
    that did not attest to be penalized, or every validator's inactivity score
    to move by its own attestation. From PQ onwards only the first committee of
    each slot votes, the others count as having every flag, and their scores
    are kept.
    """
    if is_post_pq(spec):
        dump_skipping_message("pq: validators that do not vote count as having every flag")


def set_participation(spec, state, epoch, flags_by_index):
    """
    Set the participation of every validator in ``epoch``, the current or the
    previous epoch, to the flags that ``flags_by_index`` gives it, or none.
    """
    if epoch == spec.get_current_epoch(state):
        participation = state.current_epoch_participation
    else:
        assert epoch == spec.get_previous_epoch(state)
        participation = state.previous_epoch_participation
    for index in range(len(state.validators)):
        flags = spec.ParticipationFlags(0)
        for flag_index in flags_by_index.get(index, ()):
            flags = spec.add_flag(flags, flag_index)
        participation[index] = flags


def get_smallest_two_thirds(spec, state, indices):
    """
    The fewest of ``indices``, in ascending order, whose effective balance is
    at least two thirds of that of all ``indices``.
    """
    total = sum(int(state.validators[index].effective_balance) for index in indices)
    chosen = []
    balance = 0
    for index in sorted(indices):
        if 3 * balance >= 2 * total:
            break
        chosen.append(index)
        balance += int(state.validators[index].effective_balance)
    return chosen


def get_builder_payment_quorum(spec, state, offset=0):
    """
    The quorum of the builder payment of the previous epoch's slot at
    ``offset``: before PQ that of every slot, and from PQ onwards that of the
    slot's voting committee.
    """
    if not is_post_pq(spec):
        return spec.get_builder_payment_quorum_threshold(state)
    slot = spec.compute_start_slot_at_epoch(spec.get_previous_epoch(state)) + offset
    return spec.get_builder_payment_quorum_threshold(state, slot)
