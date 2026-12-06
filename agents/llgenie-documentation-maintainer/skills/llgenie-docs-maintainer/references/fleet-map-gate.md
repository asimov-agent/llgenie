# The fleet ownership map (issue #6213)

Two targets, one contract: a report that always prints, a check that always means something.

| Target | What it does |
|---|---|
| `make fleet-map-report` | prints, per lane: entry points, the `## CI:` gates it owns, the scripts it produces, the workflows naming it, the workflows dispatching it, and the lanes it hands work to. Exits 0 whatever it finds. |
| `make fleet-map-table` | rewrites the Entry point column of `docs/FLEET-SOP.md`'s lane table from the derived map (first four entry points, the rest collapsed into `(+N more)`). Only that column is touched. |
| `make check-fleet-map` | exits 1 naming: a manifest lane owning no defined make target, a fleet document citing a `make` target `make -qp` does not define, a workflow dispatching a profile absent from `agents/manifest.json`, or a SOP Entry point cell that no longer matches the map. |

## How the map is derived

- **Lanes**: `agents/manifest.json`.
- **Entry points**: every backticked `` `make <target>` `` in the lane's `SOUL.md` or `SKILL.md`,
  intersected with `scripts/targets_coverage.makefile_targets(root)` (`make -qp`, with a text fallback).
  A citation whose target is not in the roster is not an entry point.
- **Gates**: entry points that `mk/gates.mk` declares with a `## CI:` help line.
- **CI legs**: any workflow file naming the lane's profile.
- **Dispatch legs**: only the call sites that actually run it — `hermes -p <profile>`,
  `PROFILE=<profile>`, `profile: <profile>`. A header comment naming a host clock is a mention, not a
  dispatch, and the gate must not treat it as one.
- **Handoffs**: the `docs/FLEET-SOP.md` Handoffs table. Lane names there are prose, so each cell is
  resolved against the manifest by short name, spaced spelling, or a known alias.

## When the gate reddens

1. `no-entry-point` — a lane in the manifest with nothing to run. Fix by naming the gates its artifact
   is checked by in its own skill (the business-analyst lane's entry points are `check-issue-bodies`,
   `issue-bodies-report` and `check-agent-skills`).
2. `target-not-defined` — a fleet document asserts a gate the Makefile never defines. Either define the
   target or remove the claim; the document cannot be more real than the Makefile.
3. `unknown-profile` — a workflow dispatches a lane nobody manifestly owns. Add it to the manifest or
   stop dispatching it.

The gate is DEFERRED in `scripts/issue_bot_gates.py` (issue #475): it moves when a lane, target or
workflow moves, which ci-unit re-reads on the same PR.
