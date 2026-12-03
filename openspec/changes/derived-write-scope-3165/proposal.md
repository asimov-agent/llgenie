## Why

At main `11681f11b4b1d28a79764fdb25c8d13bf228af2e`, `.github/workflows/rebase-bot.yml` posted its
sweep summary through `make rebase-sweep-record` with `GH_TOKEN: ${{ github.token }}` but without
`issues: write`. Run `46211597019`, job `141186358864`, died with
`GraphQL: Resource not accessible by integration (addComment)` on eight consecutive main-head runs.
`tests/test_bot_write_tokens.py` checked the scope only for a literal six-step roster that omitted
recorder, and `check_workflows.py` checks only that a permissions block exists. The failure is a
gate-coverage contract: a new issue-writing leg can merge green until a live run discovers it.

## What Changes

- Replace `ISSUE_WRITE_STEPS` with a roster derived from the tree: workflow steps that issue
  `gh issue <verb>` directly, or call a make target whose recipe (including nested targets and the
  scripts it runs) issues one.
- Judge every discovered writer for `issues: write` at job or workflow level, using a subset check
  so a legitimate new writer is covered without editing an exact list.
- Add negative and positive controls for a direct writer and for the measured rebase-bot sweep
  recorder; keep the repo-token/PAT separation and the push/dispatch guards unchanged.

## Capabilities

- `write-scope` — discovery and permission judgement of issue-writing CI steps.

## Impact

Affected: `tests/test_bot_write_tokens.py`, `docs/BOTS.md`, `CHANGES.md`, the note trio and this
OpenSpec change. No workflow permission, trigger, actor guard, secret or gate threshold changes.
