## ADDED Requirements

### Requirement: A concurrency holder SHALL be a run with jobs or a run that is still fresh

The zero-job monitor SHALL classify a `queued`/`pending` run as "waiting its turn" only when a same-workflow, same-branch sibling that is `in_progress` has either instantiated at least one job or is younger than the staleness threshold. An `in_progress` sibling with zero jobs whose row has been frozen past the threshold SHALL be treated as a zombie holder: it does not exempt the runs queued behind it, and it remains a stranded candidate itself. The freshness arm preserves the #1704 protection — a dispatch that has not yet got a runner but was touched minutes ago is queueing, not dead.

#### Scenario: a queued run behind a sibling with jobs stays benign

- **Given** a `pending` run with zero jobs, and an `in_progress` sibling of the same workflow and branch whose jobs array is non-empty.
- **When** the monitor classifies the pending run.
- **Then** the run is counted as `queued_behind`, is not reported, and is not filed.

#### Scenario: a zero-job sibling younger than the threshold still holds the group

- **Given** a `pending` run with zero jobs older than the threshold, and an `in_progress` sibling of the same workflow and branch with an empty jobs array created 5 minutes ago.
- **When** the monitor classifies the pending run at a 30-minute threshold.
- **Then** the run is counted as `queued_behind`, is not reported, and the gate exits 0.

#### Scenario: a queued run behind a frozen zero-job sibling is stranded

- **Given** a `pending` run with zero jobs older than the threshold, and an `in_progress` sibling of the same workflow and branch whose jobs array is empty and whose row has been frozen longer than the threshold.
- **When** the monitor classifies the pending run.
- **Then** the run is reported as stranded with its run id, age in minutes and workflow, the sibling is reported as a stranded candidate too, and the verdict names the siblings that were looked through as holders.

#### Scenario: the zombie holder is cleared so the queue can drain

- **Given** a stranded zero-job run that is holding a group for other zero-job runs, and the monitor is run with `--cancel-stranded`.
- **When** the fix leg runs.
- **Then** the zombie run is cancelled (or skipped if its jobs instantiated in the meantime), and the report names it as a cleared holder.

### Requirement: Job counts SHALL be read once per run

The monitor SHALL cache each run's instantiated-job count so the holder test reuses a read already performed for that run rather than issuing a second `gh run view` round-trip.

#### Scenario: the holder test reuses the candidate's own job read

- **Given** a run that is both an `in_progress` holder candidate and itself a zero-job candidate.
- **When** the monitor classifies the runs queued behind it.
- **Then** its job count is taken from the cache, and exactly one `gh run view` call is made for that run id.
