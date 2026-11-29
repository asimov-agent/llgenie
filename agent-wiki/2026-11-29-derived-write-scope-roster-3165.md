# 2026-11-29 — the write-scope gate derives its writer roster (issue #3165)

## Measured defect

At fresh `origin/main` `12d4f1ce227eb991ec933764c5a83156619bce08` (and at the issue's baseline
`11681f11b4b1d28a79764fdb25c8d13bf228af2e`) `tests/test_bot_write_tokens.py` enforced the
`issues: write` scope against a literal `ISSUE_WRITE_STEPS` list of six steps over four workflows.
`.github/workflows/rebase-bot.yml` was not in it: its step `Record the sweep summary on the tracker
(issue #2950)` ran `make rebase-sweep-record`, whose recipe calls
`scripts/rebase_sweep_record.py`, whose line 88 calls `gh issue comment`. The step is handed
`GH_TOKEN: ${{ github.token }}` but the job declared only `contents: write` and
`pull-requests: write`. A correct no-op sweep therefore died with
`GraphQL: Resource not accessible by integration (addComment)` (issue #3163, run `46211597019`, job
`141186358864`, head `11681f11b`) on eight consecutive main-head runs. Both gates stayed green:
`check_workflows.py` checks only that a top-level `permissions:` block exists and is not `write-all`,
and the write-token test never enumerated the recorder.

## What changed

- `tests/test_bot_write_tokens.py` replaces the six-entry `ISSUE_WRITE_STEPS` with
  `discover_issue_writers()`, derived from the tree: every workflow step that runs an issue-writing
  `gh` command directly, or calls a make target whose recipe issues one — following nested `make`
  calls and the `scripts/*.py` / `scripts/*.sh` the recipe runs — is judged for `issues: write` at job
  or workflow level. Direct calls use a shell regex that ignores comments; Python call sites are
  found with `ast` (call arguments and prebuilt argv lists), so a docstring mentioning
  `gh issue comment` is not mistaken for a write.
- The roster is a SUBSET check: the five legs already green at the measured sha plus the rebase-bot
  recorder must be discovered. A newly added writer is judged automatically, so no exact membership
  list can go stale when the tree legitimately grows.
- The token-separation doctrine is preserved: the repo-token writer uses `github.token`, push jobs
  keep the owner PAT, and the derived check refuses an undeclared secret on any writer. No secret,
  trigger, actor guard or gate is weakened.

## Negative and positive controls

Both controls build explicit fixture trees, so they keep proving the class after the instance fix
lands:

1. A synthetic workflow that posts with `gh issue comment` and no `issues: write` is NAMED by the
   gate (workflow, job, step); restoring the scope makes the same fixture green.
2. A fixture of `rebase-bot.yml` with the scope stripped reds on the `rebase-sweep-record` target;
   restoring the declaration greens it.

At the pre-fix tree (base `12d4f1ce`) the live gate reds with exactly:
`rebase-bot.yml:rebase step 'Record the sweep summary on the tracker (issue' via rebase-sweep-record
needs 'issues: write', has 'none'`. The other six tests, including both controls, pass.

## Dependency and out of scope

- Adding `issues: write` to `rebase-bot.yml` and proving that dispatch is green is issue #3163 /
  PR #3164 (run `46212684805`); this change does not edit that workflow. Until #3164 lands, the new
  live check correctly reds on rebase-bot — a green gate would mean the gate was weakened. #3164 was
  DIRTY/CONFLICTING at the measured tip and was handed to the rebase lane.
- #3161's cross-device image build failure and #3152/#3153 are different mechanisms, untouched.
