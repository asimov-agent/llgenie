# The daily image scan now measures every published cell nobody else scans (issue #5867)

## What was verified

Measured on `origin/main` `606164eb6` with the retention-window walk from PR #5869 in place:
`make security-scan-coverage` reports **23/27** published engine x variant cells reaching the
verdict, and the four `MISSING` lines are `sglang/cuda`, `sglang/rocm`, `strata/rocm`,
`tensorrt-llm/cuda`. A 45-day walk over every successful `engine-build.yml` run found **no**
`published-scan-*` artifact for those four at all — the registry serves digests for them
(`sglang:7df5dd09-7da30d41-cuda`, `sglang:7df5dd09-9c987c68-rocm`, `strata:0a80d5e5-e6e19f91-rocm`,
`tensorrt-llm:c66df86d-d7100c06-cuda`), so the images exist and ship, but no lane ever scanned
them. Their findings can therefore only surface at container start, which is the gap #3157/#3175
asked to close.

## Key decisions

- The target list is derived from the census, not hand-written: `uncovered_published_targets()`
  is `published_cells()` minus `scanned_cells()`, added to the `containers/scanned-images.json`
  allow-list. Adding an engine needs no edit anywhere (issue #3157's subset rule).
- A scan the lane itself ran is evidence too: `scan_image` records `engine`/`variant` beside the
  digest it judged in `image-<slug>.meta.json`, and `scanned_cells()` counts it. A meta naming a
  cell without a digest-pinned ref is refused, same attribution rule as #3036.
- An unpublished ref is a hard failure, never a silent skip: the #2706 digest rule now applies to
  the new targets too.

## Current status

Four tests added to `tests/test_security_scan.py` on the fake `gh`/registry seams (no live
registry call): uncovered cell becomes a target, covered cell is not rescanned, a lane-run meta
counts as coverage, an unattributed meta is refused, an unpublished ref fails the walk. Full file
runs 107 passed. Cadence of rarely-published cells is out of scope and lives in issue #5868.
