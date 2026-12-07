from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.keys import privkeys, xmss_pubkeys
from eth_consensus_specs.utils import xmss


@with_phases([PQ])
@spec_state_test
def test_xmss_verify_rejects_leaf_zero(spec, state):
    message = spec.Bytes32(b"\x42" * 32)
    at_leaf_1 = spec.XMSSSignature(xmss.Sign(privkeys[0], 1, message))
    at_leaf_0 = spec.XMSSSignature(xmss.Sign(privkeys[0], 0, message))
    assert spec.xmss_verify(xmss_pubkeys[0], message, at_leaf_1)
    # A valid signature at leaf 0, which the proofs of possession use
    assert xmss.Verify(xmss_pubkeys[0], message, at_leaf_0)
    assert not spec.xmss_verify(xmss_pubkeys[0], message, at_leaf_0)
