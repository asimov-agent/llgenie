## Why

The vehicle-leg head cache (issue #5912) is written to `audit-out/vehicle-cache.json`, the gitignored lane scratch directory. Every lane therefore starts cold and pays the full per-head crawl before it can reuse anything, which halves the saving the cache was built for (issue #5918).

## What Changes

- The cache lives in a durable, repo-keyed path outside the lane directory: `$LLGENIE_AUDIT_CACHE/<owner>_<repo>/vehicle-cache.json`, defaulting to `~/.cache/llgenie-audit/`. `--vehicle-cache` still overrides it.
- The default TTL is 72 hours, not 6, so a record written by an earlier lane is still usable on the next scheduled sweep.
- The audit report prints when the cache it read was written, so a reused record's age is visible.
- The cache is never committed: it stays outside the repository tree.

## Out of scope

None — the GHCR-hosted artifact alternative named in the issue is not needed; the repo-keyed scratch path is the location the issue sanctions.
