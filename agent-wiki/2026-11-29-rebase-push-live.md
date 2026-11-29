# 2026-11-29 — push a behind rebase during a live run (issue #3383)

## What was verified

- The rebase soul and `llgenie-pr-rebase` skill say a main-based pull request that does not contain the fetched `origin/main` is rebased and pushed with plain `--force-with-lease` even when a check run is in progress.
- The sweeper prompt dispatches that pull request again on the next sweep when the head is still behind.
- Drafts, `do-not-merge`, engine-chore bumps, and a stacked base stay excluded.

## Decision

The owner directive of 2026-11-29 supersedes the live-run wait for this sweep. A cancelled in-progress run is an accepted cost. The lane still does not cancel a run by hand and still does not push `main`.
