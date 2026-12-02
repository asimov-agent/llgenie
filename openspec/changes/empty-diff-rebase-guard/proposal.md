# Change: reject a rebase that collapses a pull request to an empty diff

## Why

The board-wide DIRTY sweep on `7617a71c2f` rebased seven PRs. Two of them (#3386 `213166dd9`, #3384 `9638df230`) came back with 0 commits and 0 changed files, yet the rebase was reported as a success. GitHub auto-closed both vehicles unmerged. The other five swept PRs kept real diffs, so this was a silent collapse of a PR's entire contribution, not a display artefact. A rebase must never be called successful when it erased the diff it was asked to carry.

## What Changes

- The rebase path measures the PR's commit count and changed-file count before the rebase (fetched head vs the base) and after the rebase (replayed HEAD vs the base).
- A post-rebase count of 0 commits or 0 files when the pre-rebase count was non-zero is a FAILED rebase. The bot posts the measured before/after counts and does not push.
- A rebase that preserves a non-empty diff is unaffected; the guard reports its measured counts and the existing force-with-lease push proceeds.
- An empty outcome is resolved on the PR's existing vehicle: close it with the main sha and file that already carry the change, or restore the dropped commits at the new head with the original authors. No second PR is opened.
