# worker-cap-per-lane

## ADDED Requirements

### Requirement: Each llgenie lane may run ten workers

The planner orchestration skill SHALL tell a tick that each lane may run 10 workers and that the host cap is 130, and SHALL dispatch with `hermes kanban dispatch` and no `--max` flag.

#### Scenario: the skill names the host caps

- **WHEN** `agents/llgenie-planner/skills/llgenie-bot-orchestration/SKILL.md` is read
- **THEN** it contains `kanban.max_in_progress_per_profile: 10` and `kanban.max_in_progress: 130`
- **AND** it does not contain `5 observed` or `dispatch --max`

#### Scenario: the revival reference matches

- **WHEN** `references/kanban-board-revival.md` beside that skill is read
- **THEN** it contains the same two config keys
- **AND** it does not contain `5 observed` or `dispatch --max`
