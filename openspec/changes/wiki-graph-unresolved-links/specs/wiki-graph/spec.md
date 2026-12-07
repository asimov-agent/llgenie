## ADDED Requirements

### Requirement: A note's link is resolved against the whole repo tree

The wiki graph SHALL treat every link inside a note - a `[[target]]` wikilink or a markdown `[text](target)` - as a link, and SHALL resolve its target against the whole repository tree rather than only the `agent-wiki/` notes. A target that is a note becomes an edge between notes; a target that exists as any other file becomes a recorded file reference; a target that exists nowhere is a finding that reddens `make check-wiki-graph`. A target written vault-relatively is the same note.

#### Scenario: A link to a workflow file is a reference, not a dangling link

- **Given** a note containing `[registry-sync](.github/workflows/registry-sync.yml)` and that workflow file exists in the tree
- **When** `make wiki-graph-report` builds the graph
- **Then** the link appears as a file reference and `dangling` stays empty, and `make check-wiki-graph` exits 0

#### Scenario: A link to a page that does not exist reddens the gate

- **Given** a note containing `[the contract](2026-12-06-wiki-schema-contract.md)` and no such file anywhere in the tree
- **When** `make check-wiki-graph` runs
- **Then** it exits 1 naming the note and the unresolved target

#### Scenario: A vault-relative path resolves to the same note

- **Given** a note linking `[other](agent-wiki/2026-11-07-other.md)` and the note `agent-wiki/2026-11-07-other.md` exists
- **When** the graph is built
- **Then** the link is an edge to `2026-11-07-other`, not a file reference and not a dangling link

#### Scenario: An off-site URL is not part of the graph

- **Given** a note containing `[GitHub](https://github.com/asimov-agent/llgenie)`
- **When** the graph is built
- **Then** the URL produces neither an edge, nor a file reference, nor a finding

### Requirement: The committed corpus has no unresolved link

Every link in `agent-wiki/` SHALL resolve against the tree. A link the reader follows must not land on nothing, so the gate and Obsidian report the same set.

#### Scenario: The fleet-map note's contract link points at a real page

- **Given** `agent-wiki/2026-12-06-fleet-map-gate.md`
- **When** its links are resolved
- **Then** every target exists in the tree, including the wiki-page-contract link, which points at `2026-12-06-wiki-schema-contract-6193.md`

### Requirement: The committed graph carries stems, not dated titles

The committed `data/wiki-graph.json` SHALL record each connected note as a stem only. A node title is prose copied out of a dated note, and the artifact is a live file the retired-name gate reads; mirroring titles there turns a corpus the dated-history exemption already allows into a finding the moment the graph is regenerated.

#### Scenario: Regenerating the graph keeps the retired-name gate green

- **Given** a dated note whose title carries prose that a live file may not hold
- **When** `make -s wiki-graph` rewrites `data/wiki-graph.json` and `make check-module-names` runs
- **Then** the gate exits 0 and the artifact names the note by its stem

### Requirement: The graph gate reads the schema contract's page vocabulary

`make check-wiki-graph` SHALL validate a page's `type` and `status` against the sets
`scripts/wiki_schema.py` derives from `agent-wiki/SCHEMA.md`, not against its own literals, and
SHALL reject a declared type that contradicts the kind the page's path makes it. Two gates that
carry separate lists drift, and the drift wedges every lane that writes a contract-conforming
record (issue #6358).

#### Scenario: A contract record passes the graph gate

- **Given** a note `agent-wiki/2026-12-07-lane-a.md` with frontmatter `type: record` and `status: reviewed`
- **When** `make check-wiki-graph` runs
- **Then** it exits 0 and names no finding for that page

#### Scenario: A status outside the contract is still a finding

- **Given** a note whose frontmatter carries `status: open`
- **When** `make check-wiki-graph` runs
- **Then** it exits 1 naming the page and the rejected status

#### Scenario: A declared type that contradicts its own path is a finding

- **Given** a dated record note that declares `type: entity`
- **When** `make check-wiki-graph` runs
- **Then** it exits 1 naming the page and the contradiction between the declared type and the path-derived kind
