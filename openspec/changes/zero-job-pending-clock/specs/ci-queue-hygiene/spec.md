# ci-queue-hygiene

## ADDED Requirements

### Requirement: the zero-job-pending watchdog has a cadence GitHub delivers

`.github/workflows/zero-job-pending.yml` MUST declare a `schedule:` so the run-level sweep repeats on a
clock the repository controls, and every lane that declares a `schedule:` MUST be registered in
`scripts/check_ci_discipline.py::SCHEDULE_ALLOW` with a rationale. Its `workflow_run` pairing on
`ci-frozen-reaper` MUST be kept as a secondary trigger, and the file's header MUST state which surface
is measured to fire.

WHEN the watchdog is triggered by its clock
THEN its `monitor` job runs `make check-stalled-jobs FILE=1 CANCEL=1` and
`make check-zero-job-pending FILE=1 CANCEL=1` on `github.repository`

#### Scenario: the new clock does not collide with a bot's owned minute

- **Given** every scheduled bot cron expanded into its (minute, weekday) slots
- **When** `zero-job-pending.yml` schedules minute 11
- **Then** `test_no_workflow_shares_a_minute` reports no collision
- **Test:** `tests/test_bot_pipeline_isolation.py::test_no_workflow_shares_a_minute`

#### Scenario: the discipline gate accepts the lane's clock

- **Given** `zero-job-pending.yml` declares a `schedule:`
- **When** `scripts/check_ci_discipline.py check` runs
- **Then** the lane is in `SCHEDULE_ALLOW` and no schedule-discipline finding is raised
- **Test:** `make -s check-ci-discipline` exits 0

#### Scenario: the scheduled job keeps its ceiling

- **Given** a workflow whose `on:` block contains `schedule:`
- **When** `check_scheduled_job_timeouts` inspects its jobs
- **Then** the `monitor` job declares `timeout-minutes` (issue #2317)
- **Test:** `make -s check-workflows` exits 0
