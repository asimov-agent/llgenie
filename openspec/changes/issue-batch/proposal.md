## Why

One scan of the zero-job checker filed 27 issues (#6516-#6542), each recording a single retired CI
run. A reporting leg that keys its dedupe marker on a value that changes every scan - a run id, a
`generated_utc`, a head sha - re-files a fresh issue per scan instead of updating one record, which is
the spam pattern issue #2600 already exists to stop.

## What Changes

- A shared umbrella module, `scripts/issue_batch.py`, that records a stream of same-kind events as
  dated rows in ONE issue. The umbrella is found by its batch marker; each event keeps its own marker
  inside the umbrella body, so a leg's existing dedupe read still works.
- `scripts/check_zero_job_pending.py` batches its retirements through that module instead of filing
  one issue per run.
- `scripts/registry_change_issue.py` seeds an umbrella on its first scan and appends later scans' rows
  to it, using the leg's own REST body write (#2673) so the write is proven by a read-back.
- A producer survey, `scripts/issue_producer_survey.py`, measures the dedupe key of every registered
  issue producer and classifies it as per-scan or per-class. `make issue-producer-survey-report` prints
  the census; `make check-issue-producer-survey` fails RED when a NEW producer keys on a per-scan value
  and does not use the umbrella. Existing debt is grandfathered in `data/issue-producer-baseline.json`
  (#6558, #6559) so the number only falls.

## Out of scope

Converting `scripts/security_issues.py`'s rollup and `scripts/architecture_bot.py`'s stamp-keyed
issue, filed as #6558 and #6559.
