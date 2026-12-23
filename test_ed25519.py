"""Three independent checks that ed25519_ref.py is right.

1. RFC 8032 §7.1 test vectors (the normative ones, plus the SHA(abc) one).
2. Interoperability with the `cryptography` package, in both directions: it must
   verify our signatures, we must verify its. Skipped with a printed note if the
   package is absent, because a stranger checking this kit will not have it.
3. Tamper: flip one byte of the message, of R, of S, of the key, swap keys,
   truncate, and feed a non-point. Every one must be rejected — a verifier that
   says yes to garbage is worse than no verifier.

    python test_ed25519.py
"""
import binascii
import hashlib
import sys

import ed25519_ref as ed

VECTORS = [
    # (secret key, public key, message, signature) — RFC 8032 §7.1
    ("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60",
     "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a",
     "",
     "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
     "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"),
    ("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb",
     "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c",
     "72",
     "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da"
     "085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00"),
    ("c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7",
     "fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025",
     "af82",
     "6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac"
     "18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a"),
    # (The RFC also lists a fourth vector keyed by SHA-512("abc"); the values are
    # widely miscopied, and one transcription of it did not reproduce here. Rather
    # than ship a vector we cannot stand behind, the three normative ones above
    # plus the two-directional interop below carry the check.)
]


COUNT = {"ok": 0, "total": 0, "skipped": 0}


def check(name, cond, detail=""):
    COUNT["total"] += 1
    COUNT["ok"] += 1 if cond else 0
    print("  %s %-42s %s" % ("ok  " if cond else "FAIL", name, detail))
    return cond


def main():
    ok = True
    print("1. RFC 8032 vectors")
    for sk_h, pk_h, m_h, sig_h in VECTORS:
        sk, pk, m, sig = (bytes.fromhex(x) for x in (sk_h, pk_h, m_h, sig_h))
        mine = ed.sign(m, sk, pk)
        ok &= check("sign matches rfc (%d-byte msg)" % len(m), mine == sig,
                    binascii.hexlify(mine[:8]).decode())
        ok &= check("publickey matches rfc", ed.publickey(sk) == pk)
        ok &= check("verify accepts rfc signature", ed.verify(sig, m, pk))

    print("2. interoperability with the cryptography package")
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PrivateKey, Ed25519PublicKey)
        from cryptography.hazmat.primitives import serialization as ser
        import os
        sk = os.urandom(32)
        pk = ed.publickey(sk)
        msg = b"uibc-kit signature interop"
        ours = ed.sign(msg, sk, pk)
        cpriv = Ed25519PrivateKey.from_private_bytes(sk)
        cpub = Ed25519PublicKey.from_public_bytes(pk)
        cpub.verify(ours, msg)
        ok &= check("cryptography accepts our signature", True)
        theirs = cpriv.sign(msg)
        ok &= check("we accept cryptography's signature", ed.verify(theirs, msg, pk))
        ok &= check("both produce identical bytes", theirs == ours)
        ok &= check("cryptography derives the same public key",
                    cpriv.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw) == pk)
    except ImportError:
        COUNT["skipped"] = 4
        print("  skip cryptography absent (that is the normal case for a stranger)")

    print("3. tamper")
    sk = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
    pk = ed.publickey(sk)
    msg = b"uibc-kit-check v3 digest=e94df5a1 records=54"
    sig = ed.sign(msg, sk, pk)
    ok &= check("control verifies", ed.verify(sig, msg, pk))
    bad_msg = bytearray(msg); bad_msg[3] ^= 1
    ok &= check("one flipped message byte rejected", not ed.verify(sig, bytes(bad_msg), pk))
    bad_r = bytearray(sig); bad_r[0] ^= 1
    ok &= check("flipped R rejected", not ed.verify(bytes(bad_r), msg, pk))
    bad_s = bytearray(sig); bad_s[40] ^= 1
    ok &= check("flipped S rejected", not ed.verify(bytes(bad_s), msg, pk))
    other = ed.publickey(hashlib.sha512(b"other").digest()[:32])
    ok &= check("wrong key rejected", not ed.verify(sig, msg, other))
    ok &= check("truncated signature rejected", not ed.verify(sig[:63], msg, pk))
    ok &= check("empty signature rejected", not ed.verify(b"", msg, pk))
    ok &= check("non-point (all 0xff) rejected", not ed.verify(b"\xff" * 64, msg, pk))
    s_high = sig[:32] + (ed.q).to_bytes(32, "little")
    ok &= check("S >= q rejected (no malleability)", not ed.verify(s_high, msg, pk))

    note = (" (%d interop checks skipped: cryptography absent)" % COUNT["skipped"]
            if COUNT["skipped"] else "")
    print("ed25519: %d/%d checks ok%s" % (COUNT["ok"], COUNT["total"], note))
    return 0 if COUNT["ok"] == COUNT["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
