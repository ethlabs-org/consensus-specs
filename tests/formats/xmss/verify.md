# Test format: XMSS verify signature

Verify the signature against the given one pubkey and one message.

## Test case format

The test data is declared in a `data.yaml` file:

```yaml
input:
  pubkey: bytes36 -- the pubkey
  message: bytes36 -- the message
  signature: bytes1894 -- the signature to verify against pubkey and message
output: bool  -- VALID or INVALID
```

All byte(s) fields are encoded as strings, hexadecimal encoding, prefixed with
`0x`.

## Notes

leanXMSS keys sign once at each leaf, and a signature carries the index of the
leaf it was made at in its first four bytes, little-endian. The vectors are
produced with the pyspec test keys, through `xmss.Sign` and `xmss.Verify`: each
test key holds the leaves from `xmss.TEST_KEY_FIRST_LEAF` to
`xmss.TEST_KEY_FIRST_LEAF + xmss.TEST_KEY_LEAVES - 1`, so valid signatures are
made at one of those leaves, and the beyond-the-key case names the leaf just
past the last of them.
