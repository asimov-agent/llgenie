# Fleet ownership map

## ADDED Requirements

### Requirement: The fleet ownership map is derived from the tree

The repository SHALL derive, for every lane in `agents/manifest.json`, its make entry points, the CI
gates it owns, the scripts it produces, the workflows naming it, the workflows dispatching it, and the
lanes it hands work to, from the committed tree only. The derivation SHALL use `make -qp` as the target
roster, never a line regex over the Makefile.

#### Scenario: A lane's entry points are the targets its instructions name that the Makefile defines

Given a lane whose `SOUL.md` cites `make check-docs` and `make nonexistent-gate`
When the map is derived
Then the lane's entry points contain `check-docs` and not `nonexistent-gate`

#### Scenario: CI has no live profiles to read

Given a checkout with no `~/.hermes/profiles` directory
When the map is derived
Then every lane still has its entry points, because the source is the tree

### Requirement: The report prints and never blocks a merge

`make fleet-map-report` SHALL print the derived map and exit 0 whatever it finds.

#### Scenario: A lane with no entry point is reported, not failed

Given a tree in which a manifest lane names no defined make target
When `make fleet-map-report` runs
Then the lane is printed with no entry points and the exit code is 0

### Requirement: The check reddens when the map disagrees with the tree

`make check-fleet-map` SHALL exit 1 naming each disagreement: a manifest lane with no entry point, a
`make` target cited in a fleet document that `make -qp` does not define, or a workflow dispatching a
profile absent from the manifest.

#### Scenario: A fleet document asserts a gate that does not exist

Given `docs/FLEET-SOP.md` cites `make check-fleet-map` while the Makefile defines no such target
When `make check-fleet-map` runs
Then the run exits 1 with a `target-not-defined` finding naming the document and the target

#### Scenario: A workflow dispatches a lane nobody manifestly owns

Given a workflow containing `hermes -p llgenie-ghost-lane` and no such entry in `agents/manifest.json`
When `make check-fleet-map` runs
Then the run exits 1 with an `unknown-profile` finding naming the workflow

#### Scenario: A prose mention is not a dispatch

Given a workflow whose only mention of `llgenie-fleet-sync-tick` is a comment
When the dispatch legs are derived
Then that workflow is not a dispatch leg, and the check does not fail on it

### Requirement: The SOP lane table is generated from the derived map

`make fleet-map-table` SHALL rewrite the Entry point column of `docs/FLEET-SOP.md`'s lane table from
the derived map, showing at most four entry points per lane and collapsing the rest, and
`make check-fleet-map` SHALL exit 1 when that column no longer matches the map. The other columns of
the table SHALL be left untouched.

#### Scenario: A hand-written column is named as drift

Given `docs/FLEET-SOP.md` gives `llgenie-planner` the entry points `make loop` and `make openspec-new`
while the planner's own instructions name neither
When `make check-fleet-map` runs
Then the run exits 1 with an `entry-point-drift` finding naming the document and the lane

#### Scenario: Regenerating the table leaves the prose columns intact

Given a lane row `| \`llgenie-planner\` | \`make loop\` | a plan |`
When `make fleet-map-table` runs
Then the row reads `| \`llgenie-planner\` | \`make check-docs\`, \`make lint\` | a plan |` and the
artifact column is unchanged
