"""
A second leanXMSS implementation, written from the leanXMSS specification
(leanVM doc/lean_xmss/main.tex, steps 1 to 9) and sharing no code with
py-lean-pq. The XMSS verify vectors are checked against it, so that every
output is the answer of two implementations, and it builds the cases that
py-lean-pq cannot make on purpose, such as a signature whose chains and path
are right but whose digest is not a codeword.

It is slow and for tests only. Keccak-256 and SHAKE256 come from pycryptodome.
"""

from functools import lru_cache

from Crypto.Hash import keccak, SHAKE256

N = 20
CHAINS = 80
CHAIN_LENGTH = 4
TARGET_SUM = 160
HEIGHT = 32
CONTEXT = b"leanXMSS:h32w4T160"
PUBKEY_SIZE = 2 * N
MESSAGE_SIZE = 40
SIGNATURE_SIZE = 4 + N * (1 + CHAINS + HEIGHT)

# Address types
CHAIN_STEP = 0
ONE_TIME_PUBKEY = 1
TREE_NODE = 2
CHAIN_START = 5
SURROGATE_NODE = 8
KEYS = 9


def _keccak(x: bytes) -> bytes:
    return keccak.new(digest_bits=256, data=x).digest()


def _shake(x: bytes, length: int) -> bytes:
    return SHAKE256.new(x).read(length)


def _address(t: int, e: int = 0, w2: int = 0, w3: int = 0) -> bytes:
    # Layer and tree are always 0.
    return (
        bytes(1)
        + bytes(8)
        + t.to_bytes(1, "big")
        + e.to_bytes(4, "big")
        + w2.to_bytes(4, "big")
        + w3.to_bytes(4, "big")
    )


def _th(P: bytes, address: bytes, x: bytes) -> bytes:
    return _keccak(P + address + x)[:N]


def _framed(message: bytes) -> bytes:
    return bytes([0, len(CONTEXT)]) + CONTEXT + message


