"""Ed25519, pure standard library. RFC 8032 §5.1 reference algorithm.

This exists so that a receipt row can be signed and verified by someone who has
nothing installed. `pip install pynacl` is a fine answer for us and a bad one for
the person we are asking to check our work, which is the whole point of a
zero-install kit.

It is the RFC's own reference construction (extended coordinates, recursive
double-and-add), transcribed rather than optimised: verification takes a few
milliseconds, signing a few more, and neither is on any hot path here. Do not use
this to protect anything — it is not constant time, and this kit is for evidence,
not secrecy.

Correctness is checked three ways in `test_ed25519.py`: RFC 8032 §7.1 vectors,
interoperability with the `cryptography` package in both directions, and a
tamper suite. If all three pass, the transcription is right; if any fails, the
kit refuses to call a signature valid.
"""

import hashlib

p = 2 ** 255 - 19
q = 2 ** 252 + 27742317777372353535851937790883648493
d = -121665 * pow(121666, p - 2, p) % p
I = pow(2, (p - 1) // 4, p)


def _H(m):
    return hashlib.sha512(m).digest()


def _inv(x):
    return pow(x, p - 2, p)


def _xrecover(y):
    xx = (y * y - 1) * _inv(d * y * y + 1)
    x = pow(xx, (p + 3) // 8, p)
    if (x * x - xx) % p != 0:
        x = (x * I) % p
    if x % 2 != 0:
        x = p - x
    return x


_By = 4 * _inv(5) % p
_Bx = _xrecover(_By)
B = [_Bx % p, _By % p, 1, (_Bx * _By) % p]


def _edwards(P, Q):
    x1, y1, z1, t1 = P
    x2, y2, z2, t2 = Q
    x3 = (x1 * y2 + x2 * y1) * _inv(1 + d * t1 * t2)
    y3 = (y1 * y2 + x1 * x2) * _inv(1 - d * t1 * t2)
    z3 = z1 * z2 % p
    return [x3 % p, y3 % p, z3, x3 * y3 % p]


def _scalarmult(P, e):
    if e == 0:
        return [0, 1, 1, 0]
    Q = _scalarmult(P, e // 2)
    Q = _edwards(Q, Q)
    if e & 1:
        Q = _edwards(Q, P)
    return Q


def _encodeint(y):
    return int.to_bytes(y, 32, "little")


def _encodepoint(P):
    x, y, z, _ = P
    zi = _inv(z)
    x = x * zi % p
    y = y * zi % p
    return int.to_bytes(y | ((x & 1) << 255), 32, "little")


def _bit(h, i):
    return (h[i // 8] >> (i % 8)) & 1


def _decodepoint(s):
    if len(s) != 32:
        raise ValueError("point must be 32 bytes")
    y = int.from_bytes(s, "little") & ((1 << 255) - 1)
    if y >= p:
        raise ValueError("y out of range")
    x = _xrecover(y)
    if x & 1 != _bit(s, 255):
        x = p - x
    P = [x, y, 1, x * y % p]
    if not _isoncurve(P):
        raise ValueError("point not on curve")
    return P


def _isoncurve(P):
    x, y, z, t = P
    zi = _inv(z)
    x = x * zi % p
    y = y * zi % p
    return (-x * x + y * y - 1 - d * x * x * y * y) % p == 0


def _secret_expand(sk):
    if len(sk) != 32:
        raise ValueError("secret key must be 32 bytes")
    h = _H(sk)
    a = 2 ** 254 + sum(2 ** i * _bit(h, i) for i in range(3, 254))
    return a, h[32:]


def publickey(sk):
    a, _ = _secret_expand(sk)
    return _encodepoint(_scalarmult(B, a))


def _hint(m):
    h = _H(m)
    return sum(2 ** i * _bit(h, i) for i in range(512))


def sign(m, sk, pk=None):
    a, prefix = _secret_expand(sk)
    if pk is None:
        pk = publickey(sk)
    r = _hint(prefix + m)
    R = _scalarmult(B, r)
    S = (r + _hint(_encodepoint(R) + pk + m) * a) % q
    return _encodepoint(R) + _encodeint(S)


def verify(sig, m, pk):
    """True only for a well-formed signature over m by pk. Never raises on bad input."""
    try:
        if len(sig) != 64 or len(pk) != 32:
            return False
        R = _decodepoint(sig[:32])
        A = _decodepoint(pk)
        S = int.from_bytes(sig[32:], "little")
        if S >= q:
            return False
        return _scalarmult(B, S) == _edwards(R, _scalarmult(A, _hint(sig[:32] + pk + m)))
    except Exception:
        return False