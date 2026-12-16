"""
The second leanXMSS implementation agrees with py-lean-pq byte for byte, and
the signatures it builds on purpose fail for the one reason they are built for.
"""

import json
from pathlib import Path

import py_lean_pq as leanpq
import pytest

from . import xmss, xmss_ref

KAT = json.loads((Path(__file__).parent / "xmss_kat.json").read_text())
FIRST = xmss.TEST_KEY_FIRST_LEAF
LAST = xmss.TEST_KEY_FIRST_LEAF + xmss.TEST_KEY_LEAVES - 1
SEED = (1).to_bytes(xmss.SEED_SIZE, "big")
MESSAGE = b"\x22" * 40


@pytest.fixture(scope="module")
def keys():
    return (
        xmss_ref.pruned_key(SEED, FIRST, LAST),
        leanpq.XmssSecretKey.from_seed_pruned(SEED, FIRST, LAST),
    )


def test_kat_verifies():
    pubkey, message, signature = (bytes.fromhex(KAT[k]) for k in ("pubkey", "message", "signature"))
    assert xmss_ref.verify(pubkey, message, signature)
    assert not xmss_ref.verify(pubkey, bytes(40), signature)


def test_same_public_key(keys):
    ref_key, lib_key = keys
    assert ref_key.public_key == lib_key.public_key


@pytest.mark.parametrize("leaf_index", [FIRST, 2**15, LAST])
def test_same_signature(keys, leaf_index):
    ref_key, lib_key = keys
    signature = ref_key.sign(MESSAGE, leaf_index)
    assert signature == lib_key.sign(MESSAGE, leaf_index)
    assert xmss_ref.verify(ref_key.public_key, MESSAGE, signature)


@pytest.mark.parametrize("digit_sum", [xmss_ref.TARGET_SUM - 1, xmss_ref.TARGET_SUM + 1])
def test_digit_sum_is_the_only_fault(keys, digit_sum, monkeypatch):
    ref_key, _ = keys
    signature = ref_key.sign_with_digit_sum(MESSAGE, 2**15, digit_sum)
    assert not xmss.Verify(ref_key.public_key, MESSAGE, signature)
    assert not xmss_ref.verify(ref_key.public_key, MESSAGE, signature)
    # With the target sum taken to be the signature's own, its chains and path
    # check: nothing but the codeword check rejects it.
    monkeypatch.setattr(xmss_ref, "TARGET_SUM", digit_sum)
    assert xmss_ref.verify(ref_key.public_key, MESSAGE, signature)


@pytest.mark.parametrize("claim", ["first_root_byte", "last_root_byte", "parameter", "leaf"])
def test_claim_is_the_only_fault(keys, claim, monkeypatch):
    ref_key, _ = keys
    pubkey, leaf = bytearray(ref_key.public_key), 2**15
    if claim == "leaf":
        leaf += 1
    else:
        offset = {"first_root_byte": 0, "last_root_byte": xmss_ref.N - 1, "parameter": xmss_ref.N}
        pubkey[offset[claim]] ^= 0x01
    pubkey = bytes(pubkey)
    signature = ref_key.sign_with_digit_sum(MESSAGE, 2**15, xmss_ref.TARGET_SUM, pubkey, leaf)
    assert not xmss.Verify(pubkey, MESSAGE, signature)
    assert not xmss_ref.verify(pubkey, MESSAGE, signature)
    # The digits of the claim are a codeword, and for those digits the chains
    # and the path lead from the signed leaf to the key's own root.
    root, P = pubkey[: xmss_ref.N], pubkey[xmss_ref.N :]
    x = xmss_ref.digits(signature[4 : 4 + xmss_ref.N], P, root, MESSAGE, leaf)
    assert sum(x) == xmss_ref.TARGET_SUM
    monkeypatch.setattr(xmss_ref, "digits", lambda *_: x)
    signed = (2**15).to_bytes(4, "little") + signature[4:]
    assert xmss_ref.verify(ref_key.public_key, MESSAGE, signed)