def digits(R: bytes, P: bytes, root: bytes, message: bytes, e: int) -> list[int]:
    """The 80 base-4 digits of the digest of key e (step 4)."""
    D = _keccak(R + P + root + _framed(message) + e.to_bytes(4, "big"))
    return [(D[i // 4] >> (6 - 2 * (i % 4))) & 3 for i in range(CHAINS)]


def _walk(P: bytes, e: int, i: int, position: int, value: bytes, steps: int) -> bytes:
    for mu in range(position, position + steps):
        value = _th(P, _address(CHAIN_STEP, e, i, mu), value)
    return value


def verify(pubkey: bytes, message: bytes, signature: bytes) -> bool:
    """Step 9: accept exactly when the digest is a codeword and the fold reaches the root."""
    pubkey, message, signature = bytes(pubkey), bytes(message), bytes(signature)
    if len(pubkey) != PUBKEY_SIZE or len(message) != MESSAGE_SIZE:
        return False
    if len(signature) != SIGNATURE_SIZE:
        return False
    root, P = pubkey[:N], pubkey[N:]
    e = int.from_bytes(signature[:4], "little")
    R = signature[4 : 4 + N]
    values = [signature[4 + N * (1 + i) : 4 + N * (2 + i)] for i in range(CHAINS + HEIGHT)]
    chain_values, path = values[:CHAINS], values[CHAINS:]
    x = digits(R, P, root, message, e)
    if sum(x) != TARGET_SUM:
        return False
    ends = b"".join(
        _walk(P, e, i, x[i], chain_values[i], CHAIN_LENGTH - 1 - x[i]) for i in range(CHAINS)
    )
    node = _th(P, _address(ONE_TIME_PUBKEY, e), ends)
    for level in range(HEIGHT):
        address = _address(TREE_NODE, 0, level + 1, e >> (level + 1))
        pair = path[level] + node if (e >> level) & 1 else node + path[level]
        node = _th(P, address, pair)
    return node == root


class PrunedKey:
    """A key of seed S pruned to the leaf indices first to last (steps 1 and 8)."""

    def __init__(self, S: bytes, first: int, last: int):
        self.S, self.first, self.last = S, first, last
        keys = _shake(
            b"leanXMSS"
            + bytes(4)
            + first.to_bytes(4, "big")
            + last.to_bytes(4, "big")
            + _address(KEYS)
            + S,
            N + 32,
        )
        self.P, self._prf = keys[:N], keys[N:]
        self._nodes: dict[tuple[int, int], bytes] = {}
        self.root = self._node(HEIGHT, 0)
        self.public_key = self.root + self.P

    def _starts(self, e: int) -> list[bytes]:
        starts = _shake(self.P + _address(CHAIN_START, e) + self.S, CHAINS * N)
        return [starts[N * i : N * (i + 1)] for i in range(CHAINS)]

    def _node(self, level: int, j: int) -> bytes:
        if (level, j) not in self._nodes:
            if level < HEIGHT and (j < self.first >> level or j > self.last >> level):
                value = _shake(self.P + _address(SURROGATE_NODE, 0, level, j) + self.S, N)
            elif level == 0:
                ends = b"".join(
                    _walk(self.P, j, i, 0, start, CHAIN_LENGTH - 1)
                    for i, start in enumerate(self._starts(j))
                )
                value = _th(self.P, _address(ONE_TIME_PUBKEY, j), ends)
            else:
                children = self._node(level - 1, 2 * j) + self._node(level - 1, 2 * j + 1)
                value = _th(self.P, _address(TREE_NODE, 0, level, j), children)
            self._nodes[(level, j)] = value
        return self._nodes[(level, j)]

    def _signature(self, e: int, R: bytes, x: list[int]) -> bytes:
        chain_values = [
            _walk(self.P, e, i, 0, start, x[i]) for i, start in enumerate(self._starts(e))
        ]
        path = [self._node(level, (e >> level) ^ 1) for level in range(HEIGHT)]
        return e.to_bytes(4, "little") + R + b"".join(chain_values) + b"".join(path)

    def sign_with_digit_sum(
        self,
        message: bytes,
        e: int,
        digit_sum: int,
        claimed_pubkey: bytes | None = None,
        claimed_leaf: int | None = None,
    ) -> bytes:
        """
        Sign the message at leaf e with the first randomizer from R_0 on whose
        digits sum to digit_sum. With TARGET_SUM this is the specification's
        signature (step 3). With another sum, the chain values and the path are
        right for the digits, and only the codeword check rejects it.

        The digits are those a verifier computes for claimed_pubkey and
        claimed_leaf, by default this key's public key and e. The signature
        names claimed_leaf, but its chain values and path are leaf e's of this
        key. With another claim and TARGET_SUM, it passes the codeword check and
        is rejected only after the chains and the path are computed.
        """
        assert self.first <= e <= self.last
        pubkey = self.public_key if claimed_pubkey is None else bytes(claimed_pubkey)
        leaf = e if claimed_leaf is None else claimed_leaf
        root, P = pubkey[:N], pubkey[N:]
        message = bytes(message)
        R0 = _keccak(self._prf + self.P + _framed(message) + e.to_bytes(4, "big"))[:N]
        start = int.from_bytes(R0, "big")
        for i in range(2**32):
            R = ((start + i) % 2**160).to_bytes(N, "big")
            x = digits(R, P, root, message, leaf)
            if sum(x) == digit_sum:
                return leaf.to_bytes(4, "little") + self._signature(e, R, x)[4:]
        raise ValueError("no randomizer")

    def sign(self, message: bytes, e: int) -> bytes:
        return self.sign_with_digit_sum(message, e, TARGET_SUM)


@lru_cache(maxsize=8)
def pruned_key(S: bytes, first: int, last: int) -> PrunedKey:
    return PrunedKey(S, first, last)
