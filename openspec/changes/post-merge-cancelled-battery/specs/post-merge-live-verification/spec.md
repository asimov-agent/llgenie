# post-merge-live-verification

## ADDED Requirements

### Requirement: the landing read separates a concluded-green battery from a superseded or in-flight one

`make post-merge-live-check` (`scripts/post_merge_live_check.py`) MUST classify each live battery as
`green`, `red` or `pending` and never collapse an in-flight or superseded run into a red verdict. A run
whose conclusion is `success` is green; a run whose conclusion is `failure`, `timed_out` or
`startup_failure` is red; a run whose status is `in_progress` or `queued` is pending. A run whose
conclusion is `cancelled` MUST be resolved by reading its own jobs: a job with a `failure` conclusion makes
the battery red, and a cancelled run with no failed job is a concurrency supersession — the verdict then
walks to the newest `main` run that is not itself superseded, and the output names the superseded run ids
beside the verdict. A battery with no non-superseded run MUST be red ("never ran on main"), not pending.

WHEN a push run of a battery is cancelled while it was still queued in the workflow's concurrency group,
AND a newer run of the same workflow on `main` has concluded `success`,
THEN the battery verdict is green AND the output names the superseded run id AND the exit code is zero.

#### Scenario: a superseded run does not redden the landing record

- **Given** registry-liveness has a newest main run 47310773975 with conclusion `cancelled` whose only job
  `ci-verdict` concluded `success`, and a newer main run 47311398526 that concluded `success`
- **When** `make post-merge-live-check` reads that battery
- **Then** the verdict is `green`
- **And** the line names the superseded run 47310773975 beside the verdict

#### Scenario: an in-flight battery is pending, not red

- **Given** the newest main run of a battery is `in_progress`
- **When** `make post-merge-live-check` runs with every other battery green and the fingerprint matching
- **Then** the battery line reports `pending` and names the in-flight run id
- **And** the exit code is 3, never 1 and never 0

#### Scenario: a cancelled run whose own job failed is still red

- **Given** a battery's newest main run is `cancelled` and one of its jobs concluded `failure`
- **When** `make post-merge-live-check` runs
- **Then** that battery is `red` with exit code 1

#### Scenario: only superseded runs is never green

- **Given** every main run of a battery has conclusion `cancelled` and none has a failed job
- **When** `make post-merge-live-check` runs
- **Then** the battery is `red` with the note that it never ran on main
