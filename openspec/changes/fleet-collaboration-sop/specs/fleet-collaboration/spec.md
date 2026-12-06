## ADDED Requirements

### Requirement: The fleet has a standard operating procedure document

The repository SHALL carry `docs/FLEET-SOP.md` as the canonical description of how the llgenie lanes
work together, with the sections `The pipeline for one work item`, `The lanes`, `Handoffs`,
`Escalation`, `Where each rule is enforced` and `Pacing` in that order, and a `Measured <date>
against <sha>` line naming the commit its counts come from.

#### Scenario: the SOP is present and shaped

- **Given** a tree containing `docs/FLEET-SOP.md` with the six sections in order.
- **When** `make check-fleet-sop` runs.
- **Then** the gate exits 0 and names no finding.

#### Scenario: a section is missing

- **Given** a SOP whose `Handoffs` section has been deleted.
- **When** `make check-fleet-sop` runs.
- **Then** the gate exits 1 and names the missing section.

### Requirement: every lane has a row in the SOP

Every profile named in `agents/manifest.json` SHALL appear as a lane row in the SOP's lanes table,
with an entry point, an artifact it lands, a never-do list and a reporting line.

#### Scenario: a manifest profile has no lane row

- **Given** a manifest with a profile that the SOP's lanes table does not name.
- **When** `make check-fleet-sop` runs.
- **Then** the gate exits 1 and names that profile.

### Requirement: every target the SOP names exists

Every `make <target>` the SOP names SHALL be a target the Makefile actually defines, and every
document the SOP links SHALL resolve to a file in the tree.

#### Scenario: the SOP cites a target the tree does not define

- **Given** a SOP row whose entry point is `make not-a-real-target`.
- **When** `make check-fleet-sop` runs.
- **Then** the gate exits 1 and names the target and the row.

#### Scenario: the report never blocks

- **Given** a SOP carrying a finding.
- **When** `make fleet-sop-report` runs.
- **Then** it prints the census and exits 0.

### Requirement: the SOP is reachable from the reference documents

`docs/ARCHITECTURE.md` and `README.md` SHALL each link `docs/FLEET-SOP.md`, and
`docs/ARCHITECTURE.md`'s collaboration-edges section SHALL point to it as the canonical procedure.

#### Scenario: a reference document stops linking the SOP

- **Given** a `docs/ARCHITECTURE.md` with no link to `docs/FLEET-SOP.md`.
- **When** `make check-fleet-sop` runs.
- **Then** the gate exits 1 and names the document that lost the link.
