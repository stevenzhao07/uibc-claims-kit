#!/usr/bin/env python3
"""One command that runs every gate in this kit, in order, and prints one line.

A stranger should not have to know which of seven scripts is the entry point, or in what
order they go, or which exit codes are "pass with a red answer" (coverage's rc 2) rather than
"failed". That knowledge is the difference between a kit someone checks and a kit someone
quotes.

    python check_all.py            human output
    python check_all.py --quiet    one line only
    python check_all.py --skip-mutate   mutations are slow; everything else still runs

Exit 0 = everything green; 1 = something is red; 2 = a tool is missing.

What green means: every gate that makes a claim about this kit still returns the answer the
kit documents, from the bytes in front of you. What green does not mean: that any receipt in
the wild is true, or that anyone outside has run this.
"""
import subprocess
import sys
import os

PY = sys.executable
HERE = os.path.dirname(os.path.abspath(__file__))

# (name, argv, accepted exit codes, what the code means)
STEPS = [
    ("records", ["runner.py"], (0,), "record/check counts and digest pinned against index"),
    ("coverage", ["coverage.py", "--check"], (0, 2), "rc 2 = looked at, and the answer is no"),
    ("receipt gate", ["receipt_check.py", "--selftest"], (0,), "23 cases incl. signature"),
    ("receipt extended", ["cases_ext.py"], (0,), "malformed ledger rows"),
    ("coverage gate", ["coverage.py", "--selftest"], (0,), "12 cases"),
    ("ed25519", ["test_ed25519.py"], (0,), "RFC vectors + interop + tamper"),
    ("mutations", ["mutate.py"], (0,), "11 mutants, each must be killed"),
]


def main():
    quiet = "--quiet" in sys.argv
    skip = "--skip-mutate" in sys.argv
    rows, bad = [], 0
    for name, argv, ok_codes, meaning in STEPS:
        if skip and name == "mutations":
            rows.append((name, "skipped", meaning))
            continue
        p = subprocess.run([PY] + argv, cwd=HERE, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        good = p.returncode in ok_codes
        bad += 0 if good else 1
        last = (p.stdout or p.stderr).strip().splitlines()
        tail = last[-1][:70] if last else ""
        rows.append((name, "ok (rc=%d)" % p.returncode if good else "FAILED (rc=%d)" % p.returncode, tail))
    if not quiet:
        for name, state, detail in rows:
            print("  %-16s %-14s %s" % (name, state, detail))
    n_ok = len([r for r in rows if r[1].startswith("ok")])
    print("kit=%s  %d/%d gates returned their documented answer%s" % (
        _version(), n_ok, len(rows), "" if not bad else "  — SOMETHING IS RED"))
    return 0 if bad == 0 else 1


def _version():
    import json
    try:
        return json.load(open(os.path.join(HERE, "index.json"), encoding="utf-8"))["kit_version"]
    except Exception:
        return "?"


if __name__ == "__main__":
    sys.exit(main())
