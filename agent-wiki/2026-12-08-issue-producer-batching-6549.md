# Reporting legs filed one issue per event, so one scan filed 27 (issue #6549)

## Verified against the spec

`openspec/changes/issue-batch` — capability `issue-batching`. The umbrella lives in
`scripts/issue_batch.py`; the retirement leg is the worked example in
[[2026-11-13-zero-job-zombie-retirement-2600]] and the survey now measures every producer.

A scan that keys its dedupe marker on a per-scan value re-files an issue every scan. Measured on
`origin/main` `2bd3162c3637c67291b8bf2adf948ea4cd187c67` with `make issue-producer-survey-report`:
12 registered producers, **3 per-scan** (`scripts/security_issues.py`, `scripts/registry_change_issue.py`,
`scripts/architecture_bot.py`) and **9 per-class**.

**Decision.** The pattern is shared, not per-leg: `scripts/issue_batch.py::file_batch` finds the umbrella
by its batch marker (open OR closed), creates it if absent, and appends one dated row per event, each row
ending with that event's own marker. Dedupe is unchanged because the per-event marker is still in the body;
only the container changes. `scripts/check_zero_job_pending.py` and `scripts/registry_change_issue.py` both
route through it. A refused write returns a reason, so a leg never reports success it did not achieve.

**Gate.** `make issue-producer-survey-report` prints the census and exits 0; `make check-issue-producer-survey`
fails RED on a NEW per-scan producer that does not use the umbrella. Existing debt is grandfathered in
`data/issue-producer-baseline.json`, each entry naming the issue that will pay it off (#6558, #6559) - the
debt count only falls.
