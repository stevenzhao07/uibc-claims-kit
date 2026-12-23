#!/usr/bin/env python3
"""Coverage gate: did the kit look at everything it promised to look at?

Why this exists
---------------
`runner.py` answers one question per record: is this claim in a shape someone else
could check? It cannot answer the question a reader actually asks next: **what did
you leave out?** A corpus of fixed records that are all well-formed proves nothing about
the 200 records that were never written. Counting the records you happened to bring
is the oldest way to look complete while being partial.

So the kit now takes a *committed universe*: a list of claim ids fixed before the run,
pinned to the corpus digest. Coverage is then a comparison, not a self-report:

    covered = |universe ∩ records|
    missing = universe \\ records        -> INCOMPLETE_COVERAGE, never a pass
    outside_universe = records \\ universe -> printed, never counted as coverage

Three ways this refuses instead of passing:

  duplicate_id     the same id twice inflates a count without adding a check
  duplicate_record two records under one id: the second silently replaces the first
  corpus_drift     the corpus no longer hashes to the digest the universe was fixed
                   against, i.e. the evidence changed after the promise was made

Verdicts (closed set):
  COVERED              every promised id is present, and every present record is clean
  COVERED-NOT-CLEAN    every promised id is present, but some are ABSENT/REFUSE —
                       looked at, and the answer is no. Coverage is not a tick.
  INCOMPLETE_COVERAGE  at least one promised id has no record
  REFUSE(reason)       the comparison itself is not trustworthy
  NO_UNIVERSE          nothing was promised, so nothing can be covered. An empty
                       universe and an unreadable one print differently from a pass.

Exit codes: 0 COVERED, 1 INCOMPLETE_COVERAGE, 2 COVERED-NOT-CLEAN, 3 REFUSE/NO_UNIVERSE.

Usage:
    python coverage.py --check              # universe.json against vectors/
    python coverage.py --check --json
    python coverage.py --selftest           # 12 cases, no network
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KIT_VERSION = "0.8.0"

COVERED = "COVERED"
NOT_CLEAN = "COVERED-NOT-CLEAN"
INCOMPLETE = "INCOMPLETE_COVERAGE"
REFUSE = "REFUSE"
NO_UNIVERSE = "NO_UNIVERSE"

EXIT = {COVERED: 0, INCOMPLETE: 1, NOT_CLEAN: 2, REFUSE: 3, NO_UNIVERSE: 3}


def _sha(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def load_universe(path):
    """Return (universe, None) or (None, reason). An empty promise is not a pass."""
    if not os.path.exists(path):
        return None, "universe file not found"
    try:
        doc = json.loads(open(path, "rb").read().decode("utf-8"))
    except Exception:
        return None, "universe is not JSON"
    if not isinstance(doc, dict):
        return None, "universe is not an object"
    claims = doc.get("claims")
    if not isinstance(claims, list) or not claims:
        return None, "universe declares no claims"
    ids = []
    for c in claims:
        cid = c.get("id") if isinstance(c, dict) else None
        if not isinstance(cid, str) or not cid.strip():
            return None, "universe claim without an id"
        ids.append(cid)
    if len(set(ids)) != len(ids):
        return None, "universe has duplicate ids"
    return doc, None


def load_records(vector_dir):
    """Return (records_by_id, corpus_digest, error). Digest is the runner's, not ours."""
    if not os.path.isdir(vector_dir):
        return {}, None, "vector directory not found"
    paths = sorted(f for f in os.listdir(vector_dir) if f.endswith(".json"))
    if not paths:
        return {}, None, "no vector files"
    acc = []
    recs = {}
    dup = None
    for name in paths:
        p = os.path.join(vector_dir, name)
        raw = open(p, "rb").read()
        rel = os.path.join("vectors", name).replace(os.sep, "/")
        acc.append("%s\0%s\n" % (rel, hashlib.sha256(raw).hexdigest()))
        try:
            doc = json.loads(raw.decode("utf-8"))
        except Exception:
            return {}, None, "vector is not JSON: " + name
        for rec in doc.get("records", []):
            rid = rec.get("id")
            if rid in recs and dup is None:
                dup = rid
            recs[rid] = rec
    if dup is not None:
        return {}, None, "duplicate_record:" + str(dup)
    return recs, hashlib.sha256("".join(acc).encode("utf-8")).hexdigest(), None


