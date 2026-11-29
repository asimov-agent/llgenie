# 2026-11-29 — the workflow-name guard now reads `name:` the way GitHub parses it (#3160)

## What was verified

- Measured at freshly fetched `origin/main` = `12d4f1ce227eb991ec933764c5a83156619bce08`:
  37 workflows, 2 mismatches between `scripts/check_workflows.py::workflow_names()` and
  `GET /actions/workflows/<file>`. `arms.yml` was read with the suffix ` (rule 16, #873)` and
  `engine-build-pr-trigger.yml` with ` (issue #1633)`; GitHub's YAML parse ends both at the
  whitespace-preceded `#`, so the API reports `... (rule 16,` and `... (issue`.
- Baseline `make check-workflows` rc=0 on the untouched tree — the roster guard could not see the
  drift, and a fixture key carrying GitHub's own name was reddened as `workflow-run-uncovered`
  plus `workflow-run-exemption-stale` (rc=2 in the issue's mutation proof).
- Negative control: three new tests in `tests/test_workflows_valid.py` failed on the untouched base
  (`3 failed, 43 deselected`, rc=1), one naming exactly 2 mismatched names; after the fix they pass
  (`3 passed, 43 deselected`, rc=0) and a live API re-measurement reports `total: 37 mismatches: 0`.
- Gates at the fix head: `make check-workflows` rc=0, `make check-docs CHECK_DOCS_BASE=origin/main`
  rc=0, `make openspec-validate NAME=workflow-name-roster-github-parse-3160` rc=0, and
  `make test-unit` rc=0 (`4612 passed, 13638 deselected in 1107.82s`).

## Decision

Fix the reader, not the workflow names. `scripts/ci_verdict.py` already resolves workflows by FILE
because GitHub stores run names truncated; renaming the two workflows to quoted names would change
what GitHub reports and make that documented measurement stale for no functional gain. One shared
decoder (`scripts/verdict_roster.py::unquote`) now strips a bare ` #comment` and keeps a quoted `#`,
so `workflow_names`, `poster_workflows`, the roster reader and the coverage gate cannot disagree
with GitHub. The two exemption keys are recorded under the names GitHub actually reports. This is
the "parsed exactly as GitHub parses it" half of acceptance criterion 2 — no new finding type,
no workflow file rename, no roster churn.

## Not covered

No workflow file was renamed and no `workflow_run.workflows:` roster was edited. The separate
question of whether those two human-facing names should display their issue references in GitHub's
UI (by quoting the YAML scalar) is not needed for roster parity and is left alone; if wanted, it
belongs in its own issue because it changes the API-visible name of two workflows.
