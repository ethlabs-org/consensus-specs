from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.keys import privkeys, xmss_pubkeys
from eth_consensus_specs.utils import xmss


@with_phases([PQ])
@spec_state_test
def test_xmss_verify_rejects_reserved_leaves(spec, state):
    message = spec.Bytes32(b"\x42" * 32)
    # leanXMSS signs the message padded to 36 bytes, as ``xmss_sign`` does
    padded = message + b"\x00" * 4
    first_unreserved = spec.XMSS_RESERVED_LEAVES
    # Test keys sign only at the leaves from xmss.TEST_KEY_FIRST_LEAF on
    for leaf_index in (xmss.TEST_KEY_FIRST_LEAF, first_unreserved - 1):
        signature = spec.XMSSSignature(xmss.Sign(privkeys[0], leaf_index, padded))
        # A valid signature at a reserved leaf, which the system contracts use
        assert xmss.Verify(xmss_pubkeys[0], padded, signature)
        assert not spec.xmss_verify(xmss_pubkeys[0], message, signature)
    signature = spec.xmss_sign(privkeys[0], first_unreserved, message)
    assert spec.xmss_verify(xmss_pubkeys[0], message, signature)
