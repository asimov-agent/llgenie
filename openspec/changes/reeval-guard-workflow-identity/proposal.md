# Write-back re-eval groups gate rows by workflow file, not name alone

## Why

Issue #3423 measured PR #3414 head `2f4c8b799000103ece19a7ad0a2301b3cf1a2fda`: three `guard` check-runs
coexisted at that head — `failure` run `46335595205` (`ci.yml`), newer `success` rows from `holds.yml` and
`scope.yml`, and a red `scope` row. `scripts/acceptance_writeback_reeval.py::failed_gate_runs` grouped by
job NAME only, so the newest green row won and `failed_gate_runs()` returned just the `scope` run: the red CI
guard was never selected for `gh run rerun --failed`, leaving `ci-verdict` and auto-merge blocked at the
same head despite a valid write-back. `scripts/head_check_rows.py` already defines the shared identity
(job name, workflow file) used by `ci_verdict` and `auto_merge`; the re-eval alone never adopted it.

## What Changes

1. `scripts/acceptance_writeback_reeval.py` resolves each gate check-run's workflow file from the Actions
   run id in `details_url` (the `ci_verdict.workflow_of` seam), groups `guard`/`scope` rows with
   `head_check_rows.superseded_ids`, and re-runs only each group's newest governing red row.
2. A row whose workflow file cannot be resolved is never guessed into a rerun; its named reason is
   printed and written to `$GITHUB_STEP_SUMMARY`.
3. `tests/test_acceptance_writeback_reeval.py` gains a mixed-workflow negative control pinned to the
   measured rows: it selects the red CI guard and the red scope row once each, and fails on the pre-fix
   tree by naming the missed red run.

## Not covered

None — the change is limited to this consumer's row selection; `head_check_rows`, `ci_verdict`,
`auto_merge` and the workflows are unchanged.
