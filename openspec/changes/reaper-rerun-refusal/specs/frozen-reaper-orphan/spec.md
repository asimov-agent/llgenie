## ADDED Requirements

### Requirement: a refused rerun is a deferral, not a lane failure

When the reaper has cancelled a frozen run and GitHub refuses the rerun because the workflow is already
running, the reaper MUST record the deferral, MUST NOT launch a rerun, and MUST exit successfully. Any
other rerun failure MUST still raise.

#### Scenario: the workflow is already running

- GIVEN a frozen run whose `gh run cancel` succeeded
- WHEN `gh run rerun` on it fails with `cannot be rerun; This workflow is already running`
- THEN the reaper prints a deferral line naming that run id
- AND no rerun is attempted for it
- AND the reaper exits 0 with the deferred run counted separately from the collapsed ones

#### Scenario: a genuine rerun failure is still fatal

- GIVEN a frozen run whose `gh run cancel` succeeded
- WHEN `gh run rerun` fails with any other error
- THEN the reaper raises and the lane reddens

#### Scenario: a refused cancel of an already-completed run is still a non-event

- GIVEN an orphan frozen run whose cancel is refused with `Cannot cancel a workflow run that is completed`
- WHEN the reaper processes it
- THEN no rerun is attempted and the reaper exits 0 (issue #3142 behaviour is preserved)
