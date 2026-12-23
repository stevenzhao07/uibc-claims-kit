#!/usr/bin/env python3
"""Receipt gate for the UIBC claims kit — v3: the row also says when and where it ran.

v2 made a row remember which maintainer list judged it. That closed one rewrite: promoting
an outsider into the list after the fact. It left two rewrites open, and both are cheap:

  * a row with no time can be copied forward forever. The day it was written is part of
    what it claims.
  * a row with no environment cannot be compared with anything. `cp313-linux-x86_64` and
    `cp27-win32` are not the same run, and a receipt that does not say which one it was is
    not a run you can check.

So v3 adds `ran_at` and `env`, and refuses rows that are impossible rather than merely
unusual: a date in the future, a date before the kit was frozen, an interpreter that does
not exist. It cannot prove a stranger's machine was what the tag says. It can refuse a row
manufactured after the fact from a template, which is how a copied row actually fails.

Line format (v3, one line, <=460 chars):

    uibc-kit-check v3 kit=0.8.0 digest=e94df5a19ad603b5 records=54 verdict=OK actor=<login> judged_against=<sha256_16> ran_at=<YYYY-MM-DDTHH:MMZ> env=<cpXXX-os-arch> history=checked

Usage:
    python receipt_check.py --line "<line>" --actor <login> [--json]
    python receipt_check.py --emit <login> [--env cp313-linux-x86_64] [--at 2026-12-10T09:00Z]
    python receipt_check.py --check-ledger ledger.jsonl
    python receipt_check.py --selftest

Exit 0 = accepted / ledger clean; 1 = refused / ledger has a red row; 2 = bad usage.
No code from a receipt is ever executed.
"""
import argparse
import datetime
import hashlib
import json
import os
import platform
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MAINT_FILE = os.path.join(HERE, "trust", "maintainers.json")
MAINT_HISTORY = os.path.join(HERE, "trust", "maintainers-history.jsonl")
KEYS_FILE = os.path.join(HERE, "trust", "keys.json")
KEYS_HISTORY = os.path.join(HERE, "trust", "keys-history.jsonl")
PAT = re.compile(
    r"^uibc-kit-check v3 kit=(?P<kit>[0-9A-Za-z.]+) digest=(?P<digest>[0-9a-f]{16}) "
    r"records=(?P<records>\d+) verdict=(?P<verdict>OK|FAILED) actor=(?P<actor>[A-Za-z0-9-]{1,39}) "
    r"judged_against=(?P<against>[0-9a-f]{16}) ran_at=(?P<ran_at>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}Z) "
    r"env=(?P<env>cp[0-9]{1,3}-(?:linux|win32|darwin)-(?:x86_64|arm64|aarch64|amd64)) history=checked"
    r"(?: sig=(?P<sig>[0-9a-f]{128}) key=(?P<key>[a-z0-9][a-z0-9._-]{0,15}))?$")
SIG_SUFFIX = re.compile(r" sig=[0-9a-f]{128} key=[a-z0-9][a-z0-9._-]{0,15}$")


def sha16(maint_file=None):
    maint_file = maint_file or MAINT_FILE
    return hashlib.sha256(open(maint_file, "rb").read()).hexdigest()[:16]


def read_maintainers(maint_file=None):
    """Missing list is not "nobody is a maintainer" — it is "everyone is us"."""
    maint_file = maint_file or MAINT_FILE
    if not os.path.exists(maint_file):
        return None
    return json.load(open(maint_file, encoding="utf-8"))


