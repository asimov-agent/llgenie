## Why

A sweep runs in a lane worktree and writes its working state there: review records under
`.review-records/`, response caches under `cache/acceptwave/`, and hand-written helper scripts at the
repository root. None of it is gitignored, so a sweep that commits everything in its worktree commits
the scratch too.

Measured 2026-12-08 against `origin/main` `2bd3162c3637c67291b8bf2adf948ea4cd187c67`: `origin/main`
carries 0 `.review-records/` files, 0 `cache/` files and 0 root-level `.py` files. The heads of PRs
#6555, #6557, #6560 and #6562 each carried 16 `.review-records/*.md`, 53 `cache/acceptwave/*` and two
root-level scripts — 71 files of one agent's runtime state. `make lint` fails on the committed JSON
caches (no trailing newline), so those lanes could not go green for a reason unrelated to their code,
and a reviewer had to find the real diff inside the noise.

## What changes

- `.gitignore` covers `.review-records/` and `cache/acceptwave/`, so scratch never enters a tree.
- `scripts/check_lane_scope.py` adds the standing report/check pair: `make lane-scope-report` prints
  the paths the branch adds and names the scratch without failing; `make check-lane-scope` exits 1
  naming each finding.
- Both targets join `scripts/ci_unit.py`, classified `DEFERRED` in `scripts/issue_bot_gates.py`
  (`FAST_GATES` is the fixed #475 list).
