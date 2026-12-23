# -*- coding: utf-8 -*-
"""提交 + 推送分支 + 开 PR。token 只在内存里，不打印、不落盘、不写进 .git/config。"""
import json
import subprocess
import sys
import urllib.request

GIT = r"C:\Users\Administrator\.local\mingit-2.56.0.4\cmd\git.exe"
KIT = r"D:\Workbuddy\inbound\claims-kit-audit-20261223"
VAULT = r"C:\Users\Administrator\.ucvault_local\vault.py"
REPO = "zhaoxinghua09-cell/uibc-claims-kit"
BRANCH = "fix/konrad-eight-20261223"

tok = subprocess.run([sys.executable, VAULT, "get", "github_api_key_workflow"],
                     capture_output=True, text=True, timeout=60).stdout.strip().splitlines()[0]
assert tok.startswith(("ghp_", "github_pat_")), "凭证前缀不对"


def sh(*a):
    r = subprocess.run(a, cwd=KIT, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip()


print(sh(GIT, "add", "-A")[1][:200])
rc, out = sh(GIT, "-c", "user.name=Xinghua Zhao", "-c", "user.email=zhaoxinghua09@gmail.com",
             "commit", "--amend", "-m",
             "fix(0.9.0): close the eight points an outside run raised (Konrad Gruszka, 2026-12-22)",
             "-m", "1 workflow adjudicate printed ACCEPTED for a refused row; detail read a key the gate does not emit",
             "-m", "2 workflow reply step put detail into a single-quoted JS string; an apostrophe broke node --check",
             "-m", "3 mutate env-not-detected wrote the true tag on the platform it named; now wrong wherever it runs",
             "-m", "4 runner.verdict fell through to ACCEPT for unknown evidence kinds; closed set enforced",
             "-m", "5 --emit printed verdict=OK without running; emit now runs runner and refuses on red",
             "-m", "6 declared records count never compared; a REFUSE record with no expected_reason passed",
             "-m", "7 trust/maintainers.json and trust/maintainers-history.jsonl not pinned; both required now",
             "-m", "8 numbers matched as substrings; now read as numbers",
             "-m", "audit_konrad_repro.py turns each of the eight into an assertion and runs in kit-ci")
print("commit:", out.splitlines()[0][:90])
rc, head = sh(GIT, "rev-parse", "HEAD")
head = head.strip()
print("head:", head[:8])

rc, out = sh(GIT, "push", "https://%s@github.com/%s.git" % (tok, REPO), "HEAD:refs/heads/" + BRANCH)
print("push rc", rc, out.replace(tok, "***")[-300:])

body = """v0.8.0 → v0.9.0, closing the eight points Konrad Gruszka raised after running the kit on 2026-12-22.

Each point is reproduced first, then closed, then turned into an assertion in `audit_konrad_repro.py` (now a step in `kit-ci.yml`) so it cannot come back quietly.

| # | what he did | what it was | fix |
|---|---|---|---|
| 1 | read the `adjudicate` step | `print("verdict=%s" % d.get("accepted") and "ACCEPTED" or "REFUSED")` — `%` binds before `and`, so the left operand is always a truthy string and a refused row printed ACCEPTED; `detail` read a key the gate never emits | conditional expression; detail falls back to `checks[-1]` |
| 2 | reply step, single-quoted JS | detail text with an apostrophe → `node --check` SyntaxError | values pass through `env:` / `process.env` |
| 3 | `mutate.py` on cp313/linux | `env-not-detected` wrote `cp313-linux-x86_64`, the true tag there | mutant now wrong on every platform |
| 4 | `verdict({"kind":"file"})` | unknown kind fell through to ACCEPT, against the file's own "closed set" | `KNOWN_KINDS`, else `REFUSE/unknown_evidence_kind` |
| 5 | `--emit` | printed verdict=OK without running anything | emit runs `runner.py` first and refuses on red |
| 6 | deleted expectations / a vector file, redid the sums | declared count never compared; a REFUSE with no `expected_reason` passed | both now fail |
| 7 | edited `trust/maintainers-history.jsonl` | that file was not pinned | both maintainer files are pinned and required |
| 8 | `numbers:[3]` with `"we publish 13 files"` | substring match | numbers matched on digit boundaries |

Local evidence (this branch):
```
python runner.py             → 54 records, 54 checks, digest sha256:e94df5a1… unchanged
python check_all.py          → kit=0.9.0, 7/7 gates
python mutate.py             → 11/11 mutants killed (incl. env-not-detected on win32)
python receipt_check.py --selftest → 23/23
python audit_konrad_repro.py → 11 passed, 0 failed
```

Not claimed as fixed: a hand that redoes the sums and the pins can still turn a red tree green. `audit_konrad_repro.py` case 7b asserts exactly that, on purpose — pinning catches edits that were not re-summed, it does not stop a forger. That needs an external anchor (OTS / a third-party receipt), which is a different layer and should not be sold as this one.

Nothing in this PR changes the frozen corpus: `evaluated_set_digest` is the same, `frozen_at` stays 2026-12-20, and a `revised_at` field records today.
"""

req = urllib.request.Request(
    "https://api.github.com/repos/%s/pulls" % REPO,
    data=json.dumps({"title": "fix(0.9.0): close the eight points from an outside run",
                     "head": BRANCH, "base": "main", "body": body}).encode("utf-8"),
    headers={"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json",
             "User-Agent": "kit-pr", "Content-Type": "application/json"}, method="POST")
try:
    r = urllib.request.urlopen(req, timeout=60)
    d = json.loads(r.read())
    print("PR:", d["html_url"], "number", d["number"], "head", d["head"]["sha"][:8])
except urllib.error.HTTPError as e:
    msg = e.read().decode("utf-8", "replace")
    print("PR failed", e.code, msg[:300])
