## ADDED Requirements

### Requirement: A publish-time scan failure is reported, not swallowed

The publish lane SHALL record a failed `published-image-scan` step as a named, uploaded sentinel
so the daily coverage lane can report the cell as unscanned with its cause, instead of counting it
as a silent MISSING cell.

#### Scenario: a scanner hiccup on a published cell produces a sentinel

- **Given** a publish cell (engine x variant) whose `make security-scan-published` step exits non-zero
- **When** the cell finishes with the image already published and binary-verified
- **Then** `security-reports/published-scan-<engine>-<variant>.meta.json` exists with `status` `scan-failed`, the engine, the variant, the scanned ref and the error
- **And** the step summary names `UNSCANNED <engine>/<variant>`
- **And** the run is not reddened by the scan hiccup

#### Scenario: the sentinel never greens the coverage gate

- **Given** a `scan-failed` sentinel for `sglang/cuda` in the folded reports
- **When** `make check-security-scan` runs the coverage census
- **Then** `sglang/cuda` is not counted as scanned
- **And** the census prints `UNSCANNED sglang/cuda (scan failed: ...)` naming the cause

#### Scenario: the guard knows the step carries the failure branch

- **Given** the committed `.github/workflows/engine-build.yml`
- **When** `make check-security-scan` inspects the `published-image-scan` step
- **Then** the step carries the sentinel-failure branch (`scan-failed`), or the guard fails
