from functools import lru_cache

import py_lean_pq as leanpq
from eth_utils import encode_hex

from eth_consensus_specs.test.context import single_phase, spec_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.utils.manifest import manifest
from eth_consensus_specs.test.utils.template_test import template_test
from eth_consensus_specs.utils import xmss, xmss_ref

# The test keys hold the leaves from TEST_KEY_FIRST_LEAF to
# TEST_KEY_FIRST_LEAF + TEST_KEY_LEAVES - 1, so a signature can only be made at
# one of those. A signature carries the leaf it was made at in its first four
# bytes, little-endian.
FIRST_LEAF = xmss.TEST_KEY_FIRST_LEAF
MIDDLE_LEAF = 2**15
LAST_LEAF = xmss.TEST_KEY_FIRST_LEAF + xmss.TEST_KEY_LEAVES - 1
BEYOND_KEY_LEAF = LAST_LEAF + 1

KEY = 1
OTHER_KEY = 2

# leanXMSS signs 40-byte messages, the signing roots.
MESSAGE = b"\x22" * 40
OTHER_MESSAGE = b"\x33" * 40
# The shape of compute_signing_root's output: a 32-byte root, then eight zero
# bytes. No two bytes of the root are equal, so the order of the bytes matters.
SIGNING_ROOT_MESSAGE = bytes(range(1, 33)) + bytes(8)

# The test keys' leaves all sit below 2**16, so their signatures leave the
# leaf index's upper 16 bits zero. Keys pruned to other ranges of the same
# size sign at leaves that set them: the lowest leaf, the first leaf with only
# the top bit set, and the highest leaf.
RANGED_LEAVES = ((0, "zero"), (2**31, "top_bit"), (2**32 - 1, "max"))

N = xmss_ref.N
CHAIN_VALUES = 4 + N
PATH = 4 + N * (1 + xmss_ref.CHAINS)


def _seed(key):
    return key.to_bytes(xmss.SEED_SIZE, "big")


@lru_cache(maxsize=8)
def _ranged_key(leaf_index):
    """A key of seed KEY pruned to the TEST_KEY_LEAVES leaves around leaf_index."""
    first = leaf_index - leaf_index % xmss.TEST_KEY_LEAVES
    return leanpq.XmssSecretKey.from_seed_pruned(
        _seed(KEY), first, first + xmss.TEST_KEY_LEAVES - 1
    )


def _run_verify(spec, pubkey, message, signature, expected_result):
    result = spec.xmss_verify(pubkey, message, signature)

    assert result == expected_result
    # The second implementation, written from the leanXMSS specification,
    # gives the same answer.
    assert xmss_ref.verify(pubkey, message, signature) == expected_result

    yield (
        "data",
        "data",
        {
            "input": {
                "pubkey": encode_hex(pubkey),
                "message": encode_hex(message),
                "signature": encode_hex(signature),
            },
            "output": result,
        },
    )


@template_test
def _template_xmss_verify_valid(leaf_index: int, label: str):
    @manifest(preset_name="general", suite_name="xmss")
    @with_phases([PQ])
    @spec_test
    @single_phase
    def the_test(spec):
        signature = spec.xmss_sign(KEY, leaf_index, MESSAGE)
        yield from _run_verify(spec, xmss.SkToPk(KEY), MESSAGE, signature, expected_result=True)

    return (the_test, f"test_xmss_verify_valid_{label}_leaf")


for leaf_index, label in ((FIRST_LEAF, "first"), (MIDDLE_LEAF, "middle"), (LAST_LEAF, "last")):
    _template_xmss_verify_valid(leaf_index, label)


@template_test
def _template_xmss_verify_valid_ranged(leaf_index: int, label: str):
    @manifest(preset_name="general", suite_name="xmss")
    @with_phases([PQ])
    @spec_test
    @single_phase
    def the_test(spec):
        key = _ranged_key(leaf_index)
        signature = key.sign(MESSAGE, leaf_index)
        yield from _run_verify(spec, key.public_key, MESSAGE, signature, expected_result=True)

    return (the_test, f"test_xmss_verify_valid_{label}_leaf_of_ranged_key")


for leaf_index, label in RANGED_LEAVES:
    _template_xmss_verify_valid_ranged(leaf_index, label)


@manifest(preset_name="general", suite_name="xmss")
@with_phases([PQ])
@spec_test
@single_phase
def test_xmss_verify_valid_signing_root_message(spec):
    signature = spec.xmss_sign(KEY, MIDDLE_LEAF, SIGNING_ROOT_MESSAGE)
    yield from _run_verify(
        spec, xmss.SkToPk(KEY), SIGNING_ROOT_MESSAGE, signature, expected_result=True
    )


