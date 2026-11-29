# Change: rebase every worktree onto main and push, then fix the red

## Why

The rebase lane withheld the push when the rebased tree was still red. The pull-request branch stayed behind `origin/main` and could not merge.

## What Changes

- A worktree for an open `main`-based pull request is rebased onto the fetched `origin/main` and that head is pushed to the pull-request branch.
- The rebase is pushed even when `check-docs` or unit is still red. The owning lane fixes that red on the same branch and pushes again.
- A dirty worktree is reported and not reset. `main` is not pushed.
