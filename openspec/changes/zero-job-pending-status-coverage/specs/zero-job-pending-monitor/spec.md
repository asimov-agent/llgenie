# Spec Delta: zero-job-pending-status-coverage

## ADDED Requirements

### Requirement: The zero-job monitor shall read every unrun status GitHub reports

`make check-zero-job-pending` SHALL enumerate candidate runs across the statuses GitHub uses for a
run that has not started producing work — `queued`, `pending` and `in_progress` — deduplicating by
run id, so a dispatch that GitHub reports as `pending` is classified rather than never fetched. A
candidate is reported (exit 1) when it has instantiated zero jobs and its age exceeds the threshold
and no `in_progress` run of the same workflow and branch holds its concurrency group; a candidate
behind such a sibling is skipped as queue-behind (issue #1704), and a retired phantom is reported as
a zombie, never counted (issue #2600).

#### Scenario: a pending zero-job run with a free group is named

- **Given** a run reported by `gh run list --status pending` with an empty `jobs` array and an age
  greater than the threshold
- **And** no `in_progress` run of the same workflow and branch
- **When** `zero_job_pending_runs` runs
- **Then** the run id appears in the findings and the exit code is 1

#### Scenario: a pending zero-job run behind a sibling is benign

- **Given** an `in_progress` run of workflow W on branch B holding the concurrency group
- **And** a `pending` zero-job run of W on B older than the threshold
- **When** `zero_job_pending_runs` runs
- **Then** the pending run is not in the findings

#### Scenario: the same run counted once

- **Given** a run that GitHub surfaces under more than one status filter
- **When** `zero_job_pending_runs` runs
- **Then** it is classified once and its jobs are read once

#### Scenario: the verdict states what the scan saw

- **Given** a scan that reads N runs across the three statuses
- **When** `make check-zero-job-pending` prints its verdict
- **Then** the verdict is preceded by a line naming N runs read and the counts of zero-job rows
  classified queued-behind (#1704), stranded (#1410) and retired (#2600)

#### Scenario: the gate still says nothing when nothing is stranded

- **Given** no run with zero jobs past the threshold
- **When** `make check-zero-job-pending` runs
- **Then** it exits 0 with the benign line
