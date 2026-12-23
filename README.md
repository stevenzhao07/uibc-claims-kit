# UIBC claims kit v0.8.0 (frozen 2026-12-20)

A small, offline, reproducible test bench for one narrow thing: **whether a claim record is in a shape where someone else could check it.**

It does not test whether a claim is true. It tests the five ways a claim can look like evidence and not be evidence, and it refuses to call the absence of evidence a pass.

The corpus version is the one in `index.json` (`kit_version`; currently `0.8.0`; 0.7.2 history stays in git and is not edited away). Individual tools print their own build version. `index.json` is authoritative for the corpus; the section headings below are the release history.

## Run it

    python runner.py                  # corpus: five rules, 54 records, digest self-check
    python runner.py --verbose        # per-record lines
    python coverage.py --check        # universe.json against vectors/ (rc 0 clean, rc 2 looked-at-and-no)
    python receipt_check.py --selftest
    python cases_ext.py               # five adversarial cases, each in a throwaway copy
    python coverage.py --selftest
    python test_ed25519.py            # RFC 8032 vectors, interop, nine tamper cases
    python mutate.py                  # eleven mutants; a survivor fails the run

No network, no dependencies beyond CPython 3.8+.

### Cloning on Windows

The gate hashes exact file bytes, so a clone that rewrites line endings fails every vector with `bytes differ from index`. From 0.6.0 `.gitattributes` sets `* -text`, which keeps a default `git clone` byte-exact on Windows. If your clone predates it, clone with:

    git -c core.autocrlf=false clone <url>

## Measured on 2026-12-11 for v0.7.2 (historical, CPython 3.12.10 and 3.13.16, Windows)

    runner.py             SHAPE CHECK: 5 files, 48 records, 48 checks,
                          sha256:3d9a8b32ffd437fed3cd85895f6a0154bf9418db3f4bc4e35d69badad274ee5d
    receipt_check.py      23/23 selftest
    cases_ext.py          5/5 extended cases
    coverage.py           12/12 self-test
    test_ed25519.py       22/22 checks ok with the cryptography package;
                          18/18 without it (4 interop checks skipped, and the line says so)
    mutate.py             11/11 mutants killed
    coverage.py --check   claims=16 covered=16 missing=0 absent=1 refused=8
                          outside_universe=32 verdict=COVERED-NOT-CLEAN

## Measured on 2026-12-20 for v0.8.0 (this tree, CPython 3.13.15, Windows)

    runner.py             SHAPE CHECK: 6 files, 54 records, 54 checks,
                          sha256:e94df5a19ad603b5e26c3e68281c24ca6aebf7d67e628a1419eefc4366bbac3b
    receipt_check.py      23/23 selftest
    cases_ext.py          5/5 extended cases
    coverage.py           14/14 self-test
    test_ed25519.py       22/22 checks ok
    mutate.py             11/11 mutants killed
    coverage.py --check   claims=16 covered=16 missing=0 absent=1 refused=8
                          unreadable=0 not_run=0 outside_universe=38 verdict=COVERED-NOT-CLEAN (rc 2)

The six new records are `UNREADABLE` for PDF, opaque binary, invalid UTF-8 and an
unsupported CBOR reader; a PDF with a wrong digest stays `REFUSE/digest_mismatch`;
an explicitly unexecuted evaluation is `NOT_RUN`. Neither abstention state is a pass.

## Changelog

### 0.1.2 — the four run-URL records carry pinned bytes

The four records that came back `ABSENT` in v0.1.1 because they carried only a run URL now carry **pinned bytes**: the platform's own answer, fetched with the API, reduced to one line and hashed.

    http=200 conclusion=success status=completed name=bench-nightly head=53f8f151

Four runs, four lines, four hashes. The claim "CI is green" is now checkable against a string, not against a link that happens to load.

Family 4 went from 14 to 16 records: `ACCEPT` 3 → 7, `ABSENT` 4 → 1.

The one left `ABSENT` is 363 — the three replies that still have no text from Muse. It stays absent because it still is.


## Verdicts (closed set)

