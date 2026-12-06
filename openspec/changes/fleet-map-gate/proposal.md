# fleet-map-gate

## Why

The fleet has 13 lanes in `agents/manifest.json`, and every claim about who owns what — which lane
runs which `make` gate, which script it produces, which workflow dispatches it, which lane it hands
work to — lives in prose in `docs/FLEET-SOP.md` and `docs/ARCHITECTURE.md`. Nothing checks that prose
against the tree. Measured at `origin/main` `1d48a5b54`: `docs/ARCHITECTURE.md` names 12 lanes in six
lines of prose with no links; 39 workflow files, only 3 of which name a Hermes profile at all; and the
SOP's Handoffs table names lanes in prose ("planner", "business analyst / product manager") so no
machine can read an edge. Ownership that is asserted but not derived drifts: a lane can be declared to
run a gate that does not exist, or a workflow can dispatch a profile nobody manifestly owns.

## What changes

- `scripts/fleet_map.py` derives the ownership map from the tree alone: lanes from
  `agents/manifest.json`, entry points from the `make` targets named in each lane's `SOUL.md` or skill
  intersected with the `make -qp` roster (via `scripts/targets_coverage.makefile_targets`), gates from
  the `## CI:` declarations in `mk/gates.mk`, CI legs from the workflow files, dispatch legs from the
  `hermes -p <profile>` / `PROFILE=<profile>` / `profile: <profile>` call sites, and handoff edges from
  the SOP's Handoffs table, with prose lane names resolved against the manifest.
- `make fleet-map-report` prints the map and exits 0 whatever it finds; `make check-fleet-map` exits 1
  when a manifest lane owns no defined target, a fleet document cites a `make` target the Makefile does
  not define, or a workflow dispatches a profile absent from the manifest.
- Both are wired into `scripts/ci_unit.py` and `make lane-preflight`, classified in
  `scripts/issue_bot_gates.py`, layered in `scripts/package-layers.json`, and documented in `docs/BOTS.md`.
- `agents/llgenie-business-analyst/skills/llgenie-business-analyst/SKILL.md` gains the entry points the
  lane actually runs (`make check-issue-bodies`, `make issue-bodies-report`, `make check-agent-skills`)
  so the map does not report a lane with no way in.

## Out of scope

- Reconciling the SOP with `docs/BOT-FLEET.md` (issue #6214) and making every entity page link the map
  (issue #6216) — separate lanes, separate deliveries.
