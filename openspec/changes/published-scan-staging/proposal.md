# Change: walk the published-scan fetch to the artifact retention window

Issue: #5866 (follow-up to #3157, #3175, #5064, #5065)

## Why

`make security-scan-coverage` is a subset assertion: every engine x variant the publish lane builds
must have a report folded into `security-reports/` before the verdict can judge it (issue #3157).
Measured on the current `main` tree, the fetch reaches only **19 of 27** published cells and prints
eight `MISSING:` lines — `freetoken/rocm`, `llama.cpp/rocm`, `llama.cpp-laurentzuijdwijk/rocm`,
`ollama/rocm`, `sglang/cuda`, `sglang/rocm`, `strata/rocm`, `tensorrt-llm/cuda` — even though every
one of those images is published and resolvable by digest:

```
freetoken/rocm: ghcr.io/asimov-agent/llgenie/freetoken:94938a6a-09b4bc0a-rocm index=sha256:10a0927ce5a22
llama.cpp/rocm: ghcr.io/asimov-agent/llgenie/llama-cpp:779b413a-810aa922-rocm index=sha256:e02162d2d49b5
sglang/cuda:    ghcr.io/asimov-agent/llgenie/sglang:7df5dd09-7da30d41-cuda   index=sha256:95f825123c844
```

The cause is the walk bound, not the publish lane. `scripts/fetch_published_scans.py` stopped after
the newest **60** successful `engine-build.yml` runs. The publish lane dispatches one run per cell,
so 60 runs is only a few days of the board: cells whose last publish is the 70th, 120th or 300th run
never appear in the walk, and their artifacts — uploaded with `retention-days: 30` — are still
downloadable the whole month they exist. The gate then reports an image that WAS scanned at publish
time as an unmeasured artifact, and the daily security lane is red for a reason that has nothing to
do with security.

## What Changes

- The run walk is bounded by the artifact **retention window** (30 days, matching
  `actions/upload-artifact`'s `retention-days: 30` in `engine-build.yml`), not by a fixed run count:
  it pages newest-first and stops as soon as a run predates the window, because past it there is
  nothing left to download.
- The candidate ceiling rises from 60 to 500 runs so the walk can actually reach the cells inside
  the window; the walk still stops early the moment every published cell has a report.
- A cell with no report after that walk is a real gap: the publish lane never scanned it. The census
  keeps printing it as `MISSING`, never as a covered cell.

## Impact

- Affected specs: `security-published-scan-handoff` (MODIFIED: the walk bound).
- Affected code: `scripts/fetch_published_scans.py`, `tests/test_fetch_published_scans.py`.
- No workflow change: the publish lane's per-cell upload is untouched, and the coverage gate stays a
  subset assertion — nothing is weakened or skipped to make the number green.
