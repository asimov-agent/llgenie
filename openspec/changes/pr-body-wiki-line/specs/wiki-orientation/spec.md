# Spec delta: wiki-orientation

## ADDED Requirements

### Requirement: A bot PR body shall record the wiki pages it read

Every bot-authored pull request body SHALL carry a line beginning `Wiki:` that names the
`agent-wiki/` pages the lane consulted, or the literal `Wiki: none — the corpus has no record of
this area` when the retrieval genuinely returns nothing. `scripts/check_pr_hygiene.py` SHALL expose
that rule as a finding keyed `pr-body-wiki-line`, reachable as `make check-pr-wiki-line` with the
live PR body, and it SHALL return non-zero when a bot PR body carries no such line. Human-only
ranges are skipped, mirroring the other live-body lookups.

#### Scenario: a bot PR body with the Wiki line passes

- **Given** a bot-authored PR whose body contains a line `Wiki: agent-wiki/2026-12-07-example.md`
- **When** `make check-pr-wiki-line` runs against that live body
- **Then** the gate exits 0 and prints the OK line naming the key `pr-body-wiki-line`

#### Scenario: a bot PR body without the Wiki line is RED

- **Given** a bot-authored PR whose body has no line beginning `Wiki:`
- **When** `make check-pr-wiki-line` runs against that live body
- **Then** the gate exits 1 and the finding names `pr-body-wiki-line`

#### Scenario: an empty corpus is an honest line, not a silent omission

- **Given** a bot PR body carrying `Wiki: none — the corpus has no record of this area`
- **When** `make check-pr-wiki-line` runs
- **Then** the gate exits 0, because the lane stated the negative rather than omitting the read

#### Scenario: a human-only lane is not held to it

- **Given** a PR range whose commits carry no bot author
- **When** `make check-pr-wiki-line` runs against its body
- **Then** the gate returns 0 with no findings

### Requirement: The preflight shall print the line the body must carry

`make lane-preflight` SHALL print, among its gate lines, the copy-ready `Wiki:` line for the
area the lane changed: the pages in `agent-wiki/` that name a changed file, or the literal
`Wiki: none — the corpus has no record of this area`. The step never fails the preflight on its
own — it is a record the lane copies, not a gate it can lose.

#### Scenario: the changed area is recorded in the corpus

- **Given** a tree where `agent-wiki/2026-12-07-wiki-line.md` names `scripts/wiki_line.py`
- **When** `make lane-preflight` runs with that file changed
- **Then** the preflight prints a `Wiki:` line naming that page

#### Scenario: the changed area is not recorded

- **Given** a tree whose corpus names none of the changed files
- **When** `make lane-preflight` runs
- **Then** the preflight prints `Wiki: none — the corpus has no record of this area` and its
  verdict line is unchanged by the step
