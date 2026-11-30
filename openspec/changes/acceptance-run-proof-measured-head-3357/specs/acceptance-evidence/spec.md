## ADDED Requirements

### Requirement: A run-cited tick is judged by the run's measured head, not an appended label

The `check-pr-acceptance` gate SHALL, for a ticked criterion whose `(proven: …)` cites a CI run
that concluded green, judge head freshness against that run's own `head_sha` and against any
explicit `measured at <sha>` / `re-measured at head <sha>` clause in the marker. A `head=<sha>` or
`live_head=<sha>` token appended to the marker SHALL NOT satisfy the current-head or ancestor test
when the cited run's head and every measured clause name other commits. Every proof head SHALL
equal the current head or be a verified ancestor of it; otherwise the gate SHALL emit a blocking
`tick-stale-head-unflagged` finding naming the stale head (#2288/#3108/#3359). The #2288 red-run
refusal, unreadable-run refusal and unfinished-run await state SHALL remain unchanged, and the
command+rc branch SHALL keep its own measured-head rule.

#### Scenario: A stale green run relabelled with the live head is rejected

- **GIVEN** a ticked `(proven: … run=<id> live_head=<current-sha>)` whose cited run concluded
  `success` at a head that is neither the current head nor an ancestor
- **WHEN** `acceptance_verdict()` judges the criterion at `rev_sha=<current-sha>`
- **THEN** it emits a blocking `tick-stale-head-unflagged` finding naming the run's measured head,
  and the appended `live_head=<current-sha>` label does not clear the finding

#### Scenario: A green run measured at the live head stays clean

- **GIVEN** a cited green run whose `head_sha` is the current head, even when the marker also
  carries a stale `head=<sha>` label
- **WHEN** the gate judges it at that head
- **THEN** no `tick-stale-head-unflagged` finding is emitted

#### Scenario: A green run measured at an ancestor stays clean after a push

- **GIVEN** a cited green run whose `head_sha` is an ancestor of the current head
- **WHEN** the gate judges it with the real ancestry lookup
- **THEN** no `tick-stale-head-unflagged` finding is emitted (the #3108 rule is preserved)

#### Scenario: An explicit measured-at clause remains the sanctioned escape

- **GIVEN** a cited green run at an unrelated head and a marker clause
  `re-measured at head <current-sha>`
- **WHEN** the gate judges it at that head
- **THEN** no `tick-stale-head-unflagged` finding is emitted because the marker records a
  measurement at the live head, not merely a label

#### Scenario: Removing the run-head selection reddens the control

- **GIVEN** the pre-fix script that accepts every hex token in the marker as a proof head
- **WHEN** the relabelled-run tests run against it
- **THEN** the negative control fails with zero findings, and restoring the fixed script makes it
  pass while the green-run controls stay green
