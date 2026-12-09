# Fleet wiki retrieval

## ADDED Requirements

### Requirement: The corpus is queryable from the Makefile
The repository MUST expose `make wiki-lookup QUERY=<term>`, which ranks the notes in `agent-wiki/` and prints each answer with its score, its path, the reason it is in the answer, and the issues it names.

#### Scenario: a query answers
- **Given** the committed `agent-wiki/` corpus and `data/wiki-graph.json`
- **When** `make wiki-lookup QUERY="lane preflight"` runs
- **Then** it exits 0 and prints at least one ranked note with its path

#### Scenario: a query matches nothing
- **Given** the committed corpus
- **When** `python3 scripts/wiki_lookup.py lookup zzzzzzzz` runs
- **Then** it exits 1 and prints that no note answers the query

### Requirement: The lookup reads the checkout it runs in
`make wiki-lookup` MUST read the `agent-wiki/` directory of the worktree the command is invoked from, without an argument naming the path.

#### Scenario: a lookup inside a worktree
- **Given** a lane checked out in a directory that contains `Makefile` and `agent-wiki/`
- **When** `python3 scripts/wiki_lookup.py lookup "worktree"` runs with that directory as the working directory
- **Then** every path it prints is inside that directory's `agent-wiki/`

### Requirement: The answer carries the graph neighbourhood
A note linked from a matching note MUST appear in the answer, marked with the note it came from, at a score derived from the match.

#### Scenario: one hop of expansion
- **Given** note A matching the query and note B linked from A, where B does not match the query
- **When** `python3 scripts/wiki_lookup.py lookup <term>` runs
- **Then** B is listed with `via graph:A` and a score lower than A's

### Requirement: Retrieval is gated
`make check-wiki-lookup` MUST exit 1 when `agent-wiki/` is missing, when the committed `data/wiki-graph.json` node count does not match the number of notes on disk, when the graph carries dangling links, or when a probe query returns nothing.

#### Scenario: the graph is stale
- **Given** a corpus with more notes than the committed graph has nodes
- **When** `python3 scripts/wiki_lookup.py check` runs
- **Then** it exits 1 and names the committed node count against the notes on disk

#### Scenario: the corpus answers
- **Given** the committed corpus and graph
- **When** `make check-wiki-lookup` runs
- **Then** it exits 0 and reports the note count and the probe queries answered

### Requirement: The instruction corpus names the target
The `llm-wiki` skill MUST tell the agent to retrieve with `make wiki-lookup QUERY=<term>` before writing, and `make check-agent-skills` MUST be green with it.

#### Scenario: the skill names the target
- **Given** the skills tree as committed
- **When** `make -s check-agent-skills` runs
- **Then** it exits 0 and the wiki retrieval target is named by a skill
