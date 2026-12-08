## MODIFIED Requirements

### Requirement: The PR-body `BASE:` line is diagnosed by its shape

A bot PR body MUST carry exactly one `BASE: <sha> (== origin/main at open)` line beside its
`AGENTS:` line (issue #845). The gate MUST distinguish a body that carries no `BASE:` line at
all from a body that carries a `BASE:` line whose shape does not satisfy the rule, and each
finding MUST name the defect it actually found.

#### Scenario: No BASE line at all

- **Given** a bot PR body with an `AGENTS:` line and no line beginning `BASE:`
- **When** `make check-pr-agents-line` runs on that body
- **Then** the gate exits RED with a `base-line` finding that says no `BASE:` line exists

#### Scenario: A BASE line with a duplicated annotation

- **Given** a bot PR body carrying `BASE: <sha> (== origin/main at open) (== origin/main at open)`
- **When** `make check-pr-agents-line` runs on that body
- **Then** the gate exits RED with a `base-line` finding whose detail names the offending line
- **And** the detail does not claim the line is missing

#### Scenario: A well-formed BASE line

- **Given** a bot PR body carrying `BASE: <sha> (== origin/main at open)` where `<sha>` resolves
  to the same commit the `AGENTS:` line cites
- **When** `make check-pr-agents-line` runs on that body
- **Then** the gate exits GREEN with no findings
