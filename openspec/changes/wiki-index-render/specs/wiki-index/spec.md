# Fleet wiki index and log

## ADDED Requirements

### Requirement: The wiki has a rendered topical index
The corpus MUST expose `agent-wiki/index.md`, rendered from the notes on disk, sectioned by topic,
with one line per active page naming its title and its issue references.

#### Scenario: the index is current
- **Given** the notes in `agent-wiki/` as committed
- **When** `make check-wiki-index` runs
- **Then** it exits 0 and reports every active page listed

#### Scenario: the index is stale
- **Given** a note on disk that `agent-wiki/index.md` does not list
- **When** `make check-wiki-index` runs
- **Then** it exits 1 and names the page

### Requirement: The index is generated, never hand-edited
Only `make wiki-index-build` may write `agent-wiki/index.md`; a byte-identical regeneration MUST be
the definition of "not stale".

#### Scenario: regeneration is deterministic
- **Given** the same tree
- **When** `make wiki-index-build` runs twice
- **Then** the second render is byte-identical to the first

### Requirement: Maintenance actions are logged
`agent-wiki/log.md` MUST exist and every line in it MUST arrive through
`make wiki-log-append EVENT=<text>`.

#### Scenario: an action is recorded
- **Given** an event text
- **When** `make wiki-log-append EVENT="merged 3 duplicate stems"` runs
- **Then** the log gains one dated line naming the event

### Requirement: The report never blocks, the check always does
`make wiki-index-report` MUST print the census and exit 0 whatever the debt.

#### Scenario: a report with debt
- **Given** pages missing from the index
- **When** `make wiki-index-report` runs
- **Then** it exits 0 and prints the missing count