def kit_index(kit_dir):
    """Return (index, digest, error). Every path index.json declares must stay inside kit_dir.

    The index is the one thing here that names a file to read, so it is the one
    place where a path can come from a document rather than from the operator.
    Checking a kit copy you did not write is the intended use; following a
    declaration like ../whatever is not.
    """
    root = os.path.realpath(kit_dir)
    idx = json.load(open(os.path.join(kit_dir, "index.json"), encoding="utf-8"))
    acc = []
    for f in sorted(idx["files"], key=lambda x: x["path"]):
        target = os.path.realpath(os.path.join(kit_dir, f["path"].replace("/", os.sep)))
        if target != root and os.path.commonpath([target, root]) != root:
            return idx, None, "index.json declares %s, which escapes the kit dir" % f["path"]
        raw = open(target, "rb").read()
        if hashlib.sha256(raw).hexdigest() != f["sha256"]:
            return idx, None, None
        acc.append("%s\0%s\n" % (f["path"], f["sha256"]))
    return idx, hashlib.sha256("".join(acc).encode()).hexdigest(), None


def history(path=None):
    path = path or MAINT_HISTORY
    out = {}
    if not os.path.exists(path):
        return out
    for ln in open(path, encoding="utf-8"):
        ln = ln.strip()
        if ln:
            row = json.loads(ln)
            out[row["digest"]] = row
    return out


def read_keys(keys_file=None, keys_history=None):
    """Current keys, each carrying when it was added.

    `keys.json` alone would let a key be registered tomorrow and used to validate a row
    written today — the same rewrite the maintainer list already had a defence against.
    `keys-history.jsonl` is append-only and dated, so a key has a birth time. A row that
    predates its key's birth is refused.
    """
    keys_file = keys_file or KEYS_FILE
    keys_history = keys_history or KEYS_HISTORY
    out = {}
    if os.path.exists(keys_file):
        for k, v in json.load(open(keys_file, encoding="utf-8")).items():
            out[k] = dict(v)
            out[k].setdefault("added", None)
    if os.path.exists(keys_history):
        for ln in open(keys_history, encoding="utf-8"):
            ln = ln.strip()
            if not ln:
                continue
            row = json.loads(ln)
            k = row.get("key")
            if not k:
                continue
            out.setdefault(k, {})
            out[k].update({"pub": row.get("pub", out[k].get("pub")),
                           "holder": row.get("holder", out[k].get("holder")),
                           "added": row.get("added")})
            if row.get("revoked"):
                out[k]["revoked"] = row.get("revoked")
    return out


def signed_body(line):
    """The message a signature covers: the row with its own signature fields cut off.

    Signing the row including `sig=` would be circular; signing it excluding them means a
    signature cannot be lifted onto an edited row, because any edit changes the message.
    """
    return SIG_SUFFIX.sub("", line.strip()).encode()


def verify_row_signature(line, m, keys_file=None, keys_history=None, ran_at=None):
    """(state, detail) where state is 'ok' | 'none' | 'unknown-key' | 'bad' | 'key-too-new'."""
    sig_hex, keyid = m.group("sig"), m.group("key")
    if not sig_hex:
        return "none", "absent — the row proves shape and arithmetic, not who wrote it"
    keys = read_keys(keys_file, keys_history)
    if keyid not in keys:
        return "unknown-key", "key %s is not in trust/keys.json — an unregistered key proves nothing" % keyid
    if keys[keyid].get("revoked"):
        return "bad", "key %s was revoked at %s" % (keyid, keys[keyid]["revoked"])
    try:
        import ed25519_ref
    except Exception as e:
        return "bad", "cannot load ed25519_ref (%s); a signature that cannot be checked is not checked" % e
    pub = bytes.fromhex(keys[keyid]["pub"])
    if not ed25519_ref.verify(bytes.fromhex(sig_hex), signed_body(line), pub):
        return "bad", "signature does not cover this row as written (key %s)" % keyid
    added, ran = keys[keyid].get("added"), ran_at
    if added and ran and ran < added:
        return "key-too-new", ("key %s was registered at %s, after this row claims to have run (%s) — "
                               "a key cannot sign a row written before it existed" % (keyid, added, ran))
    how = "registered %s" % added if added else "registration time unknown (no keys-history entry)"
    return "ok", "key %s (%s, %s)" % (keyid, keys[keyid].get("holder", "unknown holder"), how)


