# Proposal: verify-closure-read-window

## Why

`make verify-closure` reads the merged PR and each claimed issue exactly once, immediately after
`gh pr merge` returns. GitHub's auto-close of a `closes #n` reference lands asynchronously, so the
read can return `OPEN` for an issue that closes a second later. Measured on run 46992887298
(job `merge`, step `make auto-merge`, head `72576418fa6b`, 2026-12-02T23:15:41Z): the merge of
#5021 succeeded at 23:15:36Z, the gate printed `[verify-closure] #5015: OPEN` at 23:15:41Z and
failed the lane with `the closing keyword did not bind`, while issue #5015's own `closed_at` is
`2026-12-02T23:15:41Z` (`gh api repos/asimov-agent/llgenie/issues/5015`). The landing lane is red
for a closure that did bind, and the red is indistinguishable from the defect the gate exists to
catch — a real unbound keyword gets the same one-read verdict with no way to tell the two apart.
The PR read has the same shape: `gh pr view` right after a squash-merge can still report
`state: OPEN`, which makes the gate return 2 ("nothing to verify") instead of verifying.
GitHub issue: #5023.

## What Changes

- `scripts/verify_closure.py::verify` re-reads within a bounded settle window before it reports:
  a PR whose `state` is not `MERGED` is re-read before the "nothing to verify" exit, and a closing
  reference that reads `OPEN` is re-read before it is counted open. The window defaults to 6 reads
  3 seconds apart (env `VERIFY_CLOSURE_WINDOW` / `VERIFY_CLOSURE_DELAY`, flags `--window`/`--delay`).
- Every re-read is printed, so a settle is visible in the log (`[verify-closure] #5015: OPEN,
  re-reading (2/6)`) and a genuine open issue is still named after the window.
- The exit codes are unchanged: 0 when every claimed reference is closed, 1 (naming it) when one
  is still open after the window, 2 when the PR is not merged after the window.
- `tests/test_auto_merge.py` gains the three states the window must prove: an issue that reads
  OPEN then CLOSED is green and never fails; an issue that stays OPEN fails after the window with
  the same message; a PR read that reports OPEN then MERGED verifies instead of returning 2.
- The sleep is injectable so the tests never wait.

## Impact

- Affected specs: none previously required a settle window; this change adds the requirement.
- Affected code: `scripts/verify_closure.py`, `tests/test_auto_merge.py`. `mk/bots.mk` is unchanged:
  it already calls the script, and the window defaults live inside it.
- Affected GitHub state: issue #5023 body synced with this change; the `auto-merge` landing lane
  stops reddening on asynchronous closures.