- `ACCEPT` — the record is checkable as stated
- `REFUSE(reason)` — the shape cannot be counted; `reason` from a closed list
- `ABSENT` — the evidence is pointed at and unreachable; **absence is a signal, never a tick**
- `UNREADABLE` — bytes exist and their pinned digest holds, but this kit has no reader for the shape (or the declared text is not UTF-8). This is **not** absence and **not** a fault of the claimant.
- `NOT_RUN` — the record explicitly says that the evaluation was not executed. It is **not** a pass and not a refusal.

Anything that fits none of these is refused, never defaulted to `ACCEPT`. `UNREADABLE` and `NOT_RUN` never map to `ACCEPT` or `ABSENT`.

## The five rules

| reason | what it catches |
|---|---|
| `no_binding` | no evidence pointer, or a pointer to empty bytes |
| `absent` | a pointer to something that does not resolve — worth nothing, not clean |
| `digest_mismatch` | a record pinning bytes that are not the bytes returned |
| `self_format` | a claimant proving a claim by their own format instead of a reproduction someone else can run |
| `unread_number` | a number stated in the claim that cannot be read in the evidence text |

## Corpus: 54 records in 6 families

| family | records | what it holds |
|---|---|---|
| `1-binding` | 8 | pointer present, bytes match, third-party reproduction; empty bytes, missing digest |
| `2-absence` | 8 | unreachable links, reachable links, numbers that cannot be read |
| `3-self-format` | 8 | claimant vs outsider, format vs reproduction, precedence between rules |
| `4-ledger-real` | 16 | **our own ledger items, one record each**, including four runs now pinned to platform bytes |
| `5-numbers` | 8 | 143/146, 96/384, 0.9961, 29/38, dates, money, digests |
| `6-unreadable` | 6 | PDF, opaque binary, invalid UTF-8, unsupported CBOR reader → `UNREADABLE`; wrong digest stays `REFUSE/digest_mismatch`; explicit non-execution → `NOT_RUN` |

