## ADDED Requirements

### Requirement: The head record carries the verdict it measured

The vehicle cache SHALL store, beside the raw check rows of a head, the verdict the audit leg
derived from them: the judged reds and the reds demoted by the verdict roster.

#### Scenario: A measured head stores its judged reds

Given a closing PR whose head carries a check that the verdict roster judges as red,
When the vehicle leg measures that head and writes the cache,
Then the head record stores the judged reds it derived.

- **AND** the record also stores the reds demoted as unjudged
- **Test:** `tests/test_audit_acceptance_ticks.py::test_the_cache_stores_the_verdict_the_audit_leg_measured`

### Requirement: The notes and post legs read the vehicle verdicts from the cache

`audit-ticks-notes` and `audit-ticks-post` SHALL read the closing-vehicle verdicts from the
per-head cache the audit leg wrote, rather than re-deriving them from a fresh head read.

#### Scenario: The notes leg reports the audit's verdicts

Given an audit run that wrote the vehicle verdicts to the cache,
When `audit-ticks-notes` runs with that cache and the head can no longer be read from GitHub,
Then the rendered note carries the same vehicle verdicts the audit recorded.

- **AND** no leg reads the head from GitHub
- **Test:** `tests/test_audit_acceptance_ticks.py::test_notes_report_the_vehicle_verdicts_the_audit_measured`

#### Scenario: The post leg skips a vehicle the cache reports green

Given an issue whose only finding is a closing vehicle,
When `audit-ticks-post` runs with a cache whose record for that head reports no judged red,
Then the note is not posted, and the skip is reported with its reason.

- **AND** an issue whose cached verdict is still red is posted as usual
- **Test:** `tests/test_audit_acceptance_ticks.py::test_post_decides_from_the_cache_and_skips_a_vehicle_it_reports_green`

#### Scenario: A head with no cache record keeps the roster verdict

Given a vehicle-red issue whose head is absent from the cache,
When the notes and post legs run with that cache,
Then they fall back to the roster's own vehicle rows.

- **AND** the leg claims no verdict it did not measure
- **Test:** `tests/test_audit_acceptance_ticks.py::test_a_head_the_cache_cannot_answer_keeps_the_roster_verdict`
