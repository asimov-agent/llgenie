# The tick audit remembers the heads it already measured (issue #5912)

## What was verified against the spec (`openspec/changes/vehicle-head-cache/`)

- **A per-head record, keyed by head sha.** `scripts/audit_acceptance_ticks.py` gained
  `CACHE_SCHEMA = "vehicle-cache/1"`, `load_vehicle_cache()`, `save_vehicle_cache()`,
  `cache_usable()` and `head_checks_cached()`. Each record stores the closing PR number, the
  newest check-run id observed at that head, the check set, and both a UTC string and a unix
  timestamp of the measurement. The file is written atomically (`tmp` + `replace`), so a
  half-written cache is never read as a measurement.
- **Reuse is the default, re-read is the exception.** A head is answered from the record when
  the closing PR matches, the record actually holds a check set, and the measurement is inside
  the TTL (default 6 h, `--cache-ttl-hours`). A rebased or amended PR produces a *different*
  head sha, which is a different key — so the new head is always measured fresh, never inherited.
- **A failed read is never trusted.** `_head_check_rows()` stores `None` for an unreadable head
  and `cache_usable()` refuses a record whose `checks` is null, so an unreadable vehicle stays
  unreadable on every later run rather than silently becoming clean.
- **The report names the denominator's age.** `audit()` prints `vehicle heads: N reused from
  cache, M read anew (cache <path> written <utc>, TTL <h>)` and the roster carries `measured_at`
  plus `vehicle_cache` (`path`, `ttl_hours`, `heads`, `reused`, `read`, `written_at`).
- **Wiring.** `make audit-ticks` passes `--vehicle-cache "$(AUDIT_OUT)/vehicle-cache.json"`;
  `audit()` takes `vehicle_cache` and `cache_ttl_hours`, and `main()` exposes both flags.
- **Tests** (`tests/test_audit_acceptance_ticks.py`, 23 passing): the second run answers an
  unchanged head from the cache with no `check_runs` fixture at all (proving no re-query); a
  moved head is measured fresh; an expired record is re-measured; a null-check record is never
  reused; the cache file carries schema, date and no leftover `.tmp`.

## Decisions

- The cache lives in the scratch `audit-out/` (gitignored), not in the repo: it is a measurement
  artifact whose content changes every run, and committing it would churn the tree and drift out
  of sync with GitHub.
- TTL rather than a "did the check set change?" probe: GitHub has no cheap way to ask whether a
  head's check set moved, so the key is the head sha plus the closing PR, and time bounds trust.
- Reuse never overrides a red: only a recorded, non-null check set can be reused.

## Status

Implemented on `feat/vehicle-head-cache`, OpenSpec change `vehicle-head-cache` validated, unit
battery green. PR: see the linked PR for issue #5912.
