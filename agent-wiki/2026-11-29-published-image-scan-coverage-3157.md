# 2026-11-29 — published-engine-image scan reports now reach the tracker (#3157)

## Verified against the issue

At `main` `11681f11b4b1d28a79764fdb25c8d13bf228af2e`, `engine-build.yml` scans every published
engine image but only `containers/scanned-images.json`'s `llama.cpp/cuda` is judged daily; the other
cells' reports die with the workflow log. Measured `engine_image.matrix(ci=True)` at this head:
**27** published cells, 1 covered — the issue's 29 counted the two `vllm` GPU cells that
`DEFAULT_CPU_ONLY` excludes. The fix uses a subset assertion, so neither number is hard-coded.

## Decisions

- The publish cell writes `published-scan-<engine>-<variant>.meta.json` with the exact
  `ref@sha256:<digest>` it scanned (the #3036 attribution contract) and uploads the reports as an
  artifact named `published-scan-<engine>-<variant>`. `continue-on-error: true` stays on the scan:
  no scan was weakened, skipped or replaced to green the count.
- The daily lane folds those artifacts into `security-reports/` before `make security-verdict` and
  `make security-issues`, so findings from published images outside the allow-list are judged by the
  same policy and tagged with the exact image digest. Reports are deduplicated per cell (newest by
  `scanned_at`, `run_id`), and a meta without a digest-pinned ref is refused rather than filed as a
  checkout dependency.
- Coverage is `published <= scanned`, read live from `engine_image.matrix(ci=True)`; an added engine
  needs no test edit, a removed/unuploaded cell reds. Both the fetch and the coverage step are
  captured like the verdict and raised by the LAST workflow step, after the issues are filed.
- The negative-control test proves the class: one missing report reds, restoring it passes, an extra
  scanned cell is harmless. `tests/test_security_scan.py` — 83 passed in `llgenie/test:latest`.

## Not covered here

A live cross-run artifact download cannot be proven hermetically; the first daily `security-scan`
run after merge is the verification point for the `gh` discovery/download of `published-scan-*`
artifacts (tracked in the issue's `Not covered`). Nothing in this change depends on a re-scan of the
matrix in the daily lane.
