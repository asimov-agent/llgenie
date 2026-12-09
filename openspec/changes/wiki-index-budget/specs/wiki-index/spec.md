## ADDED Requirements

### Requirement: The wiki entry point is a topic map inside a declared budget

`agent-wiki/index.md` SHALL be a topic map — one line per topic with its page count and a link to the
slice that carries that topic's pages — and it SHALL stay inside the declared budget
`MAP_MAX_LINES = 80` lines and `MAP_MAX_BYTES = 10_000` bytes. `make check-wiki-index` SHALL fail RED
when it does not.

#### Scenario: A lane opens the entry point and orients in one screenful

- **Given** the corpus holds 1,257 active records across 13 topics
- **When** `agent-wiki/index.md` is read
- **Then** it names each topic with its count and a link to `_meta/<topic-slug>.md`
- **And** it carries no flat page list of the corpus

#### Scenario: The map outgrows its budget

- **Given** a rendered map of 81 lines (or 10,001 bytes)
- **When** `make -s check-wiki-index` runs
- **Then** it exits 1 with an `index-budget` finding naming the file, the measured size and the limit

### Requirement: Each topic's pages live in a derived, bounded slice

The page list for every topic SHALL live in `agent-wiki/_meta/<topic-slug>.md`, written only by
`make wiki-index-build`, and each slice SHALL stay inside `SLICE_MAX_LINES = 700` lines and
`SLICE_MAX_BYTES = 60_000` bytes.

#### Scenario: A slice is missing or stale

- **Given** a topic whose pages changed but whose `_meta` slice was not re-rendered
- **When** `make -s check-wiki-index` runs
- **Then** it exits 1 naming the slice as `slice-stale` (or `slice-missing`)

#### Scenario: A slice breaches its budget

- **Given** a topic whose slice measures 60,001 bytes
- **When** `make -s check-wiki-index` runs
- **Then** it exits 1 with a `slice-budget` finding naming the slice and both numbers

#### Scenario: Every page is reachable from the map

- **Given** the corpus, its entity pages and its archive
- **When** the gate collects the links in the map and in every slice
- **Then** every page on disk is named exactly once and no link points at a file that does not exist

### Requirement: The slice directory is a derived artifact, not a work record

`agent-wiki/_meta/` pages SHALL be excluded by `make check-wiki-schema` from the record contract
(title, issue reference), because they are rendered by `make wiki-index-build` and not authored by a
lane.

#### Scenario: A generated slice does not red the contract gate

- **Given** `agent-wiki/_meta/engines-and-inference-servers.md` with no issue reference
- **When** `make -s check-wiki-schema` runs
- **Then** it reports no violation for that file
