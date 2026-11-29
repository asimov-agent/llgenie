# Change: push a behind rebase even when a check run is in progress

## Why

The rebase lane pushed a behind board onto one `main` sha, then stopped when `main` moved again because a check run was still in progress. The branches stayed behind.

## What Changes

- A `main`-based pull request whose head does not contain the just-fetched `origin/main` is rebased and pushed with plain `--force-with-lease` even when a check run is in progress at the old head.
- The next sweep pushes again when the head still does not contain the sha fetched in that sweep.
- Drafts, `do-not-merge`, engine-chore bumps, and a stacked base stay excluded. A head that already contains `origin/main` is left alone. A run is not cancelled by hand, and `main` is not pushed.
