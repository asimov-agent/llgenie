# The fleet ownership map is derived from the tree (issue #6213)

Verified against `origin/main` `1d48a5b54c053dd77eb066dafea2abd4cfcddd90` on 2026-12-06.

## What was measured

- `docs/ARCHITECTURE.md` names twelve lanes in six lines of prose with no target, script or workflow
  behind any of them.
- Of 39 workflow files, only three name a Hermes profile at all, and none of them dispatch one: the
  agent legs run through `./.github/actions/agent-leg` with a phase, not a profile.
- The `docs/FLEET-SOP.md` Handoffs table names lanes in prose ("planner", "business analyst / product
  manager"), so no machine can read an edge from it.
- `agents/manifest.json` lists 13 lanes; the business-analyst lane names no `make` target in its
  instructions, so it had no way into the map at all.

## What was built

`scripts/fleet_map.py` derives, per lane: entry points (the `make` targets its `SOUL.md` or `SKILL.md`
names, intersected with the `make -qp` roster via `scripts/targets_coverage.makefile_targets`), the
`## CI:` gates among them, the scripts it produces, the workflows naming it, the workflows dispatching
it (`hermes -p <p>`, `PROFILE=<p>`, `profile: <p>`), and the lanes it hands work to.

`make fleet-map-report` prints the census and exits 0 whatever it finds. `make check-fleet-map` exits 1
on four findings: a manifest lane owning no defined target, a fleet document citing a target the
Makefile does not define, a workflow dispatching a profile absent from the manifest, or a
`docs/FLEET-SOP.md` lane row whose Entry point column no longer matches the map. `make fleet-map-table`
is the repair: it rewrites that column from the derived map, first four entry points then `(+N more)`,
leaving the prose columns alone.

## Verified

- Report on the real tree: 13 lane blocks, each with at least one entry point, 8 handoff edges.
- `make check-fleet-map` exits 0 on the real tree; `tests/test_fleet_map.py` injects each finding into a
  fixture tree and asserts exit 1, and asserts the sync writes only the Entry point column (10 cases).
- A comment naming a host clock is not a dispatch: `fleet-sync-runner.yml` mentions
  `llgenie-fleet-sync-tick` in its header and is not counted as a dispatch leg.

## Decisions

- `make -qp` is the roster of record, never a line regex over the Makefile, so a target defined in an
  included `mk/*.mk` counts.
- Backticks are required in a `make <target>` citation: "make the fix" is prose and `make -n ci-unit`
  names a flag, not a gate.
- The business-analyst lane's entry points are the gates its artifact is checked by (`make
  check-issue-bodies`, `make issue-bodies-report`, `make check-agent-skills`) — recorded in its skill,
  not assumed.

Related: [the fleet SOP gate](2026-12-06-fleet-sop-6212.md), [the wiki page contract](2026-12-06-wiki-schema-contract-6193.md).
