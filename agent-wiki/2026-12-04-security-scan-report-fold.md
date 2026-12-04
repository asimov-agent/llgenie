# A scanner deferral survives the step that built it (issues #5063, #5064)

## What was verified

Read from the daily lane's own log, not from a local run. The newest failing
`security-scan.yml` run (47028079534, 2026-12-03T03:29:46Z, schedule) prints:

```
[security-scan] syft: ghcr.io/asimov-agent/llgenie/syft:1844da087d23 has no index in the registry;
  it will be built locally from containers/scanners/syft/Dockerfile and scanned as-is
...
[security-scan] syft: the registry cannot answer for ghcr.io/asimov-agent/llgenie/syft:1844da087d23,
  so the pinned image sha256:f59cf75c939f... cannot be verified (issue #2609)
Process completed with exit code 2.
```

The deferral is built in the `structure` step and re-verified in the next one. `_DEFERRAL_BUILT`
(issue #2609, shipped in `ef45e6e87`) is a process-local `set`, so it dies with the `make` step that
filled it and the next step falls back to the registry lookup the deferral exists to avoid. That is
issue #5063: the lane aborts on the very image it decided to build itself. `make: ***
[mk/security.mk:65: security-scan-images] Error 1`.

The same log names the second defect four times:

```
[fetch-published] run 46848840445: no published-scan-* artifact (issue #3157)
  error extracting "published-scan-ollama-cpu.meta.json": openat ...: file exists
```

`gh run download` unpacks every artifact of a run into ONE staging directory, so two artifacts
carrying the same filename collide, the download exits non-zero, and the fetcher's only response is
"no artifact". The fetch also reads only the newest 20 successful publish runs
(`run_ids(..., limit=20)`), while 27 engine x variant cells are published and 23 distinct report
names exist in the artifact history. Issue #5064.

## Key decisions

- The deferral is a fact about the RUN, so it is written to a file in the run's reports dir
  (`DEFERRAL_STATE`, default `REPORTS/.scanner-deferrals.json`, env-overridable) and read back by
  every later step. A ref recorded as deferred is never asked of the registry again; if the local
  copy then reports a digest different from the one recorded, the lane refuses outright rather than
  silently scanning a different image (issue #2609's divergence class).
- The ref is recorded even when `docker image inspect` yields nothing: the ref is the fact, the
  digest fills in on the next step.
- Each `published-scan-*` artifact is downloaded into a directory named for itself, so no filename
  can collide. Pagination walks the publish runs newest-first and stops as soon as every published
  cell has a report - the limit is a budget, not the coverage definition.
- A download failure is logged as a download failure, never as a missing report.
- Coverage stays a subset assertion (`published ⊆ scanned`) so adding an engine never reds the gate
  (issue #3157); the fix produces reports and never weakens a scan (issue #3157, #382).

## Status

Gates run before push: `pytest tests/test_security_scan.py tests/test_fetch_published_scans.py -q`
(108 passed), `make openspec-validate NAME=security-scan-report-fold`, `make -s check-docs`,
`make -s check-issue-bodies`, `make lane-preflight`. The four engine x variant cells that never
produced a publish-time report at all (`sglang/cuda`, `sglang/rocm`, `strata/rocm`,
`tensorrt-llm/cuda`) are their own issue,
https://github.com/asimov-agent/llgenie/issues/5062.
