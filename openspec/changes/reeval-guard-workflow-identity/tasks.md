# Tasks — reeval-guard-workflow-identity

- [x] `scripts/acceptance_writeback_reeval.py` resolves each gate row's workflow file from the run id in `details_url` via the `ci_verdict.workflow_of` seam
- [x] `gate_run_selection()` groups `guard`/`scope` rows with the shared `head_check_rows.superseded_ids` helper and returns governing red run ids plus named unresolved reasons
- [x] an unresolvable workflow row is never re-run on a guess and is named in `$GITHUB_STEP_SUMMARY`
- [x] `scripts/package-layers.json` records the new `acceptance_writeback_reeval -> head_check_rows` import edge
- [x] mixed-workflow negative control: the three new tests fail on the pre-fix tree (3 failed, naming missed red run `46335595205`) and pass after the fix (15 passed)
- [x] `make openspec-validate NAME=reeval-guard-workflow-identity` and `make openspec-tasks-check` exit 0
- [x] `make check-workflows check-wiring check-docs check-dispatch-forms check-ci-discipline check-issue-bodies` green at the PR head
