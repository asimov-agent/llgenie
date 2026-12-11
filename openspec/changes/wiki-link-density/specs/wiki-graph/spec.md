# Spec: wiki link density

## ADDED Requirements

### Requirement: The graph gate measures outbound link density

`make check-wiki-graph` SHALL count, for every page in the vault, the number of outbound links that
resolve to another note, and SHALL treat a page below `MIN_OUTBOUND_LINKS` as sparse. The count of
sparse pages SHALL be a shrink-only ratchet stored in `data/wiki-graph-baseline.json`.

#### Scenario: A new link-less page is a finding

- **Given** a corpus whose recorded baseline carries `sparse_pages: 1`
- **When** a page with no outbound note links is added to `agent-wiki/`
- **Then** `make check-wiki-graph` exits 1 with a `link-density` finding naming that page and the
  recorded floor

#### Scenario: Retiring a sparse page lowers the ratchet

- **Given** a corpus with two sparse pages and a baseline of two
- **When** one of them gains a second outbound link and `make wiki-graph` re-records the baseline
- **Then** `make check-wiki-graph` exits 0 and the baseline states one sparse page

### Requirement: A report target prints the density census

`make wiki-links-report` SHALL print the page count, the floor, the number of pages below the floor,
the unresolved links, and the orphan count against the baseline, and SHALL exit 0 whatever the debt
(a report informs, it does not gate).

#### Scenario: The report names every page below the floor

- **Given** a fixture corpus with one page carrying zero outbound links
- **When** `python3 scripts/wiki_graph.py links-report --root <fixture>` runs
- **Then** the output names that page and exits 0

### Requirement: The graph build records what it measured

`make wiki-graph` SHALL write `sparse_pages` and the floor into `data/wiki-graph-baseline.json` and
SHALL append one dated entry to `agent-wiki/log.md` stating the node, edge, orphan and sparse counts.

#### Scenario: The log carries the census of the run

- **Given** a fixture corpus
- **When** `make wiki-graph` runs against it
- **Then** `agent-wiki/log.md` ends with a dated `wiki-graph:` line naming the node, edge and sparse
  counts written in the same run