def evaluate(universe, records, corpus_digest):
    """The gate itself. Pure: same inputs, same answer, no I/O."""
    pinned = (universe.get("corpus_digest") or "").split(":")[-1]
    if pinned and corpus_digest and pinned != corpus_digest:
        return {"verdict": REFUSE, "reason": "corpus_drift",
                "pinned": pinned, "actual": corpus_digest}
    ids = [c["id"] for c in universe["claims"]]
    missing = [i for i in ids if i not in records]
    covered = [i for i in ids if i in records]
    absent = [i for i in covered if records[i].get("expected_verdict") == "ABSENT"]
    refused = [i for i in covered if records[i].get("expected_verdict") == "REFUSE"]
    unreadable = [i for i in covered if records[i].get("expected_verdict") == "UNREADABLE"]
    not_run = [i for i in covered if records[i].get("expected_verdict") == "NOT_RUN"]
    outside = [i for i in records if i not in set(ids)]
    out = {"claims": len(ids), "covered": len(covered), "missing": missing,
           "absent": absent, "refused": refused, "unreadable": unreadable,
           "not_run": not_run, "outside_universe": outside}
    if missing:
        out["verdict"] = INCOMPLETE
        out["reason"] = "missing:" + ",".join(sorted(missing))
    elif absent or refused or unreadable or not_run:
        out["verdict"] = NOT_CLEAN
        out["reason"] = "looked at, answer is no"
    else:
        out["verdict"] = COVERED
        out["reason"] = None
    return out


def line(res, universe_sha):
    return ("uibc-coverage v1 kit=%s universe=%s claims=%d covered=%d missing=%d "
            "absent=%d refused=%d unreadable=%d not_run=%d outside_universe=%d verdict=%s" %
            (KIT_VERSION, universe_sha[:16], res.get("claims", 0), res.get("covered", 0),
             len(res.get("missing", [])), len(res.get("absent", [])),
             len(res.get("refused", [])), len(res.get("unreadable", [])),
             len(res.get("not_run", [])), len(res.get("outside_universe", [])),
             res["verdict"]))


def check(universe_path, vector_dir, as_json=False):
    raw = b""
    if os.path.exists(universe_path):
        raw = open(universe_path, "rb").read()
    universe_sha = hashlib.sha256(raw).hexdigest()
    uni, err = load_universe(universe_path)
    if uni is None:
        res = {"verdict": NO_UNIVERSE, "reason": err}
        return finish(res, universe_sha, as_json)
    recs, digest, err = load_records(vector_dir)
    if err is not None:
        reason = "duplicate_record" if err.startswith("duplicate_record:") else err
        res = {"verdict": REFUSE, "reason": reason}
        return finish(res, universe_sha, as_json)
    res = evaluate(uni, recs, digest)
    return finish(res, universe_sha, as_json, digest)


def finish(res, universe_sha, as_json, digest=None):
    if as_json:
        print(json.dumps({"line": line(res, universe_sha), "result": res,
                          "corpus_digest": digest}, ensure_ascii=False, indent=2))
    else:
        print(line(res, universe_sha))
        if res.get("reason"):
            print("  reason: %s" % res["reason"])
        if res.get("missing"):
            print("  missing: %s" % ", ".join(res["missing"]))
        if res.get("absent"):
            print("  absent : %s" % ", ".join(res["absent"]))
        if res.get("refused"):
            print("  refused: %s" % ", ".join(res["refused"]))
        if res.get("outside_universe"):
            print("  outside universe (not counted as coverage): %s"
                  % ", ".join(res["outside_universe"]))
    return EXIT.get(res["verdict"], 3)


