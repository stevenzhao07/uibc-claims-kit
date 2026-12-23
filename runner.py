#!/usr/bin/env python3
"""UIBC claims kit — reference runner (v0.9.0).

What this checks: a *claim record* — the thing a seat wants counted as evidence —
against four rules taken from our own doctrine, and nothing else. It does not
check whether the claim is true; it checks whether the claim is in a shape where
truth could be checked by someone else.

  R1 no_binding      a claim with no evidence pointer is refused
  R2 absent          evidence that is pointed at but not reachable is ABSENT,
                     not PASS — absence is a signal, never a tick
  R3 digest_mismatch a claim that pins bytes must pin the bytes we get back
  R4 self_format     a claimant may not prove a claim by their own format
  R5 unread_number   every number a claim states must be readable in its evidence

Verdicts are a closed set: ACCEPT / REFUSE(reason) / ABSENT / UNREADABLE / NOT_RUN.
UNREADABLE means bytes exist and their digest holds but this kit has no reader
for that shape.  NOT_RUN means the record explicitly says the evaluation was not
executed.  Neither is a pass and neither is an accusation against the claimant.
A record that cannot be placed in the set is refused, never defaulted to ACCEPT.

Usage:
    python runner.py            # run the corpus named by index.json
    python runner.py --verbose
"""
import base64
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

ACCEPT = ("ACCEPT", None)
KNOWN_KINDS = ("url", "bytes")   # anything else is refused, never defaulted
ABSENT = ("ABSENT", "evidence pointed at but not reachable")


