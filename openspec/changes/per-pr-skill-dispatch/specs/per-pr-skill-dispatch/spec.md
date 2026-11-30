# per-pr-skill-dispatch

## ADDED Requirements

### Requirement: The planner skill dispatches each concluded red

The planner skill SHALL tell a lane under 10 running cards to take the next unowned concluded red, one card per pull request. `check-pr-acceptance`, `check-pr-acceptance-body`, and `check-pr-commit-checkboxes` SHALL be per pull request. The planner SHALL NOT tick an acceptance box. Collapse to one tracker SHALL be limited to a shared gate that makes every per-PR edit fail the same way.

#### Scenario: one running card does not finish the lane

- **WHEN** `agents/llgenie-planner/skills/llgenie-bot-orchestration/SKILL.md` is read
- **THEN** it says one running card does not finish the lane
- **AND** it says the same step name on thirty pull requests is thirty cards
- **AND** it does not say to put a lane with zero running tasks onto one red pull request

#### Scenario: an unticked box is that pull request's write-back

- **WHEN** `references/red-signal-triage.md` is read
- **THEN** it says each unticked acceptance box is that pull request's write-back
- **AND** it says not to call the class owned because one card is already running
