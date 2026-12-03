## ADDED Requirements

### Requirement: A trigger run reuses the producer wave already queued at its own head

`engine-build-pr-trigger` SHALL dispatch a `engine-build push=true` producer for a repinned cell only
when that head has no open producer dispatch left to await. Before the fan-out the trigger SHALL read
the producer's queued roster once and pair each cell it would dispatch with an open dispatch of the
same branch AT the same head sha, awaiting the queued run instead of dispatching a duplicate. The
pairing SHALL be by head and count, never by run inputs, because the runs API reports `inputs: null`
for a dispatch (measured run 47138769616, 2026-12-03).

#### Scenario: Duplicate wave at the same head is awaited, not re-dispatched

- **WHEN** a trigger run for head `H` of branch `B` finds as many open producer dispatches at `H` as
  the cells it would dispatch
- **THEN** it issues no `gh workflow run` dispatch
- **AND** it awaits those runs and reports their verdicts
- **AND** the log names the head, the number of dispatches reused and the number dispatched

#### Scenario: Only the deficit is dispatched

- **WHEN** a trigger run finds 1 open dispatch at its own head for 3 repinned cells
- **THEN** 1 cell is awaited on the queued run and 2 cells are dispatched

#### Scenario: A fresh head dispatches as before

- **WHEN** a trigger run finds no open producer dispatch at its own head
- **THEN** every repinned cell is dispatched, and the reuse line is not printed

#### Scenario: The dead-head expiry and the wave reuse read the roster once

- **WHEN** a trigger run expires dispatches queued for a head this PR replaced (#5053) and then pairs
  cells against the wave queued at its own head
- **THEN** both decisions come from a single paged read of the producer roster

### Requirement: A trigger run dispatches nothing at a head the branch no longer has

Before the fan-out, `engine-build-pr-trigger` SHALL read the branch ref and compare its current sha
with the head sha its own event carried (#5053). When the ref has moved past that head, the run SHALL
dispatch no producer at all and exit green: the wave it would build belongs to a head no merge can
ever use. When the ref read answers nothing (404, rate limit, a detached ref), the run SHALL proceed as
before — a missing build is worse than a duplicate one.

#### Scenario: A run that started at a superseded head dispatches nothing

- **WHEN** a trigger run carried head `H` of branch `B` and the branch ref now points at `H2 != H`
- **THEN** it issues no `gh workflow run` dispatch and exits 0
- **AND** the log names both shas: the head it lost and the head that replaced it
- **AND** it reads or cancels nothing in the live queue

#### Scenario: An unreadable branch ref does not stop the wave

- **WHEN** the branch ref read returns nothing usable
- **THEN** every repinned cell is dispatched exactly as it would be without the guard
