# 2026-12-11 — the rebase treadmill's two false-reds, fixed at the gate (#6677)

## What was verified

- Cause 1 (acceptance): `check-pr-acceptance` judged a `(proven: … at head <sha>)` clause by sha
  equality/ancestry (#2288/#3108). A rebase onto a moved main rewrites every sha, and the pre-rebase
  object is unreachable in the CI checkout, so every ticked criterion reported
  `tick-stale-head-unflagged` — 24 of 26 open PRs red, re-seated by hand after every merge.
- Cause 2 (closing): `check-pr-closing` read a rebase/chore commit's `Issue: #<own>` / `(#<own>)`
  as an implementation claim needing an adjacent close — a phantom self-reference no PR can satisfy.
  11 of 26 open PRs red on it (measured on main `421ca849d`).
- Fix 1: a commit sha is historical provenance and is never a currency candidate. Only an
  `at patch <id>` binding (`make lane-patch-id`, #6586) is judged; it stays current across a rebase
  and goes stale only when the change itself is edited. `_is_provable_tick` now accepts a bare
  `(proven: <cmd> rc=0)` with no sha (#6674 AC-1).
- Fix 2: the pull request's own number is discarded from the claim set (`PR_NUMBER`), since GitHub
  shares one number sequence across issues and pull requests; every other claim is still enforced.
- Proven by real-git tests (159 pass across both suites) and end-to-end on red PR #6581: the closing
  gate drops the phantom `#6581` and keeps the real `closes #6546`; the acceptance gate no longer
  reddens the moved-head sha proof. Spec: `openspec/changes/rebase-treadmill-false-reds`.

Related: [the rebase lane's stale-head guards](2026-11-02-rebase-lane-stale-head-guards-1464.md), [the rebase lane's stale-base pitfalls](2026-10-31-rebase-lane-pitfalls-stale-base.md).