def check(line, actor, kit_dir, maint_file=None, history_file=None, now=None,
          keys_file=None, require_sig=False, keys_history=None):
    """Returns (ok, rationale_list, standing)."""
    maint_file = maint_file or MAINT_FILE
    history_file = history_file or MAINT_HISTORY
    why = []
    if not isinstance(line, str) or len(line) > 460:
        return False, ["1 shape: line missing or longer than 460 chars"], "none"
    m = PAT.match(line.strip())
    if not m:
        return False, ["1 shape: does not match `uibc-kit-check v3 ... ran_at=... env=...`"], "none"
    why.append("1 shape: ok")
    n = int(m.group("records"))
    if not (1 <= n <= 200):
        return False, why + ["2 counts: records=%d outside 1..200" % n], "none"
    why.append("2 counts: ok (%d)" % n)

    idx, digest, kerr = kit_index(kit_dir)
    if kerr:
        return False, why + ["3 tree: " + kerr], "none"
    if digest is None:
        return False, why + ["3 tree: a vector file no longer matches index.json"], "none"
    if m.group("verdict") == "OK" and n != idx["records"]:
        return False, why + ["3 verdict: OK but records=%d, kit has %d" % (n, idx["records"])], "none"
    why.append("3 verdict: ok")

    if m.group("digest") != digest[:16]:
        return False, why + ["4 digest: line says %s, tree gives %s" % (m.group("digest"), digest[:16])], "none"
    why.append("4 digest: ok")
    if m.group("kit") != idx["kit_version"]:
        return False, why + ["5 kit: line says %s, tree is %s" % (m.group("kit"), idx["kit_version"])], "none"
    why.append("5 kit: ok (%s)" % idx["kit_version"])
    if actor != m.group("actor"):
        return False, why + ["6 actor: line names %s, caller is %s" % (m.group("actor"), actor)], "none"
    why.append("6 actor: ok (%s)" % actor)

    maint = read_maintainers(maint_file)
    if maint is None:
        return False, why + ["7 list: trust/maintainers.json is missing — with no list to check against, "
                            "every receipt counts as ours, never as outside"], "own dry run"
    hist = history(history_file)
    if not hist:
        return False, why + ["7 judged_against: no list history is present, so %s cannot be confirmed — "
                            "unchecked, not outside" % m.group("against")], "unchecked"
    snap = hist.get(m.group("against"))
    if snap is None:
        return False, why + ["7 judged_against: %s is not a version of the maintainer list this kit "
                            "ever committed — the row cites a list that never existed" % m.group("against")], "none"
    why.append("7 judged_against: ok (list v%s, %s)" % (snap.get("version"), m.group("against")))

    if actor in snap.get("maintainers", []):
        return False, why + ["8 standing: judged by list v%s, %s maintains this kit — own dry run, "
                            "never outside" % (snap.get("version"), actor)], "own dry run"
    why.append("8 standing: outside (per list v%s)" % snap.get("version"))

    now = now or datetime.datetime.now(datetime.timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=datetime.timezone.utc)
    try:
        ran = datetime.datetime.strptime(m.group("ran_at"), "%Y-%m-%dT%H:%MZ").replace(
            tzinfo=datetime.timezone.utc)
    except ValueError:
        return False, why + ["9 ran_at: %s is not a calendar date" % m.group("ran_at")], "none"
    if ran > now + datetime.timedelta(days=1):
        return False, why + ["9 ran_at: %s is in the future (now %s) — a row cannot come back from tomorrow"
                            % (m.group("ran_at"), now.strftime("%Y-%m-%dT%H:%MZ"))], "none"
    frozen = idx.get("frozen_at")
    if frozen:
        f = datetime.datetime.strptime(frozen, "%Y-%m-%d").replace(tzinfo=datetime.timezone.utc)
        if ran < f:
            return False, why + ["9 ran_at: %s predates the kit freeze (%s) — the run cannot have used "
                                "this tree" % (m.group("ran_at"), frozen)], "none"
    why.append("9 ran_at: ok (%s%s)" % (m.group("ran_at"), ", after freeze %s" % frozen if frozen else ""))

    mm = re.match(r"cp(\d{1,3})-", m.group("env"))
    digits = mm.group(1)
    ver = (int(digits[0]), int(digits[1:] or 0))
    if ver < (3, 8):
        return False, why + ["10 env: %s names Python %d.%d, below the kit floor 3.8"
                            % (m.group("env"), ver[0], ver[1])], "none"
    why.append("10 env: ok (%s)" % m.group("env"))

    now_d = sha16(maint_file=maint_file)
    if now_d != m.group("against"):
        if actor in maint.get("maintainers", []):
            return False, why + ["11 list moved: outside when written; current list %s makes %s a "
                                "maintainer — the list changed after the row was written" % (now_d, actor)], "list changed"
        why.append("11 list moved: list is now %s; standing unchanged" % now_d)
    else:
        why.append("11 list moved: no (list is %s)" % now_d)

    state, detail = verify_row_signature(line, m, keys_file=keys_file,
                                         keys_history=keys_history, ran_at=m.group("ran_at"))
    if state in ("bad", "unknown-key", "key-too-new"):
        return False, why + ["12 signature: %s — refused" % detail], "none"
    if state == "none":
        if require_sig:
            return False, why + ["12 signature: absent and this call requires one"], "none"
        why.append("12 signature: absent (unsigned; authorship unproven, and the row says so)")
    else:
        why.append("12 signature: ok (%s)" % detail)
    return True, why, "outside"


