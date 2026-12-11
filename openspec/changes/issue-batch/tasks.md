## 1. The umbrella module

- [x] Write `scripts/issue_batch.py`: umbrella search (open or closed), create-or-append, per-event marker kept in the body
- [x] Make a refused write return a reason instead of a silent skip
- [x] Test it with a fake `gh` (`tests/test_issue_batch.py`): first scan creates, second scan appends only unseen events, closed umbrella still dedupes, failure surfaces - 4 passed

## 2. Convert the producers that storm

- [x] `scripts/check_zero_job_pending.py` batches its retirements through the module (tested in `tests/test_check_zero_job_pending.py`, 36 passed)
- [x] `scripts/registry_change_issue.py` seeds an umbrella and appends scan rows via its own REST body write (`tests/test_registry_change_issue.py`, 16 passed)
- [x] Register `issue_batch.file_batch` in `scripts/issue_body.py::PRODUCERS` so `check-issue-bodies` validates its body

## 3. Measure the rest

- [x] Write `scripts/issue_producer_survey.py` classifying every producer by dedupe-key cardinality
- [x] Wire `issue-producer-survey-report` (prints, never fails) and `check-issue-producer-survey` (gates) in `mk/gates.mk`, `scripts/ci_unit.py`, and `scripts/issue_bot_gates.py`
- [x] Grandfather the existing debt in `data/issue-producer-baseline.json`, each entry pointing at the issue that pays it off (#6558, #6559)
- [x] Test the survey (`tests/test_issue_producer_survey.py`, 6 passed)

## 4. Document and verify

- [x] Dated agent-wiki note naming issue #6549 and the PR, plus a `docs/changes.d/` row and BOTS.md prose for both new targets
- [x] `make openspec-validate NAME=issue-batch` passes, and the FAST gates are green on the committed head before push
