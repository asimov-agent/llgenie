# The head cache now outlives the lane that wrote it (#5918)

**Verified against:** `openspec/changes/vehicle-cache-durable/specs/acceptance-evidence/spec.md`

The per-head vehicle cache (issue #5912) was written to `audit-out/vehicle-cache.json`, a
gitignored lane directory, so every lane started cold and paid the full head crawl (issue #5918).

**Decisions**

- `cache_root()` resolves the durable root: `$LLGENIE_AUDIT_CACHE` if set, else
  `~/.cache/llgenie-audit`. `default_cache_path(repo)` keys it per repo
  (`owner_repo/vehicle-cache.json`) so two repos never share measurements, and the path
  is never inside the repository tree.
- The default TTL is 72 h (was 6 h), which spans the weekly sweep while keeping the
  head-sha + newest-check-run-id keying and the "same closing PR" test as the safety rails.
- `mk/bots.mk` no longer pins the cache to `$(AUDIT_OUT)`, so the legs resolve the default.
- The report prints `cache <path> written <iso>, TTL <h>, oldest reused record <n>h old`
  so a reused record's age is visible in the output.

**Status:** four scenarios in `tests/test_audit_acceptance_ticks.py` — a cold lane reuses the
durable cache with no GitHub crawl left in the fixture, the default path stays out of the repo
tree and out of `audit-out/`, a 71 h-old record is trusted, a 73 h-old record is re-measured
(32 passed in that module).
