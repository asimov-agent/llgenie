# Spec Delta: wiki-graph-gate

## ADDED Requirements

### Requirement: The agent-wiki notes shall be addressable as a graph

`scripts/wiki_graph.py` SHALL treat every `agent-wiki/*.md` note as a node and every
`[[wikilink]]` in its prose (or every `related:` entry in its frontmatter) as an edge, resolving
a link target by note stem or by the note's H1 title. A link written inside a code span or a
fenced block SHALL NOT count as an edge. `make wiki-graph-report` SHALL print the census of that
graph (issue #6186).

#### Scenario: a linked note and an unlinked note are counted separately

- **Given** three notes where two link to each other and one links to nothing
- **When** `make wiki-graph-report` runs
- **Then** the census reports 3 nodes, 2 edges, 1 orphan and 1 connected component
- **Test:** `test_every_wikilink_is_an_edge_and_a_note_without_one_is_an_orphan`

#### Scenario: a link naming a note's heading resolves to that note

- **Given** a note titled "Lane A" and another note containing `[[Lane A|the first lane]]`
- **When** the graph is built
- **Then** an edge from the second note to the first exists and no dangling link is recorded
- **Test:** `test_a_note_resolves_by_stem_and_by_title`

#### Scenario: a wikilink inside code is an example, not an edge

- **Given** a note that writes `[[some-note]]` inside a code span and a fenced block
- **When** the graph is built
- **Then** no dangling link is recorded and the note is counted as an orphan
- **Test:** `test_a_link_inside_code_is_an_example_not_an_edge`

### Requirement: A wikilink with no referent shall fail the gate

`make check-wiki-graph` SHALL report a finding for every `[[link]]` that resolves to no note,
and for a note that links to itself (issue #6186).

#### Scenario: a link to a note that does not exist

- **Given** a note containing `[[2026-12-31-nonexistent]]`
- **When** `make check-wiki-graph` runs
- **Then** the findings name that note and that unresolved target
- **Test:** `test_a_link_to_a_note_that_does_not_exist_is_a_finding`

#### Scenario: a note linking to itself

- **Given** a note containing a wikilink to its own stem
- **When** `make check-wiki-graph` runs
- **Then** a self-link finding is reported
- **Test:** `test_a_note_that_links_to_itself_is_a_finding`

### Requirement: Frontmatter shall follow the node schema

Where a note carries YAML frontmatter, `make check-wiki-graph` SHALL refuse a key outside the
schema, a `type` outside `entity|concept|source|synthesis|decision|incident|tooling`, a
`status` outside `draft|reviewed|stale`, or a `last-reviewed` value that is not `YYYY-MM-DD`
(issue #6186).

#### Scenario: off-schema frontmatter is named

- **Given** a note with `type: widget`, `status: maybe`, `last-reviewed: 06/12/2026` and a key
  `mystery`
- **When** `make check-wiki-graph` runs
- **Then** each of those four fields is named in the findings
- **Test:** `test_off_schema_frontmatter_is_a_finding`

#### Scenario: schema-conforming frontmatter passes

- **Given** a note whose frontmatter declares `type: decision`, `status: reviewed` and
  `last-reviewed: 2026-12-06` with a `related` entry resolving to an existing note
- **When** the graph artifact is written and the gate re-run
- **Then** the gate exits 0
- **Test:** `test_frontmatter_related_entries_are_edges_too`

### Requirement: The graph shall only get more connected

`make wiki-graph` SHALL record the orphan count and edge count in
`data/wiki-graph-baseline.json`, and `make check-wiki-graph` SHALL fail when the tree's orphan
count exceeds the recorded baseline or its edge count falls below it (issue #6186).

#### Scenario: a new island is a finding

- **Given** a baseline recording 1 orphan
- **And** a tree with two unlinked notes
- **When** `make check-wiki-graph` runs
- **Then** the findings name the orphan growth
- **Test:** `test_the_orphan_ratchet_is_shrink_only`

#### Scenario: retiring an orphan is allowed

- **Given** a baseline recording 2 orphans
- **And** a tree where one of those notes now links to another note
- **When** `make check-wiki-graph` runs
- **Then** no orphan-growth finding is reported
- **Test:** `test_the_orphan_ratchet_is_shrink_only`

#### Scenario: a removed link is a finding

- **Given** a committed graph recording 2 edges
- **And** a tree whose notes now carry 1 edge
- **When** `make check-wiki-graph` runs
- **Then** the findings name the lost edge
- **Test:** `test_removing_a_link_is_a_finding`

### Requirement: The committed graph artifact shall match the tree

`make check-wiki-graph` SHALL fail when `data/wiki-graph.json` is absent, or when its node or
edge count no longer matches the notes in the tree (issue #6186).

#### Scenario: a stale artifact is named

- **Given** a committed graph recording a node count the tree no longer has
- **When** `make check-wiki-graph` runs
- **Then** the finding names both the recorded count and the measured count
- **Test:** `test_a_stale_committed_graph_is_a_finding`

#### Scenario: writing the artifact leaves the gate green

- **Given** a corpus of notes
- **When** `make wiki-graph` writes the artifact and baseline and the gate re-runs
- **Then** the gate exits 0 with a graph the tree reproduces
- **Test:** `test_write_leaves_an_artifact_the_gate_accepts`

### Requirement: The graph gate shall run in the unit battery

`make ci-unit` SHALL run `make check-wiki-graph` beside `make check-docs`, and the report numbers
SHALL be derived from the tree rather than asserted (issue #6186).

#### Scenario: the census is measured, not claimed

- **Given** the repository's own `agent-wiki/` tree
- **When** the graph is built and its report printed
- **Then** the node count equals the number of note files and linked nodes plus orphans equals
  the node count
- **Test:** `test_the_real_repo_corpus_is_measurable_not_fabricated`
