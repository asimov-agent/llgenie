## Why

`docs/ARCHITECTURE.md` describes the fleet in prose and `docs/BOT-FLEET.md` describes how the lanes
cooperate, but the two documents are not checked against anything and neither is an SOP: there is no
single document a lane can read to know, in order, what happens to a work item from issue to merge.
Measured at `origin/main` `a5cf9d606`: 39 workflow files, only 3 of them name a Hermes profile;
`docs/ARCHITECTURE.md:1263-1268` ("How a change flows (collaboration edges)") is six lines of prose
naming twelve lanes with no target, no test and no workflow behind it; `grep -ril 'sop' docs
agent-wiki` returns nothing. A lane that does not know its handoff has no gate to fail.

Issue https://github.com/asimov-agent/llgenie/issues/6212 is the lane of umbrella
https://github.com/asimov-agent/llgenie/issues/6218 that owns the document.

## What Changes

- `docs/FLEET-SOP.md` becomes the standard operating procedure: the pipeline for one work item in
  order, the thirteen lanes with their entry point, artifact, never-do list and reporting line, the
  handoff contract (artifact plus gate per handoff), escalation, and the pacing rule.
- Every other fleet document points at it: `docs/ARCHITECTURE.md` (the layout row and the
  collaboration-edges section), `README.md`, `docs/BOTS.md`, `docs/BOT-FLEET.md`, `AGENTS.md`.
- `scripts/fleet_sop.py` reads the SOP and cross-checks it against the tree: a manifest profile with
  no lane row, a `make <target>` the Makefile does not define, a doc link that resolves to no file,
  or a reference document that does not link the SOP is a finding.
- `make fleet-sop-report` prints the census and exits 0 whatever the debt; `make check-fleet-sop`
  fails RED on any finding and joins `make ci-unit` after `make check-fleet-roster`.
- `tests/test_fleet_sop.py` proves the gate both ways on a fixture corpus.

## Impact

- Scope: the fleet-collaboration SOP.
- Affected: `docs/FLEET-SOP.md` (new), `docs/ARCHITECTURE.md`, `README.md`, `docs/BOTS.md`,
  `docs/BOT-FLEET.md`, `AGENTS.md`, `mk/gates.mk`, `scripts/ci_unit.py`, `scripts/issue_bot_gates.py`,
  `tests/test_ci_unit_stage.py`, `scripts/fleet_sop.py`, `tests/test_fleet_sop.py`.
