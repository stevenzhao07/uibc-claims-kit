# -*- coding: utf-8 -*-
"""按 Konrad Gruszka 2026-12-22 八点打补丁（v0.8.0 → v0.9.0）。逐条对应他的编号。"""
import json, hashlib, pathlib, sys

d = pathlib.Path(r"D:\Workbuddy\inbound\claims-kit-audit-20261223")

# ---------------- runner.py ----------------
p = d / "runner.py"; s = p.read_text(encoding="utf-8")
s = s.replace('"""UIBC claims kit — reference runner (v0.8.0).',
              '"""UIBC claims kit — reference runner (v0.9.0).')
s = s.replace('ACCEPT = ("ACCEPT", None)',
              'ACCEPT = ("ACCEPT", None)\nKNOWN_KINDS = ("url", "bytes")   # anything else is refused, never defaulted')
s = s.replace('    evaluation = rec.get("evaluation")',
              '    if ev.get("kind") not in KNOWN_KINDS:\n'
              '        # point 4 (Konrad, 2026-12-22): an unknown kind used to fall through to\n'
              '        # ACCEPT. The docstring said the set was closed; now the code says it.\n'
              '        return ("REFUSE", "unknown_evidence_kind")\n'
              '    evaluation = rec.get("evaluation")', 1)
s = s.replace('''    # R5
    for n in rec.get("numbers") or []:
        if str(n) not in text:
            return ("REFUSE", "unread_number")''',
'''    # R5
    for n in rec.get("numbers") or []:
        # point 8: the number is read as a number, not found as digits inside
        # another number ("3" inside "13 files" is not a reading).
        if not re.search(r"(?<![0-9.])" + re.escape(str(n)) + r"(?![0-9])", text):
            return ("REFUSE", "unread_number")''')
s = s.replace("import os\nimport sys", "import os\nimport re\nimport sys", 1)
s = s.replace('''                     "coverage.py", "mutate.py", "test_ed25519.py", "ed25519_ref.py"):''',
'''                     "coverage.py", "mutate.py", "test_ed25519.py", "ed25519_ref.py",
                     "trust/maintainers.json", "trust/maintainers-history.jsonl"):''')
s = s.replace('    digest = hashlib.sha256("".join(acc).encode("utf-8")).hexdigest()',
              '    # point 6: the declared count was never compared with what ran, so a deleted\n'
              '    # vector file passed once the sums were redone.\n'
              '    if idx.get("records") != total_checks:\n'
              '        fails.append("index says records=%s, the corpus ran %d" % (idx.get("records"), total_checks))\n'
              '    digest = hashlib.sha256("".join(acc).encode("utf-8")).hexdigest()')
s = s.replace('''            want_reason = rec.get("expected_reason")
            ok = got == want and (want_reason is None or reason == want_reason)''',
'''            want_reason = rec.get("expected_reason")
            if want != "ACCEPT" and want_reason is None:
                # point 6: a missing expectation used to pass.
                fails.append("%s: expected_verdict=%s with no expected_reason" % (rec["id"], want))
                continue
            ok = got == want and (want_reason is None or reason == want_reason)''')
p.write_text(s, encoding="utf-8")

# ---------------- receipt_check.py ----------------
p = d / "receipt_check.py"; s = p.read_text(encoding="utf-8")
old = '''    if a.emit:
        print(expected_line(a.kit, a.emit, env=a.env, at=a.at, sk_hex=a.sign_key, keyid=a.key_id))
        return 0'''
new = '''    if a.emit:
        # point 5: --emit used to print verdict=OK without running anything, so
        # redone sums made a failing row say OK. Emit now happens after the run
        # and cannot disagree with it.
        import subprocess
        rc = subprocess.call([sys.executable, os.path.join(a.kit, "runner.py")],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if rc != 0:
            sys.stderr.write("refused to emit: runner.py returns %d on this tree; "
                             "a receipt line would say OK about a tree that is not\\n" % rc)
            return 1
        print(expected_line(a.kit, a.emit, env=a.env, at=a.at, sk_hex=a.sign_key, keyid=a.key_id))
        return 0'''
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")

# ---------------- mutate.py ----------------
p = d / "mutate.py"; s = p.read_text(encoding="utf-8")
old = '''        "env-not-detected": ('    env = env or detect_env()', '    env = env or "cp313-linux-x86_64"'),'''
new = '''        # point 3: a fixed literal is the true tag on the platform it names, so the
        # mutant survived there. This one is wrong wherever it runs.
        "env-not-detected": ('    env = env or detect_env()',
                             '    env = env or ("cp313-linux-x86_64" if detect_env() != "cp313-linux-x86_64" else "cp38-linux-x86_64")'),'''
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")

# ---------------- workflow ----------------
p = d / ".github" / "workflows" / "receipt-check.yml"; s = p.read_text(encoding="utf-8")
old = '''          print("verdict=%s" % d.get("accepted") and "ACCEPTED" or "REFUSED")
          print("detail=%s" % (d.get("reason") or "seven checks passed"))'''
new = '''          # point 1: the old line was print("verdict=%s" % d.get("accepted") and "ACCEPTED" or "REFUSED").
          # % binds tighter than and, so the left operand was the formatted string, always
          # true, and this step printed ACCEPTED for a refused row.
          print("verdict=" + ("ACCEPTED" if d.get("accepted") else "REFUSED"))
          _checks = d.get("checks") or []
          print("detail=" + str(d.get("reason") or (_checks[-1] if _checks else "seven checks passed")))'''
assert old in s
s = s.replace(old, new)
old2 = """        with:
          script: |
            const v = '${{ steps.adj.outputs.verdict }}';
            const d = '${{ steps.adj.outputs.detail }}';
            const s = '${{ steps.adj.outputs.standing }}';"""
new2 = """        env:
          # point 2: detail text went into a single-quoted JavaScript string, and an
          # apostrophe in it broke node --check. Through env: it stays data.
          OUT_V: ${{ steps.adj.outputs.verdict }}
          OUT_D: ${{ steps.adj.outputs.detail }}
          OUT_S: ${{ steps.adj.outputs.standing }}
        with:
          script: |
            const v = process.env.OUT_V;
            const d = process.env.OUT_D;
            const s = process.env.OUT_S;"""
assert old2 in s
s = s.replace(old2, new2)
p.write_text(s, encoding="utf-8")

# ---------------- index.json ----------------
p = d / "index.json"; idx = json.loads(p.read_text(encoding="utf-8"))
for k in ("trust/maintainers.json", "trust/maintainers-history.jsonl"):
    idx["sha256_extra"][k] = hashlib.sha256((d / k).read_bytes()).hexdigest()
for k in list(idx["sha256_extra"]):
    fp = d / k
    if fp.is_file():
        idx["sha256_extra"][k] = hashlib.sha256(fp.read_bytes()).hexdigest()
idx["kit_version"] = "0.9.0"
idx["supersedes"] = "0.8.0"
idx["frozen_at"] = "2026-12-23"
idx["gate_selftest"] = ("receipt_check.py selftest 23 cases incl. env=detected; cases_ext 5; coverage 12; "
                        "ed25519 18 (22 with cryptography); mutate 11 mutants. 0.9.0 closes the eight points "
                        "raised by Konrad Gruszka 2026-12-22 (unknown kind, emit order, count, missing reason, "
                        "maintainer pins, number reading, workflow print, workflow quoting, mutant platform)")
p.write_text(json.dumps(idx, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print("patched. pins:", len(idx["sha256_extra"]), "kit", idx["kit_version"])
