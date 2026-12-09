from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.keys import privkeys, xmss_pubkeys
from eth_consensus_specs.utils import xmss


@with_phases([PQ])
@spec_state_test
def test_xmss_verify_rejects_reserved_leaves(spec, state):
    message = spec.Bytes32(b"\x42" * 32)
    first_unreserved = spec.XMSS_RESERVED_LEAVES
    for leaf_index in (0, first_unreserved - 1):
        signature = spec.XMSSSignature(xmss.Sign(privkeys[0], leaf_index, message))
        # A valid signature at a reserved leaf, which the system contracts use
        assert xmss.Verify(xmss_pubkeys[0], message, signature)
        assert not spec.xmss_verify(xmss_pubkeys[0], message, signature)
    signature = spec.XMSSSignature(xmss.Sign(privkeys[0], first_unreserved, message))
    assert spec.xmss_verify(xmss_pubkeys[0], message, signature)


@with_phases([PQ])
@spec_state_test
def test_xmss_verify_rejects_leaves_left_to_a_later_upgrade(spec, state):
    message = spec.Bytes32(b"\x42" * 32)
    last = spec.XMSS_LEAF_LIMIT - 1
    signature = spec.XMSSSignature(xmss.Sign(privkeys[0], last, message))
    assert spec.xmss_verify(xmss_pubkeys[0], message, signature)
    signature = spec.XMSSSignature(xmss.Sign(privkeys[0], spec.XMSS_LEAF_LIMIT, message))
    # A valid signature at a leaf that a later upgrade may use
    assert xmss.Verify(xmss_pubkeys[0], message, signature)
    assert not spec.xmss_verify(xmss_pubkeys[0], message, signature)