Family 4 tally: `ACCEPT` 7, `ABSENT` 1 (363), `REFUSE/self_format` 3 (406, 410, kit's own digest), `REFUSE/no_binding` 5 (368, 367, 282, Lucas letter, 375 which is the same run as 377 and must not be counted twice).

Two of the seven `ACCEPT` still rest on outside artefacts (the AER-1 output, GitHub's own answer). The kit still refuses three of our own items for citing ourselves.

## Negative controls

1. **Change one byte** → the hash gate stops the run.
2. **Change a label** — flip `bind-02` from `REFUSE/no_binding` to `ACCEPT`, then forge `index.json` (per-file hashes *and* the evaluated-set digest) so the gate passes → the runner still reads the record's shape and reports `SHAPE CHECK FAILED:` naming `bind-02: expected ACCEPT/None, got REFUSE/no_binding`.

Both red on 2026-12-10. The automated version of this is `python mutate.py`, which breaks the gates eleven ways in throwaway copies and fails if any mutant survives.

## What this kit does not do

- It covers no standards body's requirements; it is not a conformance claim for ITU, IETF, W3C or anyone.
- It verifies shape, not truth. A pinned `conclusion=success` line says the platform reported success, not that the tests were any good.
- **No outside party has run it. That count is 0.** Until someone who is not us runs `python runner.py` and posts the digest, the kit is our own format — exactly what rule `self_format` refuses.
- There is no public scoreboard. Opening one is a publication decision, not an engineering one.

## Files

    runner.py         five rules, closed verdict set, digest self-check
    coverage.py       committed universe vs corpus: covered / missing / corpus_drift
    receipt_check.py  receipt gate v3: actor, list digest, ran_at, env, signature, key birth
    cases_ext.py      five adversarial cases, each in a throwaway copy
    mutate.py         eleven mutants: a surviving mutant fails the run
    ed25519_ref.py    RFC 8032 5.1 in pure standard library (not constant time)
    test_ed25519.py   RFC vectors, interop both directions, nine tamper cases
    index.json        manifest: counts, per-file sha256, evaluated-set digest, algorithm
    universe.json     the claims promised before the run, pinned to the corpus digest
    vectors/1-binding.json
    vectors/2-absence.json
    vectors/3-self-format.json
    vectors/4-ledger-real.json
    vectors/5-numbers.json
    trust/            maintainer list + dated histories; keyring + dated key history
    .github/          issue form for an outside receipt, receipt-check, kit-ci
    .gitattributes    byte-exact checkout (macOS/Linux/Windows all hash the same)

## 0.2.0 — the row remembers which maintainer list judged it

`receipt_check.py` v1 decided "is this a maintainer's own dry run?" by reading
`trust/maintainers.json` **as it is now**. That answer is rewritable: add an account to
the list and yesterday's outside runner silently becomes a maintainer, with the ledger
untouched. A standing word without a list digest is an assertion without a source.

- the v2 row carries `judged_against=<sha256_16 of trust/maintainers.json at the time
  the row was written>`:

      uibc-kit-check v2 kit=0.2.0 digest=3d9a8b32ffd437fe records=48 verdict=OK actor=<login> judged_against=<16hex> history=checked

- `--check-ledger ledger.jsonl` walks every version of the list in
  `trust/maintainers-history.jsonl`; a row citing a digest that was never committed is
  refused (check 7), not explained away
- a list edit that flips someone's standing returns `list changed after the row was
  written`, kept separate from `own dry run`: the first asks you to read the list, the
  second to read the row
- an empty ledger prints `0 rows -- no receipt from anyone has arrived`; empty and
  unreadable must not look the same

Vectors are unchanged from 0.1.3, so the evaluated-set digest stays
`sha256:3d9a8b32ffd437fe…`. The change is in the gate, not the records — checkable:
`python runner.py` still prints 48 records / 48 checks.

Self-test 8 → 11 cases; three negative controls are in the round report (an outsider
promoted into the list, an empty ledger, a ledger holding our own dry run).

**What this still does not prove**: the digest says *which* list judged the row, not
that the list is honest — the list is edited by the same hands. Outside runs of this
kit: **0**. No outside receipt has arrived, so `--check-ledger` has only ever seen
synthetic rows.

## 0.3.0 — the row also says when and where it ran

v2 closed one rewrite (promoting an outsider into the list after the fact). It left two
cheap ones open:

- **a row with no time can be copied forward forever.** A receipt is a claim about a run;
  the day it was written is part of that claim.
- **a row with no environment cannot be compared with anything.** `cp313-linux-x86_64` and
  `cp27-win32` are not the same run, and a receipt that does not say which one it was is
  not a run you can check.

So a v3 row carries `ran_at=<YYYY-MM-DDTHH:MMZ>` and `env=<cpXXX-os-arch>`:

    uibc-kit-check v3 kit=0.3.0 digest=3d9a8b32ffd437fe records=48 verdict=OK actor=<login> judged_against=<16hex> ran_at=<YYYY-MM-DDTHH:MMZ> env=<cpXXX-os-arch> history=checked

and the gate refuses rows that are **impossible**, not merely unusual:

| refused | why |
|---|---|
| `ran_at` in the future | a row cannot come back from tomorrow |
| `ran_at` before `frozen_at` (2026-12-10) | the run cannot have used this tree |
| `env` naming an interpreter below 3.8, or no interpreter at all | the environment tag has to be a real one |

What this catches: a row manufactured after the fact from a template, which is how a copied
row actually fails. What it does **not** catch: a stranger who lies about their own machine.
The tag is a declaration, not a proof — nothing in a text line can be a proof of where it
came from. If you want that, it has to be signed, and signing only moves the question to
whose key.

Self-test 11 → 14 cases; `cases_ext.py` still 4/4 (list deleted, history deleted, outsider
promoted, non-JSON ledger row). Vectors unchanged, so the evaluated-set digest stays
`sha256:3d9a8b32ffd437fe…`.

**Outside receipts so far: 0.** Three people have been asked; none has pasted a line yet.

## 0.3.1 — a green suite is not evidence until you break the gate and watch it go red

On 2026-12-10 this repo shipped a gate whose `env` regex could not match `cp313`. Every normal
line was rejected on shape, so twelve of fourteen self-test cases "passed" for the wrong
reason: the cases expecting `False` got `False`. **The suite was green and the gate was
broken.** Nothing in the suite could see it.

`mutate.py` is the answer. It applies three mutants to a throwaway copy and requires the suite
to notice each one:

| mutant | what it does | must be killed by |
|---|---|---|
| `always-accept` | `check()` returns True for everything | every case expecting False |
| `always-refuse` | `check()` returns False for everything | every case expecting True |
| `ignore-actor` | drops the maintainer test, so own dry runs become outside | the own-dry-run cases |

    python mutate.py            # 3/3 mutants killed

A survivor would mean the cases do not constrain that behaviour — decorative tests. This is
not a new idea: mutation scoring is standard, and the neighbouring bench applies it to its
own checker. What is new here is that it is applied to **the receipt gate itself**, which is
the part that decides what counts as evidence. A gate nobody has tried to break is a gate
whose green means nothing.

## 0.4.0 — the kit now says what it did **not** look at

Every earlier version answered one question per record: *is this claim in a shape someone
else could check?* None of them could answer the question a reader asks next: **what did you
leave out?** Forty-eight well-formed records prove nothing about the two hundred that were
never written. Counting what you happened to bring is the oldest way to look complete while
being partial.

So the universe is now a file, fixed **before** the run and pinned to the corpus digest:

    python coverage.py --check        # universe.json against vectors/
    python coverage.py --selftest     # 12 cases

| verdict | meaning |
|---|---|
| `COVERED` | every promised id has a record, and every one of those records is clean |
| `COVERED-NOT-CLEAN` | every promised id has a record; some of them are `ABSENT`/`REFUSE`. Looked at, and the answer is no — coverage is not a tick |
| `INCOMPLETE_COVERAGE` | at least one promised id has no record; the missing ids are named |
| `REFUSE(reason)` | the comparison itself is untrustworthy: `duplicate_id`, `duplicate_record`, `corpus_drift` |
| `NO_UNIVERSE` | nothing was promised. An empty universe and an unreadable one print differently from a pass |

`corpus_drift` is the one worth arguing about: the universe pins
`corpus_digest=sha256:3d9a8b32ffd437fe…`, the same digest `runner.py` prints. If the corpus
changes after the promise was made, coverage is refused rather than recomputed — otherwise
"we covered everything" can be kept true by deleting the records that failed.

On our own ledger (window 2026-12-08 → 2026-12-10, 16 claims):

    uibc-coverage v1 kit=0.4.0 universe=907dfbb90e79f397 claims=16 covered=16 missing=0
      absent=1 refused=8 outside_universe=32 verdict=COVERED-NOT-CLEAN

Sixteen out of sixteen looked at. One absent (`led-363`, the three replies with no text), eight
refused — five of them records where we cite ourselves. **The kit's own ledger is fully
covered and not clean, and it says so in one line.** That is the intended output, not a bug.

Mutants three more (`python mutate.py` → 6/6): `cov-always-covered`, `cov-absent-clean`,
`cov-ignore-drift`. Each is killed by a case in `coverage.py --selftest`; if one survived, the
coverage number would be decorative.

Vectors are untouched, so the evaluated-set digest is still `sha256:3d9a8b32ffd437fe…` and
`python runner.py` still prints 48 records / 48 checks. The change is in the gate, not the
records.

**Still 0**: outside parties who have run this. Coverage makes our own gaps visible; it does
not make a stranger appear.

## 0.4.1 — the door, and what the door cannot do

The previous section ends with "still 0". A number that stays at zero because nobody can find
the door is not a finding, so 0.4.1 is a door:

- `.github/ISSUE_TEMPLATE/outside-receipt.yml` — an issue form that asks for one line, the
  Python and OS actually used, and your relation to the repo.
- `.github/workflows/receipt-check.yml` — reads that line, runs `receipt_check.py --line …
  --actor <issue author>`, and comments the verdict back. Nothing in the issue is executed:
  the body goes to Python through an environment variable, one line is extracted, and that
  line is only ever *read*.
- `.github/workflows/kit-ci.yml` — `runner.py`, `coverage.py --check` (rc 0 and rc 2 both pass,
  anything else fails), `receipt_check.py --selftest`, `cases_ext.py`, `coverage.py --selftest`,
  `mutate.py`. A surviving mutant fails the build.

Why the form and not "email us": the actor is `github.event.issue.user.login`, and check 6
refuses a line whose `actor=` is not the caller. You cannot paste a line minted for
`someone-else` under your own account and have it counted. That binds a receipt to an account
rather than to a string somebody typed.

What this does not do, stated here so nobody has to discover it: a maintainer who creates a
second account can still mint a row that passes as `outside`. Standing here means "an account
that is not on the maintainer list", not "a person we have verified". Closing that needs
identity infrastructure this kit does not have and will not fake. The same limit applies to
every competitor we looked at, with the difference that most of them do not publish it.

Also 0.4.1: no signing. AER-1, Axiom and AT1C all sign rows; we do not, so a row of ours proves
shape and arithmetic, not authorship. That is the largest remaining gap and it is not closed
by this release.

## 0.5.0 — signature, because "unsigned" was the one gap left

0.4.1 ended with a sentence admitting the largest remaining gap: our rows prove shape and
arithmetic, not authorship, while AER-1, Axiom and AT1C all sign. 0.5.0 closes it without
adding a dependency, because a kit you cannot check without `pip install` has already failed
at the only thing it is for.

**`ed25519_ref.py`** is RFC 8032 §5.1 transcribed into pure standard library. Not optimised, not
constant time, and labelled as such — verification takes milliseconds and nothing here protects
secrecy. It is checked three ways in `test_ed25519.py`:

1. the three normative RFC 8032 §7.1 vectors (sign, public key, verify);
2. interoperability with the `cryptography` package **in both directions** — it must accept our
   signatures, we must accept its, and both must emit identical bytes and derive identical keys;
3. nine tamper cases: one flipped message byte, flipped R, flipped S, wrong key, truncated,
   empty, a non-point, and `S >= q` (the malleability hole). Every one must be rejected.

One vector did not reproduce when I typed it from memory (the SHA-512("abc") one, which is
widely miscopied). Rather than ship a vector I could not stand behind, it is gone and the note
says why. The interop test above is the stronger evidence anyway: it is not my memory against
the RFC, it is two independent implementations agreeing byte for byte.

**Row format**, one optional suffix:

    uibc-kit-check v3 ... history=checked sig=<128 hex> key=<key id>

The signature covers the row **with its own `sig=`/`key=` fields cut off** — otherwise it would
be circular, and any edit to the rest of the row would change the message.

**Gate**, check 12, three outcomes:

| state | verdict | why |
|---|---|---|
| `ok` | accepted | signature verifies against a key present in `trust/keys.json` |
| `absent` | accepted, labelled **unsigned** | shape and arithmetic only, authorship unproven — the row says so |
| unknown key / bad | **refused** | an unregistered key proves nothing; a signature that does not cover the row as written is a lie |

`--require-signature` turns absence into a refusal, for when we are checking each other rather
than inviting strangers.

What a signature does not do, stated here first: it binds a row to a *key*, and a key to
whatever `trust/keys.json` says. It does not prove a person held the machine, and it does not
fix the sock-puppet limit from 0.4.1 — a maintainer with a second account and a second key is
still a maintainer with a second account and a second key. Signature removes "the row could have
been typed by anyone" and leaves "the key could belong to anyone who registered it".

Mutants five more (`python mutate.py` → 9/9): `sig-always-ok`, `sig-absent-ok-when-required`,
`ed-always-valid`, plus the three coverage ones. `ed-always-valid` matters most: it makes the
verifier return True for everything, and `test_ed25519.py` kills it — the tamper cases are load
bearing, not decoration.

## 0.6.0 — a key has a birthday

0.5.0 said the next hole plainly: signature binds a row to a key, and a key to whatever
`trust/keys.json` says. That is trust-on-first-use with no clock, and no clock means one
specific rewrite stays open — register a key **after** the fact and use it to bless a row that
claims to have run before the key existed. The maintainer list already had a defence against
exactly this shape (`judged_against` plus a dated history). The keyring did not.

So `trust/keys-history.jsonl`, append-only, one line per key event:

    {"key":"k1","pub":"4b39bd…","added":"2026-12-10T14:40Z","holder":"maintainer k1","version":1}

Check 12 now compares the row's `ran_at` with the key's `added` and refuses when the row is
older than the key:

    key k1 was registered at 2026-12-10T14:40Z, after this row claims to have run
    (2026-12-10T09:00Z) — a key cannot sign a row written before it existed

Rotation and revocation are new lines, never edits, so rows signed before a rotation keep
verifying afterward; a revoked key refuses from its revocation onward.

Selftest 21/21 (one new case: "key registered after the row ran"). Mutants **10/10** — the new
one, `sig-ignore-key-birth`, deletes the birthday comparison and is killed by that case, which
is the only reason the case is worth having.

What the birthday does not do: we date it. It stops a key being invented inside this repo after
the fact; it does not prove the date is true, and it still does not say who held the key. The
sentence to remember is the one from 0.5.0, unchanged — a signature removes "anyone could have
typed this row" and leaves "whoever registered the key could have".

## 0.7.0 — one command, and a page that says what green means

Seven scripts, an entry point nobody could guess, one gate whose *success* is exit code 2, and a
mutation run that takes a minute: that is a kit someone quotes and does not check. 0.7.0 is the
smallest release in this repo and the one most likely to change the outside count.

- **`python check_all.py`** runs every gate in order, knows that coverage's rc 2 means "looked at,
  and the answer is no", and prints one line: `kit=0.7.0  7/7 gates green`. `--quiet` for the line
  alone, `--skip-mutate` when a minute is too long.
- **`REPRODUCE.md`** is the page a stranger actually needs: two `curl`/`tar` lines, the command,
  the exact expected output, and then the part most projects leave out — what green does **not**
  mean. It carries the three standing admissions: outside receipts are 0, a signature binds a row
  to a key and not to a person, and key dates are written by us.
- `test_ed25519.py` now reports `ed25519: 22/22 checks ok` instead of `1/1`, because a summary
  that says "1/1" tells a reader nothing about how much was actually checked.

Nothing about the gates changed in 0.7.0. The bytes under them are the same; what changed is how
much of it a stranger can establish without asking us anything.

## 0.7.1 — `env` was a string we typed, not a fact we read

Emitting a receipt on a Windows box printed `env=cp313-linux-x86_64`. The tag came from a
literal default in `expected_line()`, not from the interpreter that ran it. `env` is the field
that exists so two runs can be told apart, and it had never been measured — while the gate
went green on 21 self-test cases, 10 mutants and 7 gates.

Fix: `detect_env()` reads `sys.version_info`, `sys.platform`, `platform.machine()`; `--env`
defaults to `None`, so a tag is either detected or stated. Shape relaxed from `cp3[0-9]{1,2}`
to `cp[0-9]{1,3}` and OS token `win` to `win32`, so a real Windows tag is not rejected on
shape alone; the 3.8 floor is what refuses old interpreters, and it now sees every `cp` tag.
Self-test case 23 asserts emit == detect_env(), carries this `cpXY`, and names this
`sys.platform`. Mutant `env-not-detected` restores the literal and is killed by that case.

What it still does not prove: that the other machine was what its tag says. A forger types the
tag. Detection only binds the default path.

## 0.7.2 — `env` was a string we typed, not a fact we read

Emitting a receipt on a Windows box printed `env=cp313-linux-x86_64`. The tag came from a
literal default in `expected_line()`, not from the interpreter that ran. `env` is the field that
exists so two runs can be told apart, and nothing in the earlier self-test cases compared it to reality.

Fix: `detect_env()` reads `sys.version_info`, `sys.platform`, `platform.machine()`; `--env`
defaults to `None`. Shape accepts `cp[0-9]{1,3}` and the OS token `win32`, so a real Windows
tag is not rejected on shape; the 3.8 floor now parses the tag instead of failing to parse it.
Self-test case 23 of 23 asserts emit == detect_env() == this interpreter. Mutant `env-not-detected`
restores the literal and is killed by that case.

Also recorded: this file was briefly clobbered by a session working from a stale snapshot
(it wrote a 0.3.3 gate over 0.7.0 and then restored to a pre-`#3` copy, dropping the
path-escape guard). The guard is back in this version — `escapes the kit dir` — and
`cases_ext.py` case 5 covers it. Two sessions writing one repo is the actual hazard here.
