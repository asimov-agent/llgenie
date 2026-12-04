# The published-scan walk is bounded by the retention window, not a run count (issue #5866)

## What was verified

Measured on `origin/main` `196a313040d0d9ab823ca942f9777bcf06368948`, in a clean worktree:

```
make -s security-published-reports STAGING=<scratch> REPO=asimov-agent/llgenie   # 19 published cell(s), 76 report(s) folded
make -s security-scan-coverage    # 19/27 published engine x variant cells reach the verdict  (rc=1)
MISSING: freetoken/rocm, llama.cpp/rocm, llama.cpp-laurentzuijdwijk/rocm, ollama/rocm,
         sglang/cuda, sglang/rocm, strata/rocm, tensorrt-llm/cuda
```

Those eight cells are published — the registry resolves each of their tags to an index digest (e.g.
`llama-cpp:779b413a-810aa922-rocm` → `sha256:e02162d2d49b5`) — and their publish-time scan artifacts
exist: `published-scan-ollama-rocm` on run 46958176005, `published-scan-llama-cpp-rocm` on
46958154405, `published-scan-freetoken-rocm` on 46522734583. `scripts/fetch_published_scans.py`
simply never looked that far back: `DEFAULT_LIMIT = 60` cut the walk at the newest 60 successful
`engine-build.yml` runs, which is a few days of the board.

## Key decisions

- The bound is the **artifact retention window** (30 days, the `retention-days: 30` the publish lane
  uploads with), not a run count. Paging stops as soon as a run predates the window: past it there is
  no artifact to download, so continuing is an API storm with no payload.
- The ceiling rose to 500 runs so every run inside the window is reachable; the walk still stops
  early once every published cell has a report (the coverage-complete stop from #5064).
- The census is unchanged in severity: a published cell with no report after the walk is still
  `MISSING`, and `make security-scan-coverage` still exits non-zero. Nothing is skipped or weakened
  to make the number green — that is the standing rule on this target.
- A test pins `RETENTION_DAYS` to the literal `retention-days: 30` in `engine-build.yml`, so the two
  cannot drift apart.

## Current status

Implemented in `scripts/fetch_published_scans.py` with tests in `tests/test_fetch_published_scans.py`
(9 passed on the fake `gh` seam: pages past the newest 60 runs, stops at the retention boundary,
still names a genuinely missing cell). OpenSpec change `published-scan-staging` validates. Live
re-run of the fold on this branch confirms the walk now reaches the rocm/sglang/tensorrt-llm publish
runs. Issue #5866, PR #TBD.
