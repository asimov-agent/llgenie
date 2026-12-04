# Spec delta: acceptance-evidence (issue #3425)

## ADDED Requirements

### Requirement: proof run tokens are read only from the proven marker

The acceptance-tick audit SHALL derive a criterion's cited run ids only from the
`(proven: ...)` marker segment of the tick (or the whole line when no marker is
present), and within that segment SHALL NOT treat a `run=<digits>` token as proof when
it is quoted as inline code or labelled as a red run. A criterion whose proof marker
cites no green run and which is not covered by a SUPERSEDE-2288 note remains stale.

#### Scenario: a quoted expected-output token is not proof

- **Given** a ticked criterion that quotes `run=327001` in backticks as the expected
  output of the code under test and carries `(proven: ... run=<green id> ...)`
- **When** `make audit-ticks` classifies the closed corpus
- **Then** the criterion is not stale and `run=327001` is not in its cited-run set

#### Scenario: a narrative red-run mention is not proof

- **Given** a ticked criterion whose proof marker records an unblock condition and
  names "first red run=42608937982" as the lane's first red
- **When** the audit classifies that criterion
- **Then** it is not classified stale solely for naming that red run

#### Scenario: a genuinely stale proven tick still reds

- **Given** a ticked criterion whose only proven marker cites runs that are all
  completed/failure and that carries no supersession note
- **When** `make audit-ticks` runs
- **Then** the criterion is reported stale and the audit exits 1
