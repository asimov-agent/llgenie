# Coverage census reports the age of every published cell's report (issue #5868)

Verified against `openspec/changes/published-cell-cadence-report`:

- Scenario "a covered cell prints its measurement date": `last_measured()` reads the newest
  `scanned_at` from the folded `published-scan-*.meta.json` files and `check_coverage()` prints
  `LAST MEASURED: engine/variant <date>` for each covered cell.
- Scenario "a report outside the retention window is named stale": a 40-day-old meta prints
  `STALE: strata/rocm last measured 40 days ago, outside the 30-day publish retention window`.
- Scenario "a failed scan contributes no date": the `scan-failed` sentinel is skipped, so a cell with
  only a failure meta has no age (issue #5062's rule).
- Scenario "the stale bound matches the publish lane": the test reads
  `.github/workflows/engine-build.yml` and asserts `retention-days: 30` equals
  `security_scan.PUBLISH_RETENTION_DAYS`.

Decisions:

- Staleness is reported, not gated: a cell with a report still counts as measured, and only a cell
  with no report at all keeps `MISSING` and reddens the gate. The daily lane scans cells that have no
  report (issue #5867), so age is provenance, not a failure.
- The cadence half of the original issue — publishing every matrix cell weekly — was moved to its own
  issue, https://github.com/asimov-agent/llgenie/issues/5873, so this change ships one objective.

Status: `scripts/security_scan.py` (`last_measured`, `report_age`, `stale_reports`,
`PUBLISH_RETENTION_DAYS`, `coverage`, `check_coverage`) and `tests/test_security_scan.py` (4 new
tests, 107 passed in the file).
