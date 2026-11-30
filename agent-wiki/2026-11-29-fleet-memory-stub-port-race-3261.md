# Fleet-memory stub no longer publishes an empty port sentinel (#3261)

Branch `fix/test-fleet-memory-stub-port-race`, cut from freshly fetched `origin/main@8d638b4c689b0286ca130ac2f4d2ed041b2bbc62` (AGENTS stamp `8d638b4c… 109563b 1602l`). Implements issue #3261, found by the 2026-11-29 monitor tick from main run `46232194646`.

## What changed

- `tests/test_fleet_memory_gate.py`: the socket-serving stand-in now stages its sentinel with `tempfile.mkstemp` and publishes it with `os.replace`, so the file never exists in an empty state.
- The reader is extracted as `_wait_for_port` and requires a non-empty, parseable value; an existing-but-empty sentinel means "not reported yet", never `int('')`. A dead stub still raises a named `RuntimeError`.
- Three behaviour tests cover atomic publish, empty-then-filled wait, and dead-stub failure.

## Why

PR #3169's `linux/unit` job `141243307434` (run `46227318881`) failed at line 117 with `ValueError: invalid literal for int() with base 10: ''`. `open(path,"w")` creates the file before `write()` puts the port in it, and the reader accepted `exists()` as "reported". The failure is in the test harness, not the dedupe code under test, and could hit any runner.

## Verification

OpenSpec change `test-fleet-memory-stub-port-race` created and validated before the edit. `make test-unit`, `make lint`, `make check-docs` and `make openspec-validate` results are reported in the PR that closes #3261; no test was skipped and no gate weakened.

## Not covered

The `issue-bot` forced-dispatch daily cap that refused #3261 in CI (`10/3`) is by design; the CI verdict re-judgement path and the `check-pr-acceptance` write-back are separate issues, not touched here.
