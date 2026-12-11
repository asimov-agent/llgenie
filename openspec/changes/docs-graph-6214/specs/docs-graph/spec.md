## ADDED Requirements

### Requirement: The reference documents are reachable from the architecture map

Every markdown document under `docs/` (except the `docs/changes.d/` index fragments) SHALL be
reachable from `docs/ARCHITECTURE.md` by following markdown links, and every markdown link inside
such a document SHALL resolve to a file the repository has. `make check-docs-links` is the gate
that says so, and `make docs-links-report` prints the graph it reads.

#### Scenario: A document the map never links to

- **Given** a `docs/` tree containing a document that no link from `docs/ARCHITECTURE.md` reaches
- **When** `make check-docs-links` runs
- **Then** the gate names that document as unreachable from the map
- **And** it exits 1

#### Scenario: A link inside a document points at a file that is gone

- **Given** a document whose markdown link resolves to no path in the repository
- **When** `make check-docs-links` runs
- **Then** the gate names the document, the link text and the target path
- **And** it exits 1

#### Scenario: The repository's own docs pass the gate

- **Given** the committed `docs/` tree of this repository
- **When** `make check-docs-links` runs
- **Then** the gate prints `[docs-graph] OK - <n> document(s) reachable from docs/ARCHITECTURE.md, no broken link`
- **And** it exits 0

#### Scenario: The report prints the graph and never blocks

- **Given** any `docs/` tree
- **When** `make docs-links-report` runs
- **Then** it prints one line per document with its inbound and outbound link counts and lists every
  document unreachable from the root
- **And** it exits 0

### Requirement: The architecture map names every document as a link

The `docs/ARCHITECTURE.md` layout row SHALL link each reference document rather than name it in
backticks, and each reference document SHALL carry a link back to `docs/ARCHITECTURE.md`, so
`docs/BOT-FLEET.md` has at least two inbound links and no document is reachable only by accident.

#### Scenario: The fleet page is findable from the map

- **Given** `docs/ARCHITECTURE.md`
- **When** its `## Repository layout` `docs/` row is read
- **Then** `docs/BOT-FLEET.md`, `docs/TESTING.md` and `docs/VISION.md` appear as markdown links
- **And** `make docs-links-report` reports `docs/BOT-FLEET.md` with at least two inbound links
