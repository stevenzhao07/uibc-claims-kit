# SonarCloud: the six path findings, one by one

SonarCloud flags `pythonsecurity:S8707` ("path traversal via CLI argument") in six places. They are
real in the sense that a path from `sys.argv` reaches `open()` without a bound. They are not a
traversal in the sense that matters: the path is typed by the person running the kit, on their own
machine, and following it is the whole point of the flag that carries it.

Listing them here rather than suppressing them: a `NOSONAR` comment says "go away", this says why.

| # | location | path comes from | why it must be allowed outside the tree |
|---|---|---|---|
| 1 | `coverage.py:68` `load_universe` | `--universe` / first positional | the universe is a promise made about *some* corpus; comparing a second corpus means naming a file that is not in this clone |
| 2 | `coverage.py:99` `load_records` | corpus directory argument | same: `coverage.py --check <dir>` exists so a copy elsewhere can be measured |
| 3 | `coverage.py:154` `check` | same two arguments | it reads the universe before delegating; same reason |
| 4 | `receipt_check.py:113` `read_keys` | `--keys` (default `trust/keys.json`) | checking a row against a *different* keyring is how a rotation is tested without editing the tree |
| 5 | `receipt_check.py:289` `check_ledger` | `--check-ledger` | a ledger arrives from outside: someone hands you a file, you point the gate at it |
| 6 | `receipt_check.py:75` `kit_index` | `--kit` (default the directory the script sits in) | the point of the flag is to verify a kit copy you did not write |

The one path that did come from a document rather than from the operator was fixed instead of listed:
`index.json` declares the vector files to read, and a declaration like `../escape.txt` was followed.
`kit_index()` now resolves each declared path and refuses anything outside `kit_dir`
("index.json declares %s, which escapes the kit dir"), covered by `cases_ext.py` case 5, which builds
that copy with a matching sha256 so the digest check alone would have passed.

What would make the six disappear by code rather than by classification: bound `--kit`, `--universe`,
`--keys`, `--check-ledger` and the corpus argument to the kit tree. That removes the ability to point
the gate at a corpus or a ledger you were handed, and it breaks every self-test case that runs in a
temp directory outside the tree. The kit would be smaller and would stop doing the thing it exists
for, so the six stay open in the scanner until an owner marks them accepted with this file as the
reason — which needs a SonarCloud token, not a code change.