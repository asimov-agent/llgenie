# The closure gate settles its read before it verdicts (#5023)

**Issue:** #5023. **OpenSpec change:** `verify-closure-read-window`.

## Problem, measured

`scripts/verify_closure.py` read the merged PR's closing references exactly once, the instant
`make auto-merge` returned from the merge. GitHub applies a body's `closes #n` asynchronously, so that
single read can still see the issue open. Measured on main CI run 46992887298 (job `merge`, head
`72576418fa6b`, 2026-12-02T23:15:41Z): PR #5021 merged at 23:15:36Z, the gate printed
`[verify-closure] #5015: OPEN` and reddened the landing lane (`make: *** [mk/bots.mk:357: auto-merge]
Error 1`), while `gh api repos/asimov-agent/llgenie/issues/5015` reports
`closed_at: 2026-12-02T23:15:41Z` — the close did bind, five seconds after the read.

## Decision

Every read is repeated inside a settle window before a verdict is printed:

- `_settle(read, settled, label, window, delay, sleep)` re-reads until the state is settled or the
  window is spent, printing `re-reading (i/window)` on each retry so a settle is visible in the log.
- The PR's own state is settled first (a squash-merge can read as `OPEN` microseconds after landing),
  then each closing reference.
- Window: `--window`/`--delay` flags or `VERIFY_CLOSURE_WINDOW` (default 6 reads) /
  `VERIFY_CLOSURE_DELAY` (default 3 s). `window=1` is the pre-fix single read.
- Exit codes are unchanged: 0 all closed, 1 a reference still open after the window (naming it), 2 the
  PR is not merged.

A keyword that truly never bound is still a FAIL, naming the issue, once the window is spent — the
fix widens the read, it does not soften the gate.

## Status

Implemented on `fix/verify-closure-read-window`. `tests/test_auto_merge.py` covers the three shapes
with a fake `gh` that answers the first N reads with the unsettled state: a close that lands after the
merge settles green in three reads, `window=1` reproduces the old false red, a genuinely open issue
stays red after the window, and the env knobs size the settle.
