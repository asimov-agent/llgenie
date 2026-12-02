# reeval-guard-workflow-identity

## ADDED Requirements

### Requirement: gate rows are grouped by job name and workflow file

`scripts/acceptance_writeback_reeval.py` MUST resolve the workflow file of every `guard`/`scope`
check-run at the cited head from the Actions run id in `details_url`, then call the shared
`head_check_rows.superseded_ids` helper with `(job name, workflow file)` identity. Only the newest
concluded red row of each group may be selected for `gh run rerun --failed`; a newer green row from
another workflow MUST NOT supersede a red row from `ci.yml`. The selected run ids must be reported.

#### Scenario: a newer green bot guard does not hide the red CI guard

Given the four rows measured at PR #3414 head `2f4c8b7990` — a red `guard` from `ci.yml` run
`46335595205`, newer green `guard` rows from `holds.yml` and `scope.yml`, and a red `scope` row from
`scope.yml` run `46335595204` — plus an older red `guard` from a dead `ci.yml` run,
When `failed_gate_runs()` selects the governing red rows,
Then it returns exactly `46335595204` and `46335595205`: the red CI guard is selected, the newer
bot guards cannot supersede it, and the older red row is not re-run twice.
- **Test:** `tests/test_acceptance_writeback_reeval.py::test_mixed_workflow_guard_rows_keep_the_red_ci_guard`

#### Scenario: each governing red run is re-run exactly once

Given that mixed-workflow head and a green acceptance gate,
When `rejudge()` runs,
Then `gh run rerun --failed` is called once per governing red run id and no other run is re-run.
- **Test:** `tests/test_acceptance_writeback_reeval.py::test_mixed_workflow_rejudge_reruns_each_selected_run_once`

### Requirement: an unresolved workflow is never guessed into a rerun

A gate row whose workflow file cannot be resolved MUST be excluded from re-runs and reported with a
named reason in the job log and, when a summary file is supplied, in `$GITHUB_STEP_SUMMARY`. A green
gate MUST skip all re-runs.

#### Scenario: a red row with an unreadable run is named, not rerun

Given a red `guard` row whose Actions run cannot be read (empty workflow path),
When `rejudge()` evaluates that head with a summary file,
Then no run is re-run and the summary names the row and states that no guess was made.
- **Test:** `tests/test_acceptance_writeback_reeval.py::test_unresolvable_workflow_is_named_in_summary_and_never_rerun`
