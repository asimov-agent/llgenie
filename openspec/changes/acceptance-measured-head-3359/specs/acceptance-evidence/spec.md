## ADDED Requirements

### Requirement: A tick's proof head is the measured clause, not an appended label

The `check-pr-acceptance` gate SHALL, for a ticked acceptance criterion whose `(proven: …)` names
no CI run, select the proof head from the marker's `re-measured at <sha>` / `measured at <sha>`
clause. A `head=<sha>` or `live_head=<sha>` token appended to the marker SHALL NOT satisfy the
current-head or ancestor test when the measured clause names a different commit. Every measured
sha in the marker SHALL equal the current head or be a verified ancestor of it; otherwise the gate
SHALL emit a blocking `tick-stale-head-unflagged` finding naming the measured sha (#3359). A
marker with no measured clause SHALL keep the historical whole-marker sha selection, and a marker
citing a CI run SHALL keep the separate run-lookup path and escape hatch unchanged. The #2288/#3108
non-ancestor rejection SHALL NOT be weakened.

#### Scenario: A relabelled non-ancestor measurement is rejected

- **GIVEN** a ticked `(proven: re-measured at <old-sha>: <command> rc=0 … head=<current-sha>)`
  where `<old-sha>` is neither the current head nor its ancestor
- **WHEN** `acceptance_verdict()` judges that criterion at `rev_sha=<current-sha>`
- **THEN** it emits a blocking `tick-stale-head-unflagged` finding naming `<old-sha>`, and the
  appended `head=<current-sha>` label does not clear the finding

#### Scenario: A measurement at the current head stays clean

- **GIVEN** a ticked command+rc marker whose measured clause names `rev_sha` itself
- **WHEN** the gate judges it at that head
- **THEN** no `tick-stale-head-unflagged` finding is emitted

#### Scenario: A measurement at an ancestor stays clean after a push

- **GIVEN** a ticked command+rc marker whose measured clause names an ancestor of `rev_sha`
- **WHEN** the gate judges it with a real ancestry lookup at `rev_sha`
- **THEN** no `tick-stale-head-unflagged` finding is emitted and the #3108 rule is preserved

#### Scenario: Removing the measured-clause selection reddens the control

- **GIVEN** the pre-fix script that takes every hex token in the marker as a proof head
- **WHEN** the relabelled-marker tests run against it
- **THEN** the measured-head selection test and the non-ancestor test fail, naming the laundering,
  and restoring the fixed script makes them pass