def sign_line(line, sk_hex, keyid):
    """Append sig=/key= to a row. The private key never lives in this repo."""
    import ed25519_ref
    sk = bytes.fromhex(sk_hex)
    sig = ed25519_ref.sign(signed_body(line), sk, ed25519_ref.publickey(sk))
    return "%s sig=%s key=%s" % (line.strip(), sig.hex(), keyid)


def detect_env():
    """The tag a row gets when nobody says otherwise: this interpreter, this OS, this CPU.

    Until 0.7.1 the default was the literal string `cp313-linux-x86_64`, so a Windows box
    emitted a Linux row. `env` exists so two runs can be told apart; a tag nobody measured is
    a tag nobody can compare.
    """
    v = sys.version_info
    plat = {"win32": "win32", "cygwin": "win32", "darwin": "darwin"}.get(sys.platform, sys.platform)
    mach = (platform.machine() or "unknown").lower()
    mach = {"amd64": "x86_64", "arm64": "aarch64"}.get(mach, mach)
    return "cp%d%d-%s-%s" % (v[0], v[1], plat, mach)


def expected_line(kit_dir, actor, env=None, at=None, maint_file=None,
                  sk_hex=None, keyid="k1"):
    env = env or detect_env()
    idx, digest, _ = kit_index(kit_dir)
    at = at or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    line = ("uibc-kit-check v3 kit=%s digest=%s records=%d verdict=OK actor=%s judged_against=%s "
            "ran_at=%s env=%s history=checked") % (
        idx["kit_version"], digest[:16], idx["records"], actor, sha16(maint_file=maint_file), at, env)
    return sign_line(line, sk_hex, keyid) if sk_hex else line


def check_ledger(path, kit_dir):
    rows, bad = [], []
    for i, x in enumerate(open(path, encoding="utf-8"), 1):
        if not x.strip():
            continue
        try:
            rows.append(json.loads(x))
        except Exception:
            bad.append(i)
    if bad:
        for i in bad:
            print("line %d is not JSON - refused by line number" % i)
        return 1
    if not rows:
        print("0 rows -- no receipt from anyone has arrived")
        return 0
    red = 0
    for i, r in enumerate(rows, 1):
        line = r.get("line", "")
        actor = r.get("actor") or (line.split("actor=")[-1].split()[0] if "actor=" in line else "")
        ok, why, standing = check(line, actor, kit_dir)
        if standing == "list changed":
            print("%3d %-12s %s  <- list changed after the row; look at the list, not the row" % (i, standing, line[:100]))
        elif ok:
            print("%3d %-12s %s" % (i, standing, line[:100]))
        else:
            red += 1
            print("%3d %-12s %s" % (i, standing, line[:100]))
            for w in why:
                if not w.startswith(("1 ", "2 ", "3 ", "4 ", "5 ", "6 ")):
                    print("        ", w)
    print("%d rows, %d red" % (len(rows), red))
    return 0 if red == 0 else 1