# ---------------------------------------------------------------- self-test

def _rec(verdict="ACCEPT"):
    return {"id": "x", "expected_verdict": verdict}


def selftest():
    def uni(ids, digest=None):
        d = {"claims": [{"id": i} for i in ids]}
        if digest:
            d["corpus_digest"] = "sha256:" + digest
        return d

    recs = {"a": _rec(), "b": _rec(), "c": _rec("ABSENT"), "d": _rec("REFUSE"),
            "e": _rec("UNREADABLE"), "f": _rec("NOT_RUN")}
    cases = []

    def case(name, got, want):
        cases.append((name, got, want))

    case("all promised ids present, all clean",
         evaluate(uni(["a", "b"]), recs, "N")["verdict"], COVERED)
    case("one promised id missing",
         evaluate(uni(["a", "b", "zz"]), recs, "N")["verdict"], INCOMPLETE)
    case("an ABSENT record is covered but not clean",
         evaluate(uni(["a", "c"]), recs, "N")["verdict"], NOT_CLEAN)
    case("a REFUSE record is covered but not clean",
         evaluate(uni(["d"]), recs, "N")["verdict"], NOT_CLEAN)
    case("an UNREADABLE record is covered but not clean",
         evaluate(uni(["e"]), recs, "N")["verdict"], NOT_CLEAN)
    case("a NOT_RUN record is covered but not clean",
         evaluate(uni(["f"]), recs, "N")["verdict"], NOT_CLEAN)
    case("extra records are outside the universe, not coverage",
         evaluate(uni(["a"]), recs, "N")["outside_universe"], ["b", "c", "d", "e", "f"])
    case("pinned corpus digest that no longer matches refuses",
         evaluate(uni(["a"], "deadbeef"), recs, "cafe")["reason"], "corpus_drift")
    case("pinned digest that matches is not refused",
         evaluate(uni(["a"], "abc"), recs, "abc")["verdict"], COVERED)

    # load-side refusals
    import tempfile
    d = tempfile.mkdtemp(prefix="uibc-cov-")
    p_empty = os.path.join(d, "empty.json")
    open(p_empty, "w", encoding="utf-8").write('{"claims": []}')
    case("empty universe is not a pass", load_universe(p_empty)[1], "universe declares no claims")
    p_bad = os.path.join(d, "bad.json")
    open(p_bad, "w", encoding="utf-8").write("{not json")
    case("unreadable universe is not a pass", load_universe(p_bad)[1], "universe is not JSON")
    case("missing universe file is not a pass",
         load_universe(os.path.join(d, "nope.json"))[1], "universe file not found")
    p_dup = os.path.join(d, "dup.json")
    open(p_dup, "w", encoding="utf-8").write('{"claims": [{"id": "a"}, {"id": "a"}]}')
    case("duplicate id in the universe refuses", load_universe(p_dup)[1], "universe has duplicate ids")
    case("a duplicate counted twice is why load_universe refuses first", evaluate(
        {"claims": [{"id": "a"}, {"id": "a"}]}, recs, "N")["covered"], 2)

    bad = [c for c in cases if c[1] != c[2]]
    for name, got, want in cases:
        print("  %-4s %-56s got=%r want=%r" % ("ok" if got == want else "FAIL", name, got, want))
    print("coverage self-test %d/%d" % (len(cases) - len(bad), len(cases)))
    return 1 if bad else 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    as_json = "--json" in argv
    universe = os.path.join(HERE, "universe.json")
    if "--universe" in argv:
        universe = argv[argv.index("--universe") + 1]
    vectors = os.path.join(HERE, "vectors")
    if "--vectors" in argv:
        vectors = argv[argv.index("--vectors") + 1]
    return check(universe, vectors, as_json)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
