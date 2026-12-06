# Spec Delta: wiki-schema-contract

## ADDED Requirements

### Requirement: Every agent-wiki page shall declare a page type and satisfy its shape

`agent-wiki/SCHEMA.md` SHALL define three page types — record (`agent-wiki/YYYY-MM-DD-<stem>.md`),
entity (`agent-wiki/entities/<name>.md`) and archive (`agent-wiki/_archive/<stem>.md`) — and every
page in the corpus SHALL satisfy the shape of its type: an H1 title, at least one issue or PR
reference, an entity page carrying at least two `[[wikilinks]]` and a `## Sources` section, and an
archive page carrying a `status: superseded` line. `make check-wiki-schema` SHALL report every
violation of that contract.

#### Scenario: a page with no title is named

- **Given** a wiki corpus containing a note whose first line is prose rather than an `# ` heading
- **When** `make check-wiki-schema` runs
- **Then** the finding `no-title` is reported with that page's path

#### Scenario: an entity page with one link is named

- **Given** an entity page under `agent-wiki/entities/` carrying a single `[[wikilink]]`
- **When** `make check-wiki-schema` runs
- **Then** the finding `entity-thin` is reported for that page

#### Scenario: an archive page without a status is named

- **Given** a page under `agent-wiki/_archive/` with no `status: superseded` line
- **When** `make check-wiki-schema` runs
- **Then** the finding `archive-status` is reported for that page

#### Scenario: a page with no issue reference is named

- **Given** a wiki page that cites no `#<number>`
- **When** `make check-wiki-schema` runs
- **Then** the finding `no-ref` is reported for that page

### Requirement: The schema gate shall grandfather existing debt and fail only on new violations

`data/wiki-schema-baseline.json` SHALL record the violations present when the contract lands.
`make check-wiki-schema` SHALL exit 0 while every finding it sees is already in that baseline, and
SHALL exit 1 naming the path and rule of any finding the baseline does not record. `make
wiki-schema-baseline` SHALL rewrite the baseline from the current census.

#### Scenario: a grandfathered page does not redden the gate

- **Given** a page violating `no-title` whose path and rule are in the baseline
- **When** `make check-wiki-schema` runs
- **Then** the gate exits 0 and reports the page as grandfathered debt

#### Scenario: a newly added violation reddens the gate

- **Given** the same corpus plus one new page with no title
- **When** `make check-wiki-schema` runs
- **Then** the gate exits 1 and names that page and the `no-title` rule

#### Scenario: the baseline only shrinks

- **Given** a baseline that records two `no-title` findings
- **And** a corpus in which one of those pages now has a title
- **When** `make wiki-schema-baseline` re-records the census
- **Then** the recorded set contains exactly the one remaining finding

### Requirement: Wiki maintenance shall run through Makefile targets owned by one profile

`make wiki-maintain` SHALL run the maintenance stages in a fixed order — schema, index coherence,
link density, duplicate stems, archive, staleness — printing one verdict line per stage, and SHALL
exit non-zero when a gated stage is red. `make wiki-schema-report` SHALL print the census and exit
0. `make check-wiki-schema` SHALL run in the `ci-unit` sequence, and a new script implementing the
contract SHALL be wired to a target CI runs.

#### Scenario: the report exits green whatever the debt is

- **Given** a corpus carrying grandfathered violations
- **When** `make wiki-schema-report` runs
- **Then** the census prints per rule and the target exits 0

#### Scenario: the maintenance runner fails closed

- **Given** a corpus with a new `no-title` page outside the baseline
- **When** `make wiki-maintain` runs
- **Then** the schema stage prints `FAIL` and the target exits non-zero

#### Scenario: a stage with no data reports zero rather than guessing

- **Given** a corpus with no `agent-wiki/_archive/` directory
- **When** `make wiki-maintain` runs
- **Then** the archive stage prints `0 archived page(s)` and does not fail
