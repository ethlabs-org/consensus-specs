# Test format: XMSS verify signature

Verify the signature against the given one pubkey and one message.

## Test case format

The test data is declared in a `data.yaml` file:

```yaml
input:
  pubkey: bytes40 -- the pubkey
  message: bytes40 -- the message
  signature: bytes -- the signature to verify against pubkey and message
output: bool  -- VALID or INVALID
```

All byte(s) fields are encoded as strings, hexadecimal encoding, prefixed with
`0x`.

A valid signature is 2264 bytes, the length of the spec's `XMSSSignature`. The
signature field is a raw byte string, not a typed `XMSSSignature`: the
wrong-length case supplies 2263 bytes and the trailing-byte case 2265, which a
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
the digits of their randomizer, but whose digits sum to 159 or 161, not to the
target sum 160. Only the codeword check rejects them. py-lean-pq cannot sign
them, so they are built by `xmss_ref`, a second leanXMSS implementation in the
pyspec utilities, written from the leanXMSS specification (leanVM
`doc/lean_xmss/main.tex`) and sharing no code with py-lean-pq. It reproduces
py-lean-pq's test public keys and signatures byte for byte, and every case of
this suite is also checked against its verifier, so each output is the answer of
two implementations. They are still not cryptographic known answers from an
outside source.

The `flipped_first_root_byte`, `flipped_last_root_byte` and `_at_target_sum`
cases are also built by `xmss_ref`. Their randomizer is chosen so that the
digits sum to 160 for the changed public key or leaf, so the codeword check
passes and the signature is rejected only after the chains and the path are
computed.

## Cases added with the second implementation

Fifteen cases sit next to the eight earlier ones. The first four mistakes in the
table are the ones the eight earlier cases let through. The remaining rows cover
signature parts that no earlier case flipped. Case names are given without the
`test_xmss_verify_` prefix.

| Case                                | What it mutates                                                                  | What it catches                                                                                                                                            | Expected |
| ----------------------------------- | -------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- | -------- |
| `valid_zero_leaf_of_ranged_key`     | Nothing: a valid signature at leaf `0`, from a key pruned to leaves `0` and up   | A verifier that rejects the lowest leaf, or treats leaf `0` as unset                                                                                       | `true`   |
| `valid_top_bit_leaf_of_ranged_key`  | Nothing: a valid signature at leaf `2**31`                                       | A leaf index read into 31 bits or fewer, which sees leaf `0` and walks the wrong path                                                                      | `true`   |
| `valid_max_leaf_of_ranged_key`      | Nothing: a valid signature at leaf `2**32 - 1`                                   | A leaf index read into fewer than 32 bits, or as a signed integer                                                                                          | `true`   |
| `invalid_leaf_with_bit_16_set`      | Leaf bytes of a valid signature set to the signed leaf plus `2**16`              | A leaf index read as `uint16`, which takes the relabelled leaf for the signed one                                                                          | `false`  |
| `invalid_leaf_with_bit_31_set`      | Leaf bytes set to the signed leaf plus `2**31`                                   | A leaf index read into 31 bits or fewer, which drops bit 31                                                                                                | `false`  |
| `invalid_leaf_plus_one`             | Leaf bytes set to the next leaf, inside the key's range                          | Rejected after changing the leaf index. Its digits sum to 125, so it fails the 160 target sum check before the chain and path computation                  | `false`  |
| `invalid_digit_sum_below_target`    | A signature whose digits sum to 159, with chain values and path right for them   | Together with the 161 case, catches one-sided checks: 159 catches a verifier that checks only an upper bound of the sum                                    | `false`  |
| `invalid_digit_sum_above_target`    | The same with digits summing to 161                                              | Together with the 159 case, catches one-sided checks: 161 catches a verifier that checks only a lower bound of the sum                                     | `false`  |
| `invalid_trailing_byte`             | One `0x00` appended to a valid signature (2265 bytes)                            | A verifier that reads the first 2264 bytes and ignores the rest                                                                                            | `false`  |
| `invalid_other_public_parameter`    | The public key's root with another key's public parameter                        | Rejected after changing the public parameter. Its digits sum to 133, so it fails the 160 target sum check before the chain and path computation            | `false`  |
| `invalid_flipped_randomizer`        | One bit of the randomizer                                                        | One bit of the randomizer is changed and the signature is rejected; the valid controls check that an unchanged signature is accepted                       | `false`  |
| `invalid_flipped_first_chain_value` | One bit of the first chain value                                                 | One bit of the first chain value is changed and the signature is rejected; the valid controls check that an unchanged signature is accepted                | `false`  |
| `invalid_flipped_last_chain_value`  | One bit of the last chain value                                                  | One bit of the last chain value is changed and the signature is rejected; the valid controls check that an unchanged signature is accepted                 | `false`  |
| `invalid_flipped_lowest_path_node`  | One bit of the lowest authentication path node                                   | One bit of the lowest authentication path node is changed and the signature is rejected; the valid controls check that an unchanged signature is accepted  | `false`  |
| `invalid_flipped_highest_path_node` | One bit of the highest authentication path node (the last byte of the signature) | One bit of the highest authentication path node is changed and the signature is rejected; the valid controls check that an unchanged signature is accepted | `false`  |

## Cases past the target sum check

Changing the leaf, the public key or the message of a valid signature also
changes its digits, so such a case usually fails the target sum check first.
Four of these five cases pass that check. The fifth is a valid signature over a
message whose bytes differ, where the other cases sign one repeated byte.

| Case                                           | What it mutates                                                                                                      | What it catches                                                                                            | Expected |
| ---------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- | -------- |
| `valid_signing_root_message`                   | Nothing: a valid signature over 32 distinct bytes and eight zero bytes, the shape of `compute_signing_root`'s output | A verifier that reverses or reorders the message bytes, or puts the padding first                          | `true`   |
| `invalid_flipped_first_root_byte`              | One bit of the first byte of the public key's root                                                                   | A verifier that leaves the first bytes out of the final root comparison                                    | `false`  |
| `invalid_flipped_last_root_byte`               | One bit of the last byte of the public key's root                                                                    | A verifier that leaves the last bytes out of the final root comparison, such as one that compares 18 bytes | `false`  |
| `invalid_leaf_plus_one_at_target_sum`          | Leaf bytes set to the next leaf                                                                                      | Rejected by the chain and path computation, which `invalid_leaf_plus_one` does not reach                   | `false`  |
| `invalid_other_public_parameter_at_target_sum` | The public key's root with another key's public parameter                                                            | Rejected by the chain and path computation, which `invalid_other_public_parameter` does not reach          | `false`  |
