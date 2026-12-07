## ADDED Requirements

### Requirement: Every fleet lane has a compiled entity page in the wiki

The wiki SHALL contain exactly one entity page per profile named in `agents/manifest.json`, at
`agent-wiki/entities/<profile>.md`, rendered from the tree by `make wiki-entity-build`.

#### Scenario: A manifest lane is missing its page

- **Given** a tree whose `agents/manifest.json` names a profile and whose `agent-wiki/entities/`
  directory carries no page for it
- **When** `make check-wiki-entities` runs
- **Then** the gate exits 1 and names the missing lane

#### Scenario: An entity page exists for every lane

- **Given** a tree where every manifest profile has a page rendered by `make wiki-entity-build`
- **When** `make check-wiki-entities` runs
- **Then** the gate exits 0 and the report prints one row per lane

### Requirement: An entity page states its rules, targets, handoffs and sources

Each entity page SHALL carry an H1 naming the lane, at least two `[[wikilink]]` references to other
lanes, and a `## Sources` section citing at least two wiki notes that mention the lane.

#### Scenario: A hand-written page is too thin

- **Given** an entity page whose `## Sources` section names no note
- **When** `make check-wiki-entities` runs
- **Then** the gate exits 1 with an `entity-thin` finding naming that page

#### Scenario: A wikilink points at a lane that does not exist

- **Given** an entity page containing `[[llgenie-ghost-lane]]`
- **When** `make check-wiki-entities` runs
- **Then** the gate exits 1 with a `dangling-wikilink` finding

### Requirement: The entity pages are generated, never hand-edited

`make check-wiki-entities` SHALL compare every committed entity page with the render of the tree and
fail RED on any difference.

#### Scenario: Someone edits a generated page

- **Given** a committed entity page whose text differs from the render
- **When** `make check-wiki-entities` runs
- **Then** the gate exits 1 with an `entity-stale` finding

### Requirement: The lane is driven through the Makefile and the battery

`wiki-entity-build`, `wiki-entity-report` and `check-wiki-entities` SHALL be declared in
`mk/gates.mk`, and `make check-wiki-entities` SHALL run in the `ci-unit` sequence; the report target
always exits 0 and the check target fails RED.

#### Scenario: A new target is not wired into CI

- **Given** a `check-wiki-entities` target that `scripts/ci_unit.py` does not invoke
- **When** `make check-wiring` runs
- **Then** the wiring guard reports the script as unreachable from any CI target

### Requirement: The architecture reference points at the compiled pages

`docs/ARCHITECTURE.md`'s fleet roster SHALL name the entity page of every lane it lists.

#### Scenario: The roster names a lane with no page pointer

- **Given** a roster row for a lane whose entity page is not referenced in the subsection
- **When** `make check-fleet-entity-pages` runs
- **Then** the gate exits 1 naming the lane

### Requirement: The owning profile's SOUL names the entity targets it runs

The documentation lane's `SOUL.md` shall name `make wiki-entity-build`, `make check-wiki-entities`,
`make check-fleet-entity-pages` and `make wiki-entity-report`, so the instruction set a reviewer reads
in the repository is the instruction set the lane runs.

#### Scenario: the live profile and the tree agree byte for byte

- **Given** `agents/llgenie-documentation-maintainer/` carries the entity-page behaviour
- **When** `make sync-agent-profile PROFILE=llgenie-documentation-maintainer CHECK=1` runs
- **Then** it exits 0 reporting every file matches byte for byte

