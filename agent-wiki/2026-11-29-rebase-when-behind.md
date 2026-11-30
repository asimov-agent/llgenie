# 2026-11-29 — rebase when behind (issue #3376)

## What was verified

- `agents/llgenie-pr-merge-conflict/SOUL.md` and `skills/llgenie-pr-rebase/SKILL.md` say a `BEHIND` pull request whose base is `main` is rebased onto the fetched `origin/main`.
- A head that already contains that sha is left alone. Drafts, `do-not-merge`, engine-chore bumps, and a stacked base stay excluded.
- The same sentence is in the planner orchestration note and in the architect, engine, and security restatements.

## Decision

The owner directive of 2026-11-29 supersedes the conflict-only clause of #1015. The lane still does not rebase through a live run, and it still messages the owning lane before the push. The acceptance proof-head check is unchanged.
