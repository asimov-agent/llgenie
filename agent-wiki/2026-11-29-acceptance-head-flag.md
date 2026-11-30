# 2026-11-29 — acceptance head flag (issue #3374)

## What was verified

- `scripts/acceptance_head_flag.py` classifies a proven sha as current, ancestor, stale, or none. A non-ancestor stays stale (issue #3357). Covered by `tests/test_acceptance_head_flag.py`.
- A stale `(proven: <command> rc=<n> <sha>)` is rewritten to the given head only when that command exits with the recorded rc. A failing command and a run-id marker stay as written.

## Decision

`make acceptance-head-flag` is a dry run. `APPLY=1` rewrites the local body file and does not commit, push, or edit a pull request. `make acceptance-head-flag-install` copies the script onto `~/.hermes/scripts/acceptance_head_flag.py` and the planner scripts path. The non-ancestor check in `scripts/check_pr_acceptance.py` is unchanged. A pull request that is not conflicting is not rebased (issue #1015).
