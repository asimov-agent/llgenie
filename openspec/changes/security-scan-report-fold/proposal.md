# Proposal: security-scan-report-fold

## Why

The daily `security-scan.yml` lane has been red on 19 of its last 20 runs (last success
43787049546, 2026-11-16T01:34:27Z). Reading run 47028079534's log gives two independent,
mechanical causes, neither of them a finding in the code being scanned:

1. **A deferral the run built itself is re-queried against the registry.** Step `structure`
   builds the unpublished syft pin locally and prints its digest
   (`sha256:4d9631d189ab…`); step `images` then resolves the same ref, finds no registry index
   for it and exits 2 — `syft: the registry cannot answer for
   ghcr.io/asimov-agent/llgenie/syft:1844da087d23, so the pinned image
   sha256:f59cf75c… cannot be verified (issue #2609)` — aborting
   `make security-scan-images` (`mk/security.mk:65`). The deferral set (`_DEFERRAL_BUILT`,
   issue #2518) is process-local: each `make` step is its own process, so the record dies with
   the step that made it (issue #5063).

2. **The published-report fold reads a download failure as a missing scan.** The coverage gate
   (issue #3157) reported `16/27 published engine x variant cells reach the verdict` with 11
   `MISSING:` cells. Seven of those cells have `published-scan-*` artifacts; the fetcher only
   reads the newest 20 publish runs, and every artifact of a run is extracted into ONE staging
   directory, so two artifacts carrying the same filename collide:
   `run 46848805605: no published-scan-* artifact (or extracting zip archive: error extracting
   "published-scan-ollama-cpu.meta.json": openat published-scan-ollama-cpu.meta.json: file
   exists)`. A collision is printed as "no artifact" (issue #5064).

The four cells with no artifact at any age (`sglang/cuda`, `sglang/rocm`, `strata/rocm`,
`tensorrt-llm/cuda`) are a different defect — the publish lane's scan step is
`continue-on-error: true` and swallows their failures — and is filed as issue #5062.

## What Changes

- `scripts/security_scan.py` records each deferral-built scanner ref and its daemon digest in a
  file in the run's reports dir, and a later resolution of that ref takes the deferral path
  instead of querying a registry that has no index for it. A local copy whose digest differs
  from the deferral that built it is refused, naming both digests.
- `scripts/fetch_published_scans.py` walks publish runs newest-first, downloads each
  `published-scan-*` artifact into its own directory, stops as soon as every published cell has
  a report, and separates "this run has no such artifact" from "the download failed".
- No scan is weakened or skipped: the coverage assertion, the digest verification, and the
  "a scan that could not run is never reported clean" rule (issues #3157, #382) stay exactly as
  they are.

## Not covered

- The never-scanned published cells (`sglang/cuda`, `sglang/rocm`, `strata/rocm`,
  `tensorrt-llm/cuda`) is filed as issue #5062.
- Publishing the syft scanner pin at all (the Actions credential is denied `write_package` on
  GHCR) is issue #5006; this change makes the lane correct about a deferral, it does not make
  the registry publishable.