def _sha(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def _readable_text(ev, raw):
    """(text, unreadable_reason) for a byte-shaped evidence value.

    The kit only has a UTF-8 text reader.  Media types it has no reader for are
    UNREADABLE, not a malformed claim.  JSON is left as text here; this kit
    checks shape and number readability, not a canonicalization.
    """
    media_type = str(ev.get("media_type") or "text/plain").split(";", 1)[0].strip().lower()
    if media_type not in ("text/plain", "text/markdown", "text/csv", "application/json"):
        return None, "no_reader"
    try:
        return raw.decode("utf-8"), None
    except UnicodeDecodeError:
        return None, "invalid_utf8"


def verdict(rec):
    ev = rec.get("evidence") or {}
    by = rec.get("by") or {}
    proof = rec.get("proof") or {}

    # R1
    if not ev or ev.get("kind") in (None, "none"):
        return ("REFUSE", "no_binding")
    if ev.get("kind") not in KNOWN_KINDS:
        # point 4 (Konrad, 2026-12-22): an unknown kind used to fall through to
        # ACCEPT. The docstring said the set was closed; now the code says it.
        return ("REFUSE", "unknown_evidence_kind")
    evaluation = rec.get("evaluation")
    if isinstance(evaluation, dict) and evaluation.get("ran") is False:
        return ("NOT_RUN", "not_run")
    # R2
    if ev.get("kind") == "url" and not ev.get("reachable", False):
        return ABSENT
    # R3
    text = ev.get("body") or ""
    if ev.get("kind") == "bytes":
        if "body_base64" in ev:
            try:
                raw = base64.b64decode(ev["body_base64"], validate=True)
            except (ValueError, TypeError):
                return ("UNREADABLE", "invalid_base64")
            if ev.get("sha256") != _sha_bytes(raw):
                return ("REFUSE", "digest_mismatch")
            if not raw.strip():
                return ("REFUSE", "no_binding")
            text, why = _readable_text(ev, raw)
            if why:
                return ("UNREADABLE", why)
        else:
            body = ev.get("body")
            if not isinstance(body, str) or ev.get("sha256") != _sha(body):
                return ("REFUSE", "digest_mismatch")
            if not body.strip():
                return ("REFUSE", "no_binding")
            text = body
    # R4
    if by.get("role") == "claimant" and proof.get("kind") == "format":
        return ("REFUSE", "self_format")
    # R5
    for n in rec.get("numbers") or []:
        # point 8: the number is read as a number, not found as digits inside
        # another number ("3" inside "13 files" is not a reading).
        if not re.search(r"(?<![0-9.])" + re.escape(str(n)) + r"(?![0-9])", text):
            return ("REFUSE", "unread_number")
    return ACCEPT


def main(argv):
    verbose = "--verbose" in argv
    idx = json.load(open(os.path.join(HERE, "index.json"), encoding="utf-8"))
    total_checks = 0
    fails = []
    acc = []
    for f in sorted(idx["files"], key=lambda x: x["path"]):
        p = os.path.join(HERE, f["path"])
        raw = open(p, "rb").read()
        got_hash = hashlib.sha256(raw).hexdigest()
        if got_hash != f["sha256"]:
            fails.append("%s: bytes differ from index" % f["path"])
            continue
        acc.append("%s\0%s\n" % (f["path"], got_hash))
        doc = json.loads(raw.decode("utf-8"))
        for rec in doc["records"]:
            total_checks += 1
            got, reason = verdict(rec)
            want = rec["expected_verdict"]
            want_reason = rec.get("expected_reason")
            if want not in ("ACCEPT", "ABSENT") and want_reason is None:
                # point 6: a missing expectation used to pass.
                fails.append("%s: expected_verdict=%s with no expected_reason" % (rec["id"], want))
                continue
            ok = got == want and (want_reason is None or reason == want_reason)
            if verbose:
                print("  %-4s %-34s got=%s/%s want=%s/%s" % ("ok" if ok else "FAIL", rec["id"], got, reason, want, want_reason))
            if not ok:
                fails.append("%s: expected %s/%s, got %s/%s" % (rec["id"], want, want_reason, got, reason))
    # sha256_extra pins the gates and pages around the corpus. Until 2026-12-11
    # nothing read it, so four doc/version commits left five of its hashes stale
    # while every gate stayed green. A pin nobody checks is a comment.
    pins = idx.get("sha256_extra")
    if not isinstance(pins, dict) or not pins:
        fails.append("sha256_extra missing or empty: no pin is not a pass")
        pins = {}
    for required in ("runner.py", "check_all.py", "receipt_check.py", "cases_ext.py",
                     "coverage.py", "mutate.py", "test_ed25519.py", "ed25519_ref.py",
                     "trust/maintainers.json", "trust/maintainers-history.jsonl"):
        if required not in pins:
            fails.append("%s: gate not pinned in sha256_extra" % required)
    for path, want in sorted(pins.items()):
        p = os.path.realpath(os.path.join(HERE, path))
        if os.path.commonpath([p, os.path.realpath(HERE)]) != os.path.realpath(HERE):
            fails.append("%s: sha256_extra path escapes the kit dir" % path)
        elif not os.path.isfile(p):
            fails.append("%s: pinned in sha256_extra but missing" % path)
        elif hashlib.sha256(open(p, "rb").read()).hexdigest() != want:
            fails.append("%s: bytes differ from index sha256_extra (stale pin or edited file)" % path)
    # point 6: the declared count was never compared with what ran, so a deleted
    # vector file passed once the sums were redone.
    if idx.get("records") != total_checks:
        fails.append("index says records=%s, the corpus ran %d" % (idx.get("records"), total_checks))
    digest = hashlib.sha256("".join(acc).encode("utf-8")).hexdigest()
    print("files: %d  records: %d  checks: %d" % (len(acc), total_checks, total_checks))
    print("evaluated-set digest: sha256:" + digest)
    if idx.get("evaluated_set_digest", "").split(":")[-1] != digest:
        fails.append("evaluated-set digest does not match index")
    if fails:
        print("SHAPE CHECK FAILED:")
        for f in fails:
            print("  -", f)
        return 1
    print("SHAPE CHECK: %d files, %d records, %d checks, no truth claim, sha256:%s" % (len(acc), total_checks, total_checks, digest))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
