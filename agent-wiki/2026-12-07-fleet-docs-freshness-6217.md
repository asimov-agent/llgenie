# Fleet documents carry their measurement, and a gate re-derives it

**Issue:** #6217

The fleet documents asserted counts with nothing checking them: `docs/BOT-FLEET.md` claimed
"Measured 2026-11-30 against `origin/main` `99077b0ff`", `docs/FLEET-SOP.md` asserted a lane count
against a manifest that had since moved, and `docs/ARCHITECTURE.md` had no measurement line at all. A
profile added to `agents/manifest.json` or a workflow deleted from `.github/workflows/` therefore left
prose asserting a number the tree no longer supported, exactly the stale-number defect AGENTS.md
already treats as a defect for issues.

`scripts/fleet_docs_freshness.py` now derives the census from the tree — profiles in
`agents/manifest.json`, `.github/workflows/*.yml` files, `docs/*.md` files, `agent-wiki/entities/*.md`
pages, and the make roster via `make -qp` (the same projection `check-wiring` uses) — and reads each
fleet document's `Measured <date> against <sha>` line plus its `<!-- fleet-measure: ... -->` block.
`make fleet-docs-freshness-report` prints the census and always exits 0;
`make check-fleet-docs-freshness` exits 1 when a fleet document has no measurement line, asserts no
counts, or states a count the tree no longer supports. Both run in `ci-unit` and are classified
`DEFERRED` in the issue-bot gate roster. `scripts/architecture_bot.py`'s brief names the three fleet
documents the gate measures, so the bot refreshes them with the architecture census.

Verified on this tree: `make -s check-fleet-docs-freshness` rc=0 (profiles 13, workflows 39, docs 11,
entity pages 0, make targets 500), `pytest tests/test_fleet_docs_freshness.py -q` rc=0 (6 tests:
matching census, stale count, deleted measurement line, assertion-free doc, report-never-fails,
denominators move with the tree), `make -s check-docs` rc=0, `make -s check-package-layers` rc=0.
