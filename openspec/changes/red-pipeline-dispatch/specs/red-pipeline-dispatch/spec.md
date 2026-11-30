# red-pipeline-dispatch

## ADDED Requirements

### Requirement: A concluded red pipeline is dispatched per pull request

The orchestrator tick SHALL send the owning lane onto each pull request whose head has a concluded failure in `check-pr-acceptance`, `check-pr-acceptance-body`, or `check-pr-commit-checkboxes`. A check that is still queued or in progress SHALL NOT be treated as that failure. The planner SHALL NOT tick an acceptance box.

#### Scenario: acceptance-body is per pull request

- **WHEN** `agents/llgenie-planner/prompts/llgenie-orchestrator-tick.md` is read
- **THEN** it names `check-pr-acceptance-body` as per-PR work
- **AND** it says `QUEUED or IN_PROGRESS is not a failure`
- **AND** it says the planner does not tick a box

#### Scenario: a lane under ten cards is not finished

- **WHEN** the same prompt and `references/orchestrator-tick-contract.md` are read
- **THEN** both say a lane under 10 running cards is not finished while an unowned concluded red remains
