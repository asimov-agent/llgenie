# Spec Delta: security-published-scan-handoff

## MODIFIED Requirements

### Requirement: The published-report walk covers every run whose artifact still exists

The daily security lane SHALL fetch the publish-time engine-image scan reports from every successful
`engine-build.yml` run whose artifact is still inside the upload retention window, stopping as soon as
every published engine x variant cell has a report. The walk SHALL NOT be bounded by a fixed number
of runs, and a cell with no report after that walk SHALL still be reported as a coverage failure.

#### Scenario: A cell published beyond the newest-run ceiling is still fetched

- **Given** a published engine x variant cell whose last publish run is older than the newest 60
  successful publish runs but younger than the 30-day artifact retention window
- **When** `make security-published-reports` walks the publish runs
- **Then** that run is visited, its `published-scan-*` artifact is downloaded into its own directory,
  and the cell appears in the coverage census as covered rather than `MISSING`

#### Scenario: The walk stops where the artifacts no longer exist

- **Given** a page of successful publish runs whose `created_at` predates the retention window
- **When** the walk reads that page
- **Then** it stops paging, so no run whose upload has expired is downloaded

#### Scenario: A genuinely unscanned published cell is still red

- **Given** a published engine x variant cell with no `published-scan-*` artifact anywhere inside the
  retention window
- **When** `make security-scan-coverage` runs
- **Then** the cell is printed as `MISSING` (or `UNSCANNED` if a scan-failed sentinel names the cause)
  and the step exits non-zero
