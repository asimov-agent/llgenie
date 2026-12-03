## ADDED Requirements

### Requirement: Dead-head producer dispatches are swept on the watchdog clock

The zero-job monitor SHALL sweep the producer workflow's queued dispatch roster across every open
pull request branch, and expire a dispatch whose head sha is not that branch's live head sha. The
sweep runs only when `--sweep-dead-heads` is passed, so the default report stays unchanged.

#### Scenario: a queued dispatch for a superseded head is cancelled

- **WHEN** a `pending`/`queued` run of the producer workflow has a head branch with an open pull
  request and its head sha differs from that pull request's live head sha
- **THEN** the sweep cancels that run and reports it as `cancelled` with both shas named

#### Scenario: a dispatch on the live head is left alone

- **WHEN** a queued dispatch's head sha equals its branch's live head sha
- **THEN** the sweep names it in no roster and never cancels it

#### Scenario: a dead-head dispatch that got a runner is not killed

- **WHEN** the run's jobs are re-read at cancel time and the run has instantiated jobs
- **THEN** the sweep reports `skipped (jobs instantiated)` and issues no cancel (the #1822/#1823 rule)

#### Scenario: a cancel that races a conclusion is not a failure

- **WHEN** `gh run cancel` answers that the run is already completed
- **THEN** the sweep classifies it `already-concluded` and the exit code stays unchanged

#### Scenario: a branch with no open pull request is out of scope

- **WHEN** a queued dispatch's head branch has no open pull request
- **THEN** the sweep leaves it to the stranded/frozen-reaper lanes and does not name it dead
