# Every make step that reaches `gh` names its credential (#5884)

**Issue:** [#5884](https://github.com/asimov-agent/llgenie/issues/5884)
**OpenSpec change:** `gh-credential-roster` (capability `bot-credentials`)

## What was verified

The scan walks each workflow step's `make <target>` into the target's recipe, then into the scripts
that recipe runs, and flags a step that reaches `gh` while declaring no credential. Measured on
`origin/main` `99d11dc77f86aa73cd1bac881af05abdd47ee8d0`: 12 steps in 7 workflows —
`ci.yml/guard` (git-identity-apply, check-git-identity, check-pr-authors, ci-scope),
`scope.yml/scope` (ci-scope), `ci-frozen-reaper.yml/reap` (ci-frozen-reaper),
`engine-build.yml/build` (build-engine, push-engine), `rebase-bot.yml/rebase` (verify-bot-outcome),
`registry-liveness.yml/liveness` (check-engine-pins-published, twice),
`run-failure-reactor.yml/react` (verify-bot-outcome). The issue's seven-step count was measured on an
older tip (`cd7ab9dff2`); the derived scan finds more because it follows recipes into scripts.

## Decisions

- The credential is declared at **job** level: one line per job covers every step in it, and the
  scan reads step → job → workflow in that order.
- A step that pushes a branch keeps the owner PAT for the push (a `GITHUB_TOKEN` push starts no
  workflows, #493); the added `GH_TOKEN` only authenticates the CLI calls.
- The gate is DERIVED, not a roster. #3165 showed what a literal list costs: rebase-bot's
  `make rebase-sweep-record` reached `gh` and was invisible to the six-entry roster, and eight
  main runs went red on `addComment`.

## Status

`pytest tests/test_bot_write_tokens.py -q` → 13 passed, rc=0 (11 before, +2). `make -s
check-workflows` rc=0. The lanes themselves (guard, scope, reap, engine-build, rebase, liveness,
reactor) run on their own triggers — the agent does not dispatch pipelines (CI pipeline discipline).
