# Test format: XMSS verify signature

Verify the signature against the given one pubkey and one message.

## Test case format

The test data is declared in a `data.yaml` file:

```yaml
input:
  pubkey: bytes36 -- the pubkey
  message: bytes36 -- the message
  signature: bytes -- the signature to verify against pubkey and message
output: bool  -- VALID or INVALID
```

All byte(s) fields are encoded as strings, hexadecimal encoding, prefixed with
`0x`.

A valid signature is 1894 bytes, the length of the spec's `XMSSSignature`. The
signature field is a raw byte string, not a typed `XMSSSignature`: the
wrong-length case supplies 1893 bytes and the trailing-byte case 1895, which a
typed client cannot decode. A typed client maps that decode rejection to `false`
before verification, so the cases keep their check without claiming the spec's
typed `xmss_verify` accepts their input.

## Notes

leanXMSS keys sign once at each leaf, and a signature carries the index of the
leaf it was made at in its first four bytes, little-endian. Most vectors are
produced with the pyspec test keys, through `xmss.Sign` and `xmss.Verify`: each
test key is pruned to the leaves from `xmss.TEST_KEY_FIRST_LEAF` to
`xmss.TEST_KEY_FIRST_LEAF + xmss.TEST_KEY_LEAVES - 1`, so valid signatures are
made at one of those leaves. The beyond-the-key case names a leaf just past that
pruned signer range, which the verifier rejects; the range is a property of the
pruned test keys, not of the protocol, whose leaves span all 32 bits. The case
passes for any verifier that rejects a signature whose leaf does not match the
key, whether it checks the signer's range or rejects the mismatch while
verifying, so it does not isolate a range check of its own.

The test keys' leaves all sit below `2**16`. The `_of_ranged_key` cases sign
with keys of the same seed pruned to other ranges of `xmss.TEST_KEY_LEAVES`
leaves, at leaf `0`, at leaf `2**31` and at leaf `2**32 - 1`, so that the leaf
index's upper bits are set in a valid signature. The `leaf_with_bit_16_set` and
`leaf_with_bit_31_set` cases name the signed leaf plus `2**16` or `2**31`.
Together they catch a verifier that reads the leaf index into fewer than 32
bits.

The `digit_sum` cases are signatures whose chain values and path are right for
the digits of their randomizer, but whose digits sum to 146 or 148, not to the
target sum 147. Only the codeword check rejects them. py-lean-pq cannot sign
them, so they are built by `xmss_ref`, a second leanXMSS implementation in the
pyspec utilities, written from the leanXMSS specification (leanVM
`doc/lean_xmss/main.tex`) and sharing no code with py-lean-pq. It reproduces
py-lean-pq's test public keys and signatures byte for byte, and every case of
this suite is also checked against its verifier, so each output is the answer of
two implementations. They are still not cryptographic known answers from an
outside source.
