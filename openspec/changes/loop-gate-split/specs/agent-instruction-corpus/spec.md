## ADDED Requirements

### Requirement: The Loop gate lives in a rule file the root file links

`AGENTS.md` SHALL carry a `## Loop gate` section whose body is a pointer — the `make loop` command and a
link to `agents/rules/loop-gate.md` — and the eleven durable rules behind it SHALL live in that rule
file.

#### Scenario: the root file points at the rule file

- **Given** the repository's `AGENTS.md`
- **When** its Loop-gate section is read
- **Then** the section names `make loop`, links `agents/rules/loop-gate.md`, and carries no sub-rule
  heading of its own

#### Scenario: the rule file carries the moved section

- **Given** `agents/rules/loop-gate.md`
- **When** it is read
- **Then** it opens with a `# Loop gate` heading, names `make loop`, and carries all eleven durable
  sub-rules (`NO SKIPPED TESTS`, `Business logic is never mocked`, the registry ratchet,
  Given/When/Then, the dated documentation note, the spec-scenario rule, engine bump dependencies,
  inference-server images, no fallbacks, engines by id, the monitored green PR, and local GPU
  verification)

### Requirement: The instruction corpus's shape is a gate

`scripts/agents_audit.py` SHALL provide a report that exits 0 whatever it finds and a check that fails
RED on any of: a root `##` section longer than `ROOT_SECTION_MAX_LINES`, a link from `AGENTS.md` to a
file under `agents/rules/` that does not exist, a file under `agents/rules/` that `AGENTS.md` never
links, or a rule file with no `# ` heading.

#### Scenario: a root section grows past the ceiling

- **Given** a tree where a root `##` section of `AGENTS.md` is longer than 160 lines
- **When** `make check-agents-audit` runs
- **Then** the gate exits 1 and names that section with its line count

#### Scenario: a rule link does not resolve

- **Given** a tree where `AGENTS.md` links `agents/rules/loop-gate.md` and that file is absent
- **When** `make check-agents-audit` runs
- **Then** the gate exits 1 and names the dangling link

#### Scenario: a rule file nobody reaches

- **Given** a tree where a file exists under `agents/rules/` and `AGENTS.md` links no such path
- **When** `make check-agents-audit` runs
- **Then** the gate exits 1 and names the orphan rule file

#### Scenario: the report prints and never fails

- **Given** a tree with any of the findings above
- **When** `make agents-audit` runs
- **Then** the census prints and the target exits 0

### Requirement: The new targets are wired into the battery the fleet runs

`make agents-audit` and `make check-agents-audit` SHALL appear in `scripts/ci_unit.py`'s
`MAKE_SEQUENCE`, be classified in `scripts/issue_bot_gates.py`, be declared `.PHONY`, be documented in
the docs the `check-docs` gate reads, and `scripts/agents_audit.py` SHALL belong to exactly one group
in `scripts/package-layers.json`.

#### Scenario: the battery runs the gate

- **Given** the committed tree
- **When** `make -n ci-unit` is expanded
- **Then** both `make agents-audit` and `make check-agents-audit` appear in the sequence

#### Scenario: a consumer reads the corpus, not one file

- **Given** a test that asserts a durable rule is written down in the instruction corpus
- **When** the rule's text lives in a file under `agents/rules/` rather than in `AGENTS.md`
- **Then** the test reads the root file and the rule files together and still finds the rule
