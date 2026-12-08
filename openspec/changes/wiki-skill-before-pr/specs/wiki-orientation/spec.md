# Spec Delta: wiki-orientation

## ADDED Requirements

### Requirement: A lane shall be oriented on the wiki before it writes

The Makefile SHALL provide `make wiki-orient`, which prints the wiki's contract, corpus census,
graph census, topic map, the five most recent records and the tail of `agent-wiki/log.md` from the
corpus on disk, and `make check-wiki-orient`, which exits non-zero when that brief cannot be
produced because the schema, the rendered index, the log or the committed graph artifact is
missing or behind the corpus. `make check-wiki-orient` SHALL be part of the `ci-unit` roster.

#### Scenario: the brief is produced from the corpus

- **Given** an `agent-wiki/` corpus with a schema, a rendered index and a log
- **When** `make wiki-orient` runs
- **Then** the output contains a contract line, a census line naming record, entity and archive
  counts, a graph line naming nodes and edges, and at least one log line

#### Scenario: a missing graph artifact is a violation

- **Given** a corpus whose `data/wiki-graph.json` is absent
- **When** `make check-wiki-orient` runs
- **Then** the gate exits 1 and names `graph-missing`

#### Scenario: a graph artifact behind the corpus is a violation

- **Given** a corpus of N pages and a committed `data/wiki-graph.json` recording fewer than N nodes
- **When** `make check-wiki-orient` runs
- **Then** the gate exits 1 and names `graph-stale`

### Requirement: The pages a change touches shall be retrievable by rank

`make wiki-context CHANGED=<paths> [QUERY=<terms>]` SHALL return wiki pages ranked by Okapi BM25
over the corpus fused by reciprocal rank fusion with a one-hop traversal of the note graph built
from the corpus's own `[[wikilink]]` edges, and SHALL print, for each page, its path, title and the
reason it ranked (lexical rank, graph neighbour, issue references).

#### Scenario: a changed file retrieves the note that records its gate

- **Given** a corpus containing a note that names a gate and a second note linked from it
- **When** `make wiki-context CHANGED=scripts/<that_gate>.py` runs
- **Then** the note naming the gate is in the result and each result line names a rank reason

#### Scenario: an area the wiki has not recorded

- **Given** a corpus in which no page mentions the changed area
- **When** `make wiki-context CHANGED=never/heard/of/this.py` runs
- **Then** the target exits 0 and prints that no page matched

### Requirement: The pre-push preflight shall print the wiki step

`make lane-preflight` SHALL print the wiki orientation among its gate lines, so reading the corpus
is a step of the lane rather than a suggestion (issue #6369, #1058).

#### Scenario: preflight reports the wiki step

- **Given** a clean working tree with an orientation-capable corpus
- **When** `make lane-preflight` runs
- **Then** its output contains a `wiki-orient` line beside the other gate verdicts

### Requirement: The wiki method shall be a Hermes leg driven from the Makefile

The Makefile SHALL provide `make wiki-maintain-agent`, which runs the deterministic stages via
`make wiki-maintain` and then runs Hermes inside the agent image preloading the `wiki-maintainer`
skill and the `llgenie-documentation-maintainer` profile, writing its plan under
`agent-wiki/_meta/` and touching no code. The target SHALL be `.PHONY`, SHALL be reached by a
workflow in `.github/workflows`, and the lane SHALL be rostered in
`scripts/check_ci_discipline.py` as an agent lane with a rationale, with no `on.schedule:`.

#### Scenario: the leg is invoked through the Makefile

- **Given** a checkout with `NOUS_API_KEY` present
- **When** `make wiki-maintain-agent` runs
- **Then** Hermes is invoked with `-s wiki-maintainer,bot-unattended -p llgenie-documentation-maintainer`
  inside the agent image and the leg writes only under `agent-wiki/`

#### Scenario: the lane carries no clock

- **Given** `.github/workflows/wiki-maintain.yml`
- **When** `make check-ci-discipline` reads it
- **Then** the file declares no `schedule:`, is present in `AGENT_LANES` with a rationale, and the
  gate exits 0

### Requirement: The profile that owns the wiki shall carry the wiki's skill

`agents/llgenie-documentation-maintainer/skills/` SHALL contain the Karpathy `llm-wiki` skill, and
the profile's SOUL shall name the wiki targets it owns, so `make check-agent-skills` and
`make sync-agent-profile PROFILE=llgenie-documentation-maintainer` prove the tree and the live
profile agree (issue #6371).

#### Scenario: the maintainer profile carries the skill

- **Given** the repository tree
- **When** `make check-agent-skills` runs
- **Then** `llgenie-documentation-maintainer` resolves `llm-wiki` from its own skill directory
