# 2026-11-29 — rebase the worktree, push, then fix the red (issue #3385)

## What was verified

- The rebase soul and skill say a behind worktree is rebased onto the fetched `origin/main` and pushed to the pull-request branch even when `check-docs` or unit is still red.
- The sweeper prompt treats a worktree left on the old head as not done.
- The orchestrator prompt sends the remaining red to the owning lane on that same branch so the pull request can merge once the checks are green.

## Decision

A dirty worktree is reported and not reset. `main` is not pushed. A conflict still stops the push.
