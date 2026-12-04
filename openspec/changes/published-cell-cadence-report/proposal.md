# Change: the coverage census reports the age of every published cell's report

Issue: #5868 (follow-up to #3157, #5062, https://github.com/asimov-agent/llgenie/issues/5867)

## Why

`make security-scan-coverage` prints a covered count and a MISSING list, but nothing about when a
covered cell was last measured. Six of the 27 published cells publish so rarely that their publish
scan artifacts sit outside the 30-day retention window (`engine-build.yml`, `retention-days: 30`), so
the census reports them as covered on evidence that is weeks old — and a reviewer cannot see that.

## What changes

- `security_scan.last_measured()` reads the newest `scanned_at` from every folded
  `published-scan-*.meta.json`; a `scan-failed` sentinel contributes no date (issue #5062).
- `report_age()` / `stale_reports()` compare that date with `PUBLISH_RETENTION_DAYS = 30`, the window
  the publish lane actually uses, and a test asserts the constant matches the workflow's
  `retention-days`.
- `coverage()` carries `measured` and `stale`, and `check_coverage()` prints one
  `LAST MEASURED: engine/variant <date>` line per cell plus a `STALE:` line naming the age for any
  report outside the window. The gate stays red only for cells with no report at all.

## Impact

- Affected specs: `security-published-scan-handoff` (ADDED requirement)
- Affected code: `scripts/security_scan.py`, `tests/test_security_scan.py`
- No new make targets; `make security-scan-coverage` is the gate that prints the census.