@manifest(preset_name="general", suite_name="xmss")
@with_phases([PQ])
@spec_test
@single_phase
def test_xmss_verify_invalid_wrong_message(spec):
    signature = spec.xmss_sign(KEY, MIDDLE_LEAF, MESSAGE)
    yield from _run_verify(spec, xmss.SkToPk(KEY), OTHER_MESSAGE, signature, expected_result=False)


@manifest(preset_name="general", suite_name="xmss")
@with_phases([PQ])
@spec_test
@single_phase
def test_xmss_verify_invalid_wrong_pubkey(spec):
    signature = spec.xmss_sign(KEY, MIDDLE_LEAF, MESSAGE)
    yield from _run_verify(spec, xmss.SkToPk(OTHER_KEY), MESSAGE, signature, expected_result=False)


@manifest(preset_name="general", suite_name="xmss")
@with_phases([PQ])
@spec_test
@single_phase
def test_xmss_verify_invalid_other_public_parameter(spec):
    signature = spec.xmss_sign(KEY, MIDDLE_LEAF, MESSAGE)
    # The key's root with the public parameter of another key.
    pubkey = xmss.SkToPk(KEY)[:N] + xmss.SkToPk(OTHER_KEY)[N:]
    yield from _run_verify(spec, pubkey, MESSAGE, signature, expected_result=False)


@manifest(preset_name="general", suite_name="xmss")
@with_phases([PQ])
@spec_test
@single_phase
def test_xmss_verify_invalid_flipped_signature_byte(spec):
    signature = bytearray(spec.xmss_sign(KEY, MIDDLE_LEAF, MESSAGE))
    # Flip one byte of the signature body, past the leaf index.
    signature[100] ^= 0xFF
    yield from _run_verify(spec, xmss.SkToPk(KEY), MESSAGE, bytes(signature), expected_result=False)


@template_test
def _template_xmss_verify_invalid_flipped_part(offset: int, label: str):
    @manifest(preset_name="general", suite_name="xmss")
    @with_phases([PQ])
    @spec_test
    @single_phase
    def the_test(spec):
        signature = bytearray(spec.xmss_sign(KEY, MIDDLE_LEAF, MESSAGE))
        signature[offset] ^= 0x01
        yield from _run_verify(
            spec, xmss.SkToPk(KEY), MESSAGE, bytes(signature), expected_result=False
        )

    return (the_test, f"test_xmss_verify_invalid_flipped_{label}")


# One bit in each part of the signature: the randomizer, the first and the
# last chain value, and the lowest and the highest path node.
for offset, label in (
    (4, "randomizer"),
    (CHAIN_VALUES, "first_chain_value"),
    (PATH - N, "last_chain_value"),
    (PATH, "lowest_path_node"),
    (xmss_ref.SIGNATURE_SIZE - 1, "highest_path_node"),
):
    _template_xmss_verify_invalid_flipped_part(offset, label)


@manifest(preset_name="general", suite_name="xmss")
@with_phases([PQ])
@spec_test
@single_phase
def test_xmss_verify_invalid_leaf_beyond_key(spec):
    signature = bytearray(spec.xmss_sign(KEY, LAST_LEAF, MESSAGE))
    # A valid signature whose leaf bytes name a leaf beyond the key's range.
    signature[:4] = BEYOND_KEY_LEAF.to_bytes(4, "little")
    yield from _run_verify(spec, xmss.SkToPk(KEY), MESSAGE, bytes(signature), expected_result=False)


@template_test
def _template_xmss_verify_invalid_leaf_moved(delta: int, label: str):
    @manifest(preset_name="general", suite_name="xmss")
    @with_phases([PQ])
    @spec_test
    @single_phase
    def the_test(spec):
        signature = bytearray(spec.xmss_sign(KEY, MIDDLE_LEAF, MESSAGE))
        signature[:4] = (MIDDLE_LEAF + delta).to_bytes(4, "little")
        yield from _run_verify(
            spec, xmss.SkToPk(KEY), MESSAGE, bytes(signature), expected_result=False
        )

    return (the_test, f"test_xmss_verify_invalid_leaf_{label}")


# A valid signature whose leaf bytes name another leaf: the next one, inside
# the key, and the same leaf with bit 16 or bit 31 set. A client that reads
# the leaf index into 16 or 31 bits takes the last two for the signed leaf.
for delta, label in ((1, "plus_one"), (2**16, "with_bit_16_set"), (2**31, "with_bit_31_set")):
    _template_xmss_verify_invalid_leaf_moved(delta, label)


