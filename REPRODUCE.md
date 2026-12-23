# Reproduce this kit in five minutes

You do not need an account, a token, or any package. Python 3.8+ and a shell is the whole
requirement; nothing here imports anything outside the standard library.

## 1. Get the bytes

    curl -L -o kit.tgz https://api.github.com/repos/stevenzhao07/uibc-claims-kit/tarball/main
    mkdir kit && tar xzf kit.tgz -C kit --strip-components=1

(Or `git clone https://github.com/stevenzhao07/uibc-claims-kit`. Either way, write down
the commit you got: `git -C uibc-claims-kit rev-parse HEAD`.)

## 2. Run every gate in one command

    cd kit && python check_all.py

Expected, on the commits this README describes:

      records          ok (rc=0)     SHAPE CHECK: ... 48 records, 48 checks
      coverage         ok (rc=2)     ...ids outside the universe; the verdict line above is COVERED-NOT-CLEAN
      receipt gate     ok (rc=0)     23/23 selftest
      receipt extended ok (rc=0)     5/5 extended cases
      coverage gate    ok (rc=0)     coverage self-test 12/12
      ed25519          ok (rc=0)     ed25519: 18/18 checks ok (4 interop checks skipped:
                                     cryptography absent) — 22/22 if that package is installed
      mutations        ok (rc=0)     11/11 mutants killed
    kit=0.7.2  7/7 gates returned their documented answer

Two of those lines surprise people, and both are correct:

* **coverage exits 2.** That is not a crash. It means the gate looked at every promised claim
  and the answer is *no* — sixteen covered, one absent, eight refused. A gate that returned 0
  here would be lying.
* **mutations run the suite eleven times** with deliberate bugs injected. It takes a minute. If
  you are in a hurry, `python check_all.py --skip-mutate`.

## 2.1 The same tree on a Linux box

Measured 2026-12-11 from the tarball of `d8eb45f`, Linux x86_64 (kernel 6.6.95, glibc 2.35),
CPython 3.12.11: the same seven lines, the same digest `3d9a8b32...`, the same final line
`kit=0.7.2  7/7 gates returned their documented answer`, exit 0.

So the counts are a property of the tree, not of the operating system. If your numbers differ,
look at which commit you got before looking at your machine.

This was still run by us, on a second machine — it is not the outside run the count at 0 refers to.

## 3. Check one receipt row by hand

A row looks like this, all on one line:

    uibc-kit-check v3 kit=0.7.2 digest=3d9a8b32ffd437fe records=48 verdict=OK actor=<login> \
      judged_against=<16 hex> ran_at=2026-12-10T14:48Z env=cp313-linux-x86_64 history=checked \
      sig=<128 hex> key=k1

    python receipt_check.py --line "<paste it>" --actor <the login in it> --json

Twelve checks run; the ones people ask about:

| check | what it refuses |
|---|---|
| 4 digest | the row cites a corpus digest that is not this tree's |
| 6 actor | the row names somebody else |
| 8 standing | a maintainer's own run, counted as if outside |
| 9 ran_at | a row from the future, or from before the kit was frozen |
| 12 signature | an unknown key, a revoked key, an edited row, or **a key registered after the row claims to have run** |

## 4. What green does not mean

* It does not mean any claim in any receipt is **true**. This kit checks the shape of evidence.
* It does not mean anyone outside has run it. **That number is 0** and only a stranger can
  change it: open an issue with `outside-receipt` label and paste your line.
* A signature says a row belongs to a key. It does not say who held the key. Key registration
  dates in `trust/keys-history.jsonl` are written by us; they stop a key being invented inside
  this repo after the fact, not a key being misdated.

## 5. If a gate disagrees with this file

The gate wins and this file is wrong. Open an issue with what you saw, the commit, and the
last line of each step. A reproduction that fails is worth more to this project than one that
passes.
