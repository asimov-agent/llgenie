# 2026-11-30 — fleet sync fallback reads the canonical remote (issue #3452)

## What was verified

- `scripts/fleet_sync_tick.py::canonical_remote()` (lines 94-111) already resolves the remote whose URL contains `asimov-agent/llgenie`, so a fork named `origin` is not mistaken for canonical. The host-script fallback in `script_bytes()` used a hard-coded `git fetch origin` and a literal `origin/<branch>` ref; it now fetches through `canonical_remote(clone)` and reads `f"{remote}/{branch}"`. `refresh()` and the no-`--force` / dirty-working-tree rules are unchanged.
- `tests/test_fleet_sync_tick.py::test_fallback_fetches_canonical_bytes_when_origin_is_a_fork` is hermetic: a canonical repo at `.../asimov-agent/llgenie` and a fork at `.../andyholst/llgenie` both carry `ci/fleet-sync-tick` with different bytes, and a clone whose `origin` is the fork and whose `upstream` is canonical has no script on `main`. The installed bytes are the canonical blob and the source label names `upstream/ci/fleet-sync-tick`. The assertion is on bytes (behaviour), with the label checked as a substring.
- Negative control at `483b38d29`: with the hard-coded `git fetch origin` restored, that test fails with `canonical=b"print('CANONICAL')\n" fork=b"print('FORK')\n" installed=b"print('FORK')\n" line=SCRIPT-SYNCED origin/ci/fleet-sync-tick ...`; with the fix, all 8 tests in the module pass. The old spelling in the script docstring and the versioned planner prompt was updated in the same change.
- The existing `origin/ci/fleet-sync-tick` label assertion stays unchanged: in that fixture `origin` IS the canonical remote, so the resolved label is identical. No gate was edited to accommodate the fix.

## Decision

The fallback's source is whichever remote `canonical_remote()` resolves, never a literal remote name. The canonical remote is identified by URL (`asimov-agent/llgenie`), so the same code works on a host that names it `origin` and on one that names it `upstream`. Installed host automation can therefore only come from code reviewed in the canonical repository.