def selftest(kit_dir):
    good = expected_line(kit_dir, "outside-runner", at="2026-12-20T09:00Z")
    own = expected_line(kit_dir, "zhaoxinghua09-cell", at="2026-12-20T09:00Z")
    cur16 = good.split("judged_against=")[1][:16]
    old = sorted(d for d in history() if d != cur16)
    after = "2026-12-20T09:00Z"
    cases = [
        ("clean outside receipt", good, "outside-runner", True),
        ("own dry run", own, "zhaoxinghua09-cell", False),
        ("digest wrong", good.replace("digest=" + good.split("digest=")[1][:16], "digest=" + "0" * 16), "outside-runner", False),
        ("record count wrong", good.replace("records=" + good.split("records=")[1].split()[0],
                                            "records=" + str(int(good.split("records=")[1].split()[0]) - 1)),
         "outside-runner", False),
        ("v2 line rejected", good.replace(" v3 ", " v2 "), "outside-runner", False),
        ("history token removed", good.replace(" history=checked", ""), "outside-runner", False),
        ("actor mismatch", good.replace("actor=outside-runner", "actor=someone-other"), "outside-runner", False),
        ("verdict invented", good.replace("verdict=OK", "verdict=PROBABLY"), "outside-runner", False),
        ("judged_against invented", good.replace(cur16, "f" * 16), "outside-runner", False),
        ("ran_at in the future", good.replace(after, "2031-01-01T00:00Z"), "outside-runner", False),
        ("ran_at before the freeze", good.replace(after, "2026-01-01T00:00Z"), "outside-runner", False),
        ("env python 2.7", good.replace(detect_env(), "cp27-linux-x86_64"), "outside-runner", False),
        ("env python 2.7, win32 tag", good.replace(detect_env(), "cp27-win32-x86_64"), "outside-runner", False),
        ("too long", good + " " + "x" * 460, "outside-runner", False),
    ]
    if old:
        cases.append(("row written before the list moved", good.replace(cur16, old[0]), "outside-runner", True))

    # 12. signature. A throwaway key is registered in a temp file; the private half exists
    # only inside this function, which is the only way to test signing without shipping a key.
    import tempfile
    import ed25519_ref
    test_sk = hashlib.sha512(b"uibc-kit selftest key, throwaway").hexdigest()[:64]
    test_pub = ed25519_ref.publickey(bytes.fromhex(test_sk)).hex()
    tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
    json.dump({"t1": {"pub": test_pub, "holder": "selftest key"}}, tmp)
    tmp.close()

    def hist_file(added):
        f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8")
        f.write(json.dumps({"key": "t1", "pub": test_pub, "added": added,
                            "holder": "selftest key", "version": 1}) + "\n")
        f.close()
        return f.name

    early, late = hist_file("2026-12-20T00:00Z"), hist_file("2026-12-20T12:00Z")
    signed = sign_line(good, test_sk, "t1")
    sig_hex = signed.split("sig=")[1].split()[0]
    cases2 = [
        ("signed by a registered key", signed, "outside-runner", True, False, early),
        ("one character of the signature changed",
         signed.replace(sig_hex, sig_hex[:64] + ("0" if sig_hex[64] != "0" else "1") + sig_hex[65:]),
         "outside-runner", False, False, early),
        ("row edited after signing",
         signed.replace(after, "2026-12-20T10:30Z"), "outside-runner", False, False, early),
        ("signed by an unregistered key",
         signed.replace("key=t1", "key=nobody"), "outside-runner", False, False, early),
        ("unsigned row, signature not required", good, "outside-runner", True, False, early),
        ("unsigned row, signature required", good, "outside-runner", False, True, early),
        ("key registered after the row ran", signed, "outside-runner", False, False, late),
    ]
    extra_ok = 0
    for name, line, actor, want, need, hist in cases2:
        got, why, standing = check(line, actor, kit_dir, keys_file=tmp.name,
                                   require_sig=need, keys_history=hist)
        passed = (got == want)
        extra_ok += 1 if passed else 0
        print("  %-4s %-38s got=%-5s want=%-5s standing=%s"
              % ("ok" if passed else "FAIL", name, got, want, standing))
        if not passed:
            for w in why:
                print("        ", w)
    for f in (tmp.name, early, late):
        os.unlink(f)
    ok = 0
    for name, line, actor, want in cases:
        got, why, standing = check(line, actor, kit_dir)
        passed = (got == want)
        ok += 1 if passed else 0
        print("  %-4s %-32s got=%-5s want=%-5s standing=%s" % ("ok" if passed else "FAIL", name, got, want, standing))
        if not passed:
            for w in why:
                print("        ", w)
    live = detect_env()
    emitted = expected_line(kit_dir, "outside-runner", at=after).split("env=")[1].split()[0]
    real_plat = {"win32": "win32", "cygwin": "win32", "darwin": "darwin"}.get(sys.platform, sys.platform)
    env_ok = (emitted == live) and ("cp%d%d-" % sys.version_info[:2] in live) and (live.split("-")[1] == real_plat)
    cases2.append(("env tag = this interpreter", "", "", True, False, None))
    extra_ok += 1 if env_ok else 0
    print("  %-4s %-38s emitted=%s live=%s" % ("ok" if env_ok else "FAIL", "env tag = this interpreter", emitted, live))
    print("%d/%d selftest" % (ok + extra_ok, len(cases) + len(cases2)))
    return 0 if (ok == len(cases) and extra_ok == len(cases2)) else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--line")
    ap.add_argument("--actor")
    ap.add_argument("--kit", default=HERE)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--emit", metavar="ACTOR")
    ap.add_argument("--env", default=None, help="default: detected from this interpreter")
    ap.add_argument("--at")
    ap.add_argument("--check-ledger", metavar="LEDGER")
    ap.add_argument("--sign-key", metavar="SK_HEX", help="with --emit: sign the row with this secret key")
    ap.add_argument("--key-id", default="k1")
    ap.add_argument("--keys", default=KEYS_FILE)
    ap.add_argument("--require-signature", action="store_true")
    a = ap.parse_args()
    if a.emit:
        # point 5: --emit used to print verdict=OK without running anything, so
        # redone sums made a failing row say OK. Emit now happens after the run
        # and cannot disagree with it.
        import subprocess
        rc = subprocess.call([sys.executable, os.path.join(a.kit, "runner.py")],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if rc != 0:
            sys.stderr.write("refused to emit: runner.py returns %d on this tree; "
                             "a receipt line would say OK about a tree that is not\n" % rc)
            return 1
        print(expected_line(a.kit, a.emit, env=a.env, at=a.at, sk_hex=a.sign_key, keyid=a.key_id))
        return 0
    if a.selftest:
        return selftest(a.kit)
    if a.check_ledger:
        return check_ledger(a.check_ledger, a.kit)
    if not (a.line and a.actor):
        sys.stderr.write("usage: --line ... --actor ... | --emit ACTOR [--sign-key HEX] | "
                         "--check-ledger F | --selftest\n")
        return 2
    ok, why, standing = check(line=a.line, actor=a.actor, kit_dir=a.kit,
                             keys_file=a.keys, require_sig=a.require_signature)
    if a.json:
        print(json.dumps({"accepted": ok, "standing": standing,
                          "signed": any(w.startswith("12 signature: ok") for w in why),
                          "checks": why}, ensure_ascii=False))
    else:
        for w in why:
            print("  ", w)
        print("VERDICT:", "ACCEPTED standing=%s" % standing if ok else "REFUSED standing=%s" % standing)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
