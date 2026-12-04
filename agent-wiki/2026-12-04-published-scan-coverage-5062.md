# 2026-12-04: a failed publish-time scan is reported, not swallowed (issue #5062)

Issue: https://github.com/asimov-agent/llgenie/issues/5062 — four published engine x variant
cells (sglang/cuda, sglang/rocm, strata/rocm, tensorrt-llm/cuda) sit in the coverage denominator
and have never produced a publish-time scan report, because the publish lane's
`published-image-scan` step is `continue-on-error: true` and a scanner hiccup dies silently in
the log (measured in run 47028079534).

## What was verified against the spec

OpenSpec change `published-scan-coverage` (validated, rc=0). Spec: a publish-time scan failure
produces a `scan-failed` sentinel meta, the step summary names `UNSCANNED <engine>/<variant>`,
and the sentinel never greens the coverage gate.

- `.github/workflows/engine-build.yml`: the scan step now wraps `make security-scan-published`
  in an `if !` branch writing
  `security-reports/published-scan-<engine>-<variant>.meta.json` with
  `"status": "scan-failed"`, engine, variant and the error, plus an `UNSCANNED` line in the step
  summary. `continue-on-error` stays: a hiccup must not red a published, binary-verified cell.
- `scripts/security_scan.py`: `scanned_cells()` skips `scan-failed` metas (they are NOT scanned);
  new `unscanned_published()` reads the sentinels; `coverage()` carries them; `check_coverage()`
  prints `UNSCANNED: <cell> (scan failed: <cause>)` instead of a silent `MISSING`.
- `make check-security-scan` guard: the workflow step must carry the `scan-failed` branch.
- Tests: 103 passed in `tests/test_security_scan.py` including the new
  `test_a_failed_publish_scan_is_reported_unscanned_not_silent` (sentinel excluded from
  coverage, census names it UNSCANNED, gate stays red).

## Current status

PR from `feat/published-scan-coverage` links and closes #5062. The fetch-side defect (#5064)
was already landed; this change makes the never-scanned cells visible so the coverage gate can
name them. Gates: `make check-workflows`, `make check-security-scan`, `make lint`,
`make lane-preflight` green at the head.
