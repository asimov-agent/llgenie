## Why

Issue #5062: four engine x variant cells the publish lane builds (sglang/cuda, sglang/rocm,
strata/rocm, tensorrt-llm/cuda) are in the coverage denominator but have never produced a
publish-time scan report — across the 1200 most recent engine-build artifacts there is no
`published-scan-<engine>-<variant>` for them. The publish lane's `published-image-scan` step is
`continue-on-error: true`, so a scanner hiccup on a published cell dies silently in the log: the
cell is never scanned, nothing says so, and the coverage gate (#3157) can only report it as
MISSING with no cause.

## What Changes

- The publish lane's `published-image-scan` step no longer swallows a failed scan: on failure it
  writes a `published-scan-<engine>-<variant>.meta.json` sentinel with `status: "scan-failed"`
  (engine, variant, ref, error) into `security-reports/`, and prints `UNSCANNED <engine>/<variant>`
  to the step summary. The cell still does not red the run — the image is already published and
  binary-verified — but the failure is named, uploaded as the artifact, and reaches the daily lane.
- `scripts/security_scan.py` `scanned_cells()` treats a `scan-failed` sentinel as NOT scanned but
  names it in the coverage census: `check_coverage()` prints `UNSCANNED <cell> (scan failed: ...)`
  for every sentinel, so "unscanned" is a reported state, not a silent absence.
- `make check-security-scan` gains a guard that the publish lane's scan step carries the
  sentinel-failure branch.
- Tests: a `scan-failed` meta is excluded from coverage and named as unscanned; the workflow guard
  passes on the shipped step.

## Impact

- Affected: `.github/workflows/engine-build.yml` (scan step), `scripts/security_scan.py`
  (`scanned_cells`, `check_coverage`, `check`), `tests/test_security_scan.py`, docs trio.
- No gate is weakened: a sentinel never greens coverage; it only names why a cell is missing.
