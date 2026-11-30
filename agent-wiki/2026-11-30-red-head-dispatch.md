# 2026-11-30 — one card per per-PR red (issue #3430)

## What was verified

- `check-pr-acceptance-body` is matched before `check-pr-acceptance`.
- Two pull requests that fail the same make target produce two actions.
- A card titled `unblocks PR #3345` is completed when that pull request is merged, and a title that also names an open pull request is not.
- The tick prompt and the rebase prompt name `red_head_dispatch.py --apply`.

## Decision

The same make target is not a shared gate for those four checks. A shared assertion on the default branch stays on its existing vehicle. The planner does not tick a box and does not push main.
