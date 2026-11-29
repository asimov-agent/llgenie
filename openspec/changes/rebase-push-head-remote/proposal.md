# Change: force-with-lease the rebased head onto the pull request remote

## Why

`scripts/rebase_bot.sh` rebased a branch and then refused to publish it when a structural gate failed. The pull-request remote stayed on the old head.

## What Changes

- A completed rebase is force-with-lease pushed to the pull request's own head repository even when the structural gates or the squash-close re-check fail. The red is recorded.
- The rebase is unfinished until `git ls-remote` on that remote equals the rebased HEAD.
- A conflict, a dirty worktree, and a pull request that is no longer open still stop that one push. `main` is not pushed.