@template_test
def _template_xmss_verify_invalid_not_codeword(digit_sum: int, label: str):
    @manifest(preset_name="general", suite_name="xmss")
    @with_phases([PQ])
    @spec_test
    @single_phase
    def the_test(spec):
        # The chain values and the path are right for the digits of the
        # randomizer, so only the target sum check rejects the signature.
        key = xmss_ref.pruned_key(_seed(KEY), FIRST_LEAF, LAST_LEAF)
        assert key.public_key == xmss.SkToPk(KEY)
        signature = key.sign_with_digit_sum(MESSAGE, MIDDLE_LEAF, digit_sum)
        yield from _run_verify(spec, xmss.SkToPk(KEY), MESSAGE, signature, expected_result=False)

    return (the_test, f"test_xmss_verify_invalid_digit_sum_{label}")


for digit_sum, label in (
    (xmss_ref.TARGET_SUM - 1, "below_target"),
    (xmss_ref.TARGET_SUM + 1, "above_target"),
):
    _template_xmss_verify_invalid_not_codeword(digit_sum, label)


def _sign_at_target_sum(claimed_pubkey, claimed_leaf):
    """
    A signature with the chain values and the path of KEY at MIDDLE_LEAF, whose
    digits sum to the target for the claimed public key and leaf.
    """
    key = xmss_ref.pruned_key(_seed(KEY), FIRST_LEAF, LAST_LEAF)
    assert key.public_key == xmss.SkToPk(KEY)
    return key.sign_with_digit_sum(
        MESSAGE, MIDDLE_LEAF, xmss_ref.TARGET_SUM, claimed_pubkey, claimed_leaf
    )


@template_test
def _template_xmss_verify_invalid_flipped_root(offset: int, label: str):
    @manifest(preset_name="general", suite_name="xmss")
    @with_phases([PQ])
    @spec_test
    @single_phase
    def the_test(spec):
        # The chains and the path lead to the key's root, which differs from
        # the root in the public key by one bit, so only the final comparison
        # rejects the signature.
        pubkey = bytearray(xmss.SkToPk(KEY))
        pubkey[offset] ^= 0x01
        pubkey = bytes(pubkey)
        signature = _sign_at_target_sum(pubkey, MIDDLE_LEAF)
        yield from _run_verify(spec, pubkey, MESSAGE, signature, expected_result=False)

    return (the_test, f"test_xmss_verify_invalid_flipped_{label}_root_byte")


for offset, label in ((0, "first"), (N - 1, "last")):
    _template_xmss_verify_invalid_flipped_root(offset, label)


@manifest(preset_name="general", suite_name="xmss")
@with_phases([PQ])
@spec_test
@single_phase
def test_xmss_verify_invalid_leaf_plus_one_at_target_sum(spec):
    pubkey = xmss.SkToPk(KEY)
    signature = _sign_at_target_sum(pubkey, MIDDLE_LEAF + 1)
    yield from _run_verify(spec, pubkey, MESSAGE, signature, expected_result=False)


@manifest(preset_name="general", suite_name="xmss")
@with_phases([PQ])
@spec_test
@single_phase
def test_xmss_verify_invalid_other_public_parameter_at_target_sum(spec):
    pubkey = xmss.SkToPk(KEY)[:N] + xmss.SkToPk(OTHER_KEY)[N:]
    signature = _sign_at_target_sum(pubkey, MIDDLE_LEAF)
    yield from _run_verify(spec, pubkey, MESSAGE, signature, expected_result=False)


@manifest(preset_name="general", suite_name="xmss")
@with_phases([PQ])
@spec_test
@single_phase
def test_xmss_verify_invalid_wrong_length(spec):
    signature = spec.xmss_sign(KEY, MIDDLE_LEAF, MESSAGE)[:-1]
    # A raw-byte input: the typed XMSSSignature cannot decode a shorter one.
    yield from _run_verify(spec, xmss.SkToPk(KEY), MESSAGE, signature, expected_result=False)


@manifest(preset_name="general", suite_name="xmss")
@with_phases([PQ])
@spec_test
@single_phase
def test_xmss_verify_invalid_trailing_byte(spec):
    signature = spec.xmss_sign(KEY, MIDDLE_LEAF, MESSAGE) + b"\x00"
    # A valid signature with one byte appended, which a typed client cannot
    # decode either: a verifier must not read the first 2264 bytes and ignore the rest.
    yield from _run_verify(spec, xmss.SkToPk(KEY), MESSAGE, signature, expected_result=False)
