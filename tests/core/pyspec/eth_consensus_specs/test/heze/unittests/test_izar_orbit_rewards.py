"""
Izar orbit rewards, checked on a Heze state upgraded with the minimal Izar
spec. Izar has no test runner of its own, so these tests generate no reference
vectors.
"""

from eth_consensus_specs.izar import minimal as izar
from eth_consensus_specs.test.heze.unittests.test_izar_upgrade import chain, F


def test_slashed_orbit_validator_flag_penalty_not_multiplied():
    """
    A slashed validator pays the flag penalty every epoch, in the orbit or not.
    Drawing it into the orbit does not multiply that penalty, while an unslashed
    orbit validator's penalty is multiplied by the orbit's scale, 8/2 here.
    """
    post = izar.upgrade_to_izar(chain(unregistered=set()))
    count = len(post.validators)
    core = list(range(count - 8))
    drawn, undrawn, unslashed = count - 8, count - 7, count - 6
    for index in (drawn, undrawn):
        post.validators[index].slashed = True
    previous_epoch = izar.get_previous_epoch(post)
    assert previous_epoch == F - 1
    post.attesting_sets[previous_epoch % izar.ATTESTING_SET_EPOCHS] = izar.AttestingSet(
        epoch=previous_epoch,
        core=izar.AttestingSetIndices(data=core),
        orbit=izar.AttestingSetIndices(data=[drawn, unslashed]),
        orbit_candidate_count=izar.Uint64(8),
    )
    full = izar.ParticipationFlags(
        sum(2**flag for flag in range(len(izar.PARTICIPATION_FLAG_WEIGHTS_IZAR)))
    )
    for index in range(count):
        post.previous_epoch_participation[index] = full if index in core else 0
    assert not izar.is_in_inactivity_leak(post)

    flag = izar.TIMELY_SOURCE_FLAG_INDEX
    _, penalties = izar.get_flag_index_deltas(post, flag)

    weight = izar.PARTICIPATION_FLAG_WEIGHTS_IZAR[flag]
    unscaled = izar.get_base_reward(post, undrawn) * weight // izar.WEIGHT_DENOMINATOR
    assert penalties[undrawn] == unscaled > 0
    assert penalties[drawn] == unscaled
    assert penalties[unslashed] == unscaled * 8 // 2
