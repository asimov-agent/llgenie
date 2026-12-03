## MODIFIED Requirements

### Requirement: Dead-head producer dispatches are swept on the watchdog clock

The zero-job monitor SHALL sweep the producer workflow's queued dispatch roster across every open
pull request branch, and expire a dispatch whose head sha is not that branch's live head sha. The
sweep runs only when `--sweep-dead-heads` is passed, so the default report stays unchanged. The
sweep verdict line SHALL name the producer's queued-dispatch count before the sweep and the count
re-read after it, so consecutive clock passes form a queue trend read from the run log.

#### Scenario: the verdict line names the queue before and after

- **WHEN** the sweep runs with `--sweep-dead-heads`
- **THEN** its verdict line reports `<before> queued -> <after> queued` for the swept workflow
  alongside the roster counts

#### Scenario: the after-count is re-read, not arithmetic

- **WHEN** a cancel is refused because the run already concluded, leaving its row in the queue list
- **THEN** the after-count still includes that row, and the line reports it as expired rather than
  as cleared queue

#### Scenario: an empty sweep still reports the depth

- **WHEN** no queued dispatch is parked on a superseded head
- **THEN** the line still names the queued count it scanned
