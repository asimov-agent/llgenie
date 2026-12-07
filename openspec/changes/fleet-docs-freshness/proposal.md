## Why

The fleet documents assert numbers with no gate behind them. `docs/BOT-FLEET.md` claims "Measured 2026-11-30 against `origin/main` `99077b0ff…`", `docs/FLEET-SOP.md` asserts a lane count from a manifest that has since moved, and `docs/ARCHITECTURE.md` derives its roster from a pinned sha. Nothing re-measures those claims, so a profile added to `agents/manifest.json` or a workflow deleted from `.github/workflows/` leaves prose asserting a count the tree no longer supports — the same staleness AGENTS.md calls a defect for issues, applied to the standing docs.

## What Changes

- Every fleet document (`docs/ARCHITECTURE.md`, `docs/BOT-FLEET.md`, `docs/FLEET-SOP.md`, `docs/BOTS.md`) carries a `Measured <date> against <sha>` line plus the counts it asserts.
- `make fleet-docs-freshness-report` re-derives each asserted count from the current tree and prints match/mismatch, always exiting 0.
- `make check-fleet-docs-freshness` exits 1 when a fleet doc has no measurement line, or when an asserted count no longer matches the tree.
- The architecture bot's prompt names the fleet documents it refreshes, so the numbers move with the tree in the same pass.
- Both new targets are wired into `ci-unit` and classified in the issue-bot gate roster.

## Impact

- Affected specs: `fleet-documentation` (new capability `fleet-doc-freshness`).
- Affected files: `scripts/fleet_docs_freshness.py` (new), `mk/gates.mk`, `scripts/ci_unit.py`, `scripts/issue_bot_gates.py`, `tests/test_fleet_docs_freshness.py` (new), the four fleet docs, `scripts/architecture_bot.py`, `agents/llgenie-architect/SOUL.md` and its skill.
