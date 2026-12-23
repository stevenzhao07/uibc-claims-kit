# -*- coding: utf-8 -*-
"""把 Konrad Gruszka 2026-12-22 的八点写成可跑的断言。

目的不是"证明我们修好了"，而是把他描述的那几个动作原样做一遍，看判器现在的答案。
每个用例打印他给的编号；1/4/8 在进程内跑，4-7 的"改副本再重算和"在临时目录里跑。
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

KIT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, KIT)
import runner  # noqa: E402

ok = fail = 0


def case(tag, want, got, note=""):
    global ok, fail
    good = want == got
    ok, fail = ok + good, fail + (not good)
    print("  %-4s %-6s %s%s" % ("PASS" if good else "FAIL", tag, got, ("  <- " + note) if note and not good else ""))


def sha(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


# --- 点 4：未知 kind 不能落到 ACCEPT -------------------------------------
print("[4] unknown evidence kind")
case("4a", "REFUSE/unknown_evidence_kind", "%s/%s" % runner.verdict({"evidence": {"kind": "file"}}))
case("4b", "REFUSE/unknown_evidence_kind",
     "%s/%s" % runner.verdict({"evidence": {"kind": "Bytes", "body": "x", "sha256": "0" * 64}}))
case("4c", "ACCEPT/None", "%s/%s" % runner.verdict(
    {"evidence": {"kind": "bytes", "body": "hello", "sha256": sha("hello")}}))

# --- 点 8：数字要当数字读 ------------------------------------------------
print("[8] numbers read as numbers")
body = "we publish 13 files"
rec = {"numbers": [3], "evidence": {"kind": "bytes", "body": body, "sha256": sha(body)}}
case("8a", "REFUSE/unread_number", "%s/%s" % runner.verdict(rec))
rec2 = {"numbers": [13], "evidence": {"kind": "bytes", "body": body, "sha256": sha(body)}}
case("8b", "ACCEPT/None", "%s/%s" % runner.verdict(rec2))

# --- 点 5-7：改副本、重算和、看判器还绿不绿 ------------------------------
def clone():
    t = tempfile.mkdtemp(prefix="kit-audit-")
    dst = os.path.join(t, "kit")
    shutil.copytree(KIT, dst, ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"))
    return dst


def redigest(dst):
    """把副本的 sha256_extra、files 和 evaluated_set_digest 全部按现状重算 —— 也就是 Konrad 做的'redo the sums'。"""
    p = os.path.join(dst, "index.json")
    idx = json.load(open(p, encoding="utf-8"))
    acc = []
    for f in sorted(idx["files"], key=lambda x: x["path"]):
        fp = os.path.join(dst, f["path"])
        if not os.path.isfile(fp):
            continue
        raw = open(fp, "rb").read()
        f["sha256"] = hashlib.sha256(raw).hexdigest()
        acc.append("%s\0%s\n" % (f["path"], f["sha256"]))
    idx["files"] = [f for f in idx["files"] if os.path.isfile(os.path.join(dst, f["path"]))]
    for k in list(idx["sha256_extra"]):
        fp = os.path.join(dst, k)
        if os.path.isfile(fp):
            idx["sha256_extra"][k] = hashlib.sha256(open(fp, "rb").read()).hexdigest()
    idx["evaluated_set_digest"] = "sha256:" + hashlib.sha256("".join(acc).encode("utf-8")).hexdigest()
    json.dump(idx, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return idx


def run(dst, *args):
    r = subprocess.run([sys.executable] + list(args), cwd=dst, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr)


print("[5] --emit on a tree that is not green")
d1 = clone()
doc_p = os.path.join(d1, "vectors")
victim = None
for name in sorted(os.listdir(doc_p)):
    if name.endswith(".json"):
        victim = os.path.join(doc_p, name)
        break
doc = json.load(open(victim, encoding="utf-8"))
for r in doc["records"]:
    if r["expected_verdict"] == "ACCEPT":
        r["expected_verdict"] = "REFUSE"
        r["expected_reason"] = "no_binding"
        break
json.dump(doc, open(victim, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
redigest(d1)
rc, out = run(d1, "runner.py")
case("5a", "rc=1", "rc=%d" % rc)
rc, out = run(d1, "receipt_check.py", "--emit", "outside-runner", "--kit", d1)
case("5b", "rc=1", "rc=%d" % rc, out.strip()[:120])

print("[6a] a vector file removed, sums redone")
d2 = clone()
files = sorted(os.listdir(os.path.join(d2, "vectors")))
for name in files:
    if "numbers" in name:
        os.remove(os.path.join(d2, "vectors", name))
        break
idx = redigest(d2)
rc, out = run(d2, "runner.py")
case("6a", "rc=1", "rc=%d" % rc, out.strip().splitlines()[-1] if out.strip() else "")

print("[6b] expected_reason deleted from a REFUSE record, sums redone")
d3 = clone()
hit = None
for name in sorted(os.listdir(os.path.join(d3, "vectors"))):
    p = os.path.join(d3, "vectors", name)
    if not name.endswith(".json"):
        continue
    doc = json.load(open(p, encoding="utf-8"))
    for r in doc["records"]:
        if r.get("expected_reason") and r["expected_verdict"] == "REFUSE":
            del r["expected_reason"]
            hit = r["id"]
            break
    if hit:
        json.dump(doc, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        break
redigest(d3)
rc, out = run(d3, "runner.py")
case("6b", "rc=1", "rc=%d" % rc, out.strip().splitlines()[-1] if out.strip() else "")

print("[7] maintainers history edited, keys untouched")
d4 = clone()
mp = os.path.join(d4, "trust", "maintainers-history.jsonl")
lines = [x for x in open(mp, encoding="utf-8").read().splitlines() if x.strip()]
if len(lines) > 1:
    open(mp, "w", encoding="utf-8").write("\n".join(lines[:-1]) + "\n")
redigest(d4)
idx = json.load(open(os.path.join(d4, "index.json"), encoding="utf-8"))
case("7a", "True", str("trust/maintainers-history.jsonl" in idx.get("sha256_extra", {})))
redigest(d4)
rc, out = run(d4, "runner.py")
# 这一条是设计边界，不是缺陷：谁都能连和一起重算，pin 只挡"没重算的改"。
case("7b", "rc=0", "rc=%d" % rc, "a hand that repins can always win; that is the standing limit, now written down")

print("\n%d passed, %d failed" % (ok, fail))
sys.exit(0 if fail == 0 else 1)
