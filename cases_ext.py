#!/usr/bin/env python3
"""Five adversarial cases the 23-case selftest cannot reach on its own, because each one
needs the kit to be broken in a specific way. Every case runs in a throwaway copy of the
kit; the shipped tree is never modified.

    python cases_ext.py

Case 1  the maintainer list is deleted        -> every receipt must count as ours
Case 2  the list history is deleted           -> a row must be `unchecked`, not `outside`
Case 3  an outsider is promoted into the list -> the earlier row must say `list changed`
Case 4  the ledger holds a non-JSON line      -> refused by line number, not a traceback
Case 5  index.json declares a path outside    -> refused ("escapes the kit dir")
"""
import hashlib, json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def tmpcopy():
    d = tempfile.mkdtemp(prefix="uibc-case-")
    dst = os.path.join(d, "kit")
    shutil.copytree(HERE, dst)
    return d, dst


def run(kit, *args):
    p = subprocess.run([PY, os.path.join(kit, "receipt_check.py")] + list(args),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout + p.stderr)


def emit(kit, actor):
    return run(kit, "--emit", actor)[1].strip().splitlines()[-1].strip()


cases = []
base_line = emit(HERE, "outside-runner")

# 1 list missing
d, k = tmpcopy()
os.remove(os.path.join(k, "trust", "maintainers.json"))
rc, out = run(k, "--line", base_line, "--actor", "outside-runner")
cases.append(("list deleted -> ours, never outside", rc == 1 and "every receipt counts as ours" in out, out))
shutil.rmtree(d, ignore_errors=True)

# 2 history missing
d, k = tmpcopy()
os.remove(os.path.join(k, "trust", "maintainers-history.jsonl"))
rc, out = run(k, "--line", base_line, "--actor", "outside-runner")
cases.append(("history deleted -> unchecked, not outside", rc == 1 and "unchecked, not outside" in out, out))
shutil.rmtree(d, ignore_errors=True)

# 3 outsider promoted into the list
d, k = tmpcopy()
mp = os.path.join(k, "trust", "maintainers.json")
m = json.load(open(mp, encoding="utf-8"))
m["version"] = 3
m["maintainers"] = m.get("maintainers", []) + ["outside-runner"]
open(mp, "w", encoding="utf-8", newline="\n").write(json.dumps(m, ensure_ascii=False, indent=2) + "\n")
d3 = hashlib.sha256(open(mp, "rb").read()).hexdigest()[:16]
with open(os.path.join(k, "trust", "maintainers-history.jsonl"), "a", encoding="utf-8", newline="\n") as f:
    f.write(json.dumps({"digest": d3, "version": 3, "maintainers": m["maintainers"],
                        "bytes_file": "trust/maintainers.json", "why": "case 3"}, ensure_ascii=False) + "\n")
rc, out = run(k, "--line", base_line, "--actor", "outside-runner")
cases.append(("promoted outsider -> list changed", rc == 1 and "list changed" in out, out))
shutil.rmtree(d, ignore_errors=True)

# 4 ledger with a non-JSON line
d, k = tmpcopy()
lp = os.path.join(k, "ledger.jsonl")
open(lp, "w", encoding="utf-8").write(base_line + "\n" + "this is not json\n")
rc, out = run(k, "--check-ledger", lp)
cases.append(("non-JSON ledger row -> refused by line number", rc == 1 and "not JSON" in out, out))
shutil.rmtree(d, ignore_errors=True)

# 5 index declares a path outside the kit
d, k = tmpcopy()
outside = os.path.join(d, "escape.txt")
open(outside, "w", encoding="utf-8", newline="\n").write("not part of the kit\n")
ip = os.path.join(k, "index.json")
ix = json.load(open(ip, encoding="utf-8"))
ix["files"] = list(ix["files"]) + [{"path": "../escape.txt",
                                    "sha256": hashlib.sha256(open(outside, "rb").read()).hexdigest()}]
open(ip, "w", encoding="utf-8", newline="\n").write(json.dumps(ix, ensure_ascii=False, indent=2) + "\n")
rc, out = run(k, "--line", base_line, "--actor", "outside-runner")
cases.append(("index path outside the kit -> refused", rc == 1 and "escapes the kit dir" in out, out))
shutil.rmtree(d, ignore_errors=True)

ok = 0
for name, passed, out in cases:
    ok += 1 if passed else 0
    print("  %-4s %-46s" % ("ok" if passed else "FAIL", name))
    if not passed:
        print("        " + out.strip().replace("\n", "\n        ")[-500:])
print("%d/%d extended cases" % (ok, len(cases)))
sys.exit(0 if ok == len(cases) else 1)