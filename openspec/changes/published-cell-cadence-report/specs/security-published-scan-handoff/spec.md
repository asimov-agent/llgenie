# Spec Delta: security-published-scan-handoff

## ADDED Requirements

### Requirement: The coverage census names when each published cell was measured

The daily coverage census SHALL print, for every published engine x variant cell that has a report,
the date that report was measured, and SHALL label a report older than the publish lane's artifact
retention window as `STALE` with its age in days. A cell with no report at all stays `MISSING` and
keeps the gate red.

#### Scenario: a covered cell prints its measurement date

- **Given** folded publish reports whose metas carry `scanned_at` dates
- **When** `make security-scan-coverage` prints the census
- **Then** each covered cell prints `LAST MEASURED: engine/variant <date>` and the run exits 0

#### Scenario: a report outside the retention window is named stale

- **Given** a publish report whose `scanned_at` is 40 days old
- **When** the census prints
- **Then** the cell is labelled `STALE` with its age in days, against the 30-day window the publish lane uses

#### Scenario: a failed scan contributes no date

- **Given** a cell whose only meta is a `scan-failed` sentinel with a `scanned_at` stamp
- **When** the age census reads the reports
- **Then** the cell has no measurement date, because a run that judged nothing cannot be an age

#### Scenario: the stale bound matches the publish lane

- **Given** `.github/workflows/engine-build.yml` with `retention-days: 30`
- **When** the census decides what counts as stale
- **Then** it uses the same 30 days, and a test fails if the two numbers disagree
