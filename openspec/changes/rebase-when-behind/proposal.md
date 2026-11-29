# Change: rebase a pull request that is behind main

## Why

The rebase lane left a `BEHIND` pull request untouched because the conflict-only clause of #1015 said to wait for `CONFLICTING`. Those branches never picked up logic that had already landed on `main`.

## What Changes

- The conflict-only clause is superseded. A `main`-based pull request whose head does not contain the just-fetched `origin/main` is rebased, including when `mergeStateStatus` is `BEHIND`.
- Drafts, `do-not-merge`, engine-chore bumps, and a stacked base that is not `main` stay excluded.
- The rebase lane soul, its skill, the planner dispatch note, and the architect, engine, and security restatements say the same rule.
