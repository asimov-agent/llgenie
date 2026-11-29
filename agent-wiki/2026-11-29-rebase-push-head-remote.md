# Force-with-lease the rebased head onto the pull request remote

`scripts/rebase_bot.sh` used to stop after a failed structural gate and leave the pull-request branch behind. A completed rebase is now published to that pull request's own head repository even when the gate or the squash-close re-check is red. The red is recorded. A conflict, a dirty worktree, and a closed pull request still stop that one push. `main` is not pushed. The rebase is unfinished until `git ls-remote` on the head remote equals the rebased HEAD.

Issue #3388.
