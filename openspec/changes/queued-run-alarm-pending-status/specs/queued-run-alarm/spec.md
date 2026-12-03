## MODIFIED Requirements

### Requirement: The queued-run alarm reads every non-terminal status GitHub emits

The alarm SHALL fetch the repo's runs for each of the statuses `queued`, `pending` and `in_progress`,
deduplicating by run id, and SHALL classify a `queued`/`pending` row whose `(workflow, headBranch)`
pair is held by an `in_progress` sibling of the same workflow as queue backlog rather than a squat.

#### Scenario: a pending dispatch with a job stuck queued alarms

- **WHEN** a run reported as `pending` carries a job whose status is `queued` past the threshold and
  no `in_progress` sibling of the same workflow+branch exists
- **THEN** the alarm reports that job and run id and exits non-zero

#### Scenario: a pending row behind a live sibling is benign

- **WHEN** a `pending` run shares its workflow and head branch with an `in_progress` run
- **THEN** the `pending` row is not counted as an orphan squat and the alarm stays green on it

#### Scenario: a green run states what it read

- **WHEN** the alarm exits 0
- **THEN** it prints the number of runs scanned across the statuses GitHub emits and the
  queued-behind/orphan/expired/ghost/retired counts
