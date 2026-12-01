# Spec delta: sweeper-stay-enabled

## ADDED Requirements

### Requirement: a paused sweeper fails the drift gate

`scripts/check_cron_drift.py` MUST exit 1 when a checked planner job has `enabled` false or `state` `paused`, and the output MUST contain `PAUSED` and that job id. A job that omits both fields MUST NOT be treated as paused.

#### Scenario: one sweeper is paused

- **Given** a jobs.json whose prompts match the versioned files and whose auto-rebase job has `enabled` false
- **When** the drift gate runs
- **Then** the exit code is 1 and the output contains `PAUSED 71c5192ebdba`

### Requirement: resume touches only the two sweeper ids

`scripts/cron_sweeper_resume.py` MUST select `db0a3e1a3d7c` and `71c5192ebdba` only when that job is paused. A paused job with any other id MUST NOT be selected.

#### Scenario: a third paused job is ignored

- **Given** the auto-rebase job is paused and another planner job is also paused
- **When** the ids to resume are computed
- **Then** the list is only `71c5192ebdba`
