#!/usr/bin/env python3
"""Mutation check: a green self-test means nothing until you break the checker and watch it go red.

The failure this catches is not a bug in the gate — it is a **vacuous test suite**. On
2026-12-10 this repo shipped a gate whose `env` regex could not match `cp313`. Every normal
line was rejected on shape, so twelve of fourteen self-test cases "passed" for the wrong
reason: the cases expecting False got False. The suite was green and the gate was broken.

From 0.4.0 the same knife is applied to the coverage gate, because that gate decides what
*counts as looked at* — a coverage check nobody has tried to fool is a number without a source.

Eleven mutants (7 receipt, 3 coverage, 1 ed25519), applied to a throwaway copy each time:

  receipt_check.py
    always-accept    check() returns True for everything
    always-refuse    check() returns False for everything
    ignore-actor     check() forgets the maintainer test (own dry run becomes outside)
    env-not-detected the env tag goes back to a typed literal
    sig-always-ok / sig-absent-ok-when-required / sig-ignore-key-birth
  coverage.py
    cov-always-covered   the gate never reports INCOMPLETE_COVERAGE
    cov-absent-clean     ABSENT/REFUSE is filed as a clean pass
    cov-ignore-drift     the pinned corpus digest is never compared
  ed25519_ref.py
    ed-always-valid      verify() returns True for everything

A mutant is *killed* when at least one case changes its verdict. A survivor means the cases
do not actually constrain that behaviour — the suite is decorative there.

    python mutate.py            run all eleven
    python mutate.py --json     same, machine-readable
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable

MUTANTS = {
    "receipt_check.py": {
        "always-accept": ('    why.append("1 shape: ok")',
                          '    return True, ["1 shape: ok"], "outside"\n    why.append("1 shape: ok")'),
        "always-refuse": ('    why.append("1 shape: ok")',
                          '    return False, ["1 shape: ok"], "none"\n    why.append("1 shape: ok")'),
        "ignore-actor": ('    if actor in snap.get("maintainers", []):', '    if False:'),
        # point 3: a fixed literal is the true tag on the platform it names, so the
        # mutant survived there. This one is wrong wherever it runs.
        "env-not-detected": ('    env = env or detect_env()',
                             '    env = env or ("cp313-linux-x86_64" if detect_env() != "cp313-linux-x86_64" else "cp38-linux-x86_64")'),
        "sig-always-ok": ('    state, detail = verify_row_signature(line, m, keys_file=keys_file,\n'
                          '                                         keys_history=keys_history, ran_at=m.group("ran_at"))',
                          '    state, detail = "ok", "mutant"'),
        "sig-absent-ok-when-required": ('        if require_sig:\n            return False, why + ["12 signature: absent and this call requires one"], "none"',
                                        '        if False:\n            return False, why + ["12 signature: absent and this call requires one"], "none"'),
        "sig-ignore-key-birth": ('    if added and ran and ran < added:',
                                 '    if False:'),
    },
    "coverage.py": {
        "cov-always-covered": ("    if missing:\n        out[\"verdict\"] = INCOMPLETE",
                               "    if False:\n        out[\"verdict\"] = INCOMPLETE"),
        "cov-absent-clean": ("    elif absent or refused or unreadable or not_run:", "    elif False:"),
        "cov-ignore-drift": ("    if pinned and corpus_digest and pinned != corpus_digest:",
                             "    if False:"),
    },
    "ed25519_ref.py": {
        "ed-always-valid": ("        return _scalarmult(B, S) == _edwards(R, _scalarmult(A, _hint(sig[:32] + pk + m)))",
                            "        return True"),
    },
}

SUITES = [("receipt-selftest", ["receipt_check.py", "--selftest"]),
          ("receipt-extended", ["cases_ext.py"]),
          ("coverage-selftest", ["coverage.py", "--selftest"]),
          ("ed25519", ["test_ed25519.py"])]


def run(kit, cmd):
    p = subprocess.run([PY] + cmd, cwd=kit, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def baseline(kit):
    return {name: run(kit, cmd) for name, cmd in SUITES}


def main():
    as_json = "--json" in sys.argv
    base = baseline(HERE)
    results = []
    for target, mutants in MUTANTS.items():
        for name, (old, new) in mutants.items():
            d = tempfile.mkdtemp(prefix="uibc-mut-")
            k = os.path.join(d, "kit")
            shutil.copytree(HERE, k)
            p = os.path.join(k, target)
            src = open(p, encoding="utf-8").read()
            if old not in src:
                results.append({"mutant": name, "target": target, "killed": None,
                                "reason": "anchor not found"})
                shutil.rmtree(d, ignore_errors=True)
                continue
            open(p, "w", encoding="utf-8", newline="\n").write(src.replace(old, new, 1))
            killed, detail = False, []
            for suite, cmd in SUITES:
                rc, txt = run(k, cmd)
                base_rc = base[suite][0]
                changed = (rc != base_rc) or (txt.count("FAIL") > base[suite][1].count("FAIL"))
                killed = killed or changed
                detail.append({"suite": suite, "base_rc": base_rc, "mutant_rc": rc,
                               "moved": changed})
            results.append({"mutant": name, "target": target, "killed": killed,
                            "detail": detail})
            shutil.rmtree(d, ignore_errors=True)

    if as_json:
        print(json.dumps({"base": {k: v[0] for k, v in base.items()}, "mutants": results},
                         ensure_ascii=False, indent=2))
    else:
        print("baseline: " + ", ".join("%s rc=%s" % (k, v[0]) for k, v in base.items()))
        for r in results:
            tag = "KILLED " if r["killed"] else "SURVIVED"
            where = "" if r["killed"] else "<- the suite does not constrain this"
            if r.get("reason"):
                where = "<- %s (the code moved; a stale anchor is a survivor, not a pass)" % r["reason"]
            print("  %-8s %-20s %-16s %s" % (tag, r["mutant"], r["target"], where))
            for dd in r.get("detail", []):
                if dd["moved"]:
                    print("        killed by %-18s rc %s -> %s" %
                          (dd["suite"], dd["base_rc"], dd["mutant_rc"]))
        n = len([r for r in results if r["killed"]])
        print("%d/%d mutants killed" % (n, len(results)))
    return 0 if all(r["killed"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
