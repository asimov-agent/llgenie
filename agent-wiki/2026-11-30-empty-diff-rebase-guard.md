# 2026-11-30 — reject a rebase that collapses a pull request to an empty diff (issue #3404)

## What was verified

- The board-wide DIRTY sweep onto `7617a71c2f` moved seven PRs; #3386 (`213166dd9`) and #3384 (`9638df230`) replayed to 0 commits and 0 files while the other five kept real diffs.
- The contribution of both collapsed PRs is already present in `7617a71c2f` (the #3389 landing): the dated notes, the two openspec changes, the planner prompt and this lane's SOUL/SKILL rule text. The two "absent" lines from the initial line-by-line check are the pre-#3388 wording; main carries the same sentences with later additions appended.
- `scripts/rebase_diff_guard.py` measures commit and changed-file counts on the same base ref before and after the replay. A zero in either post-rebase count is a FAILED rebase; the bot posts the measured counts and does not push. A preserved diff is reported and passes.
- The guard rejects a zero-file result even when a commit remains, and fails closed when the before ref cannot be resolved.

## Decision

The empty outcome is resolved on the PR's existing vehicle only: close with the main sha and the file that already carry the change, or restore the original commits at the new head with their authors. No second PR is opened for #3386 or #3384. A structural gate failure may still be pushed under issue #3388, but a collapsed diff is not a "red to record" — there is no diff left for CI to judge, so the push is withheld. No main push, no merge, no gate weakening, no worktree prune. Paths in this note use `$HOME` where a home directory is meant.
