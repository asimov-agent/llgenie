# Spec delta: semgrep-refresh-attempt-write-path

## ADDED Requirements

### Requirement: Attempt record write path independent of the re-pin

The refresh lane SHALL be able to write `containers/scanners/semgrep/refresh-attempts.json` through a
pure helper and a make target without opening or updating the re-pin PR. Each written attempt SHALL
carry `attempted_at`, `rules_sha`, `run_id` and an explicit `disposition`; a write for an existing
`(attempted_at, rules_sha)` pair SHALL update that row in place instead of appending a duplicate.

#### Scenario: A capture whose re-pin closed unmerged is recorded without the re-pin

- **WHEN** the record helper is called with run `43721534263`, sha
  `38d0935ccd57d19884d307859433939cefc9492ac71d0ddeed863e289bf04312` and disposition `unmerged`
- **THEN** the file on `main` contains that row with its run id, date, sha and disposition, and no
  hand edit is needed to produce it

### Requirement: An explicit unmerged attempt is reported with attribution

`refresh_attempt_problems()` SHALL name every attempt with an explicit unmerged disposition whose
age is not greater than `RULES_BASELINE_DAYS`, including its run id and sha, even when a later
capture has since landed. `make check-security-scan` SHALL print those names and exit 0: this is a
report-only advisory, not a new gate. An attempt newer than the committed capture with no explicit
disposition SHALL still hard-red `check()` as before (issue #3295), and a landed attempt matching
`rules_captured_at` / `rules_sha` SHALL yield `[]`.

#### Scenario: The recorded unlanded attempt is surfaced

- **WHEN** `refresh_attempt_problems()` reads the committed record and the clock is inside the floor
- **THEN** its output names run `43721534263` and sha `38d0935c…`, and `make check-security-scan`
  prints the same line and exits 0

#### Scenario: A landed re-pin is silent

- **WHEN** the record contains only the `2026-11-29` / `801eaa526c…` attempt matched to
  `rules_captured_at` and `rules_sha`
- **THEN** `refresh_attempt_problems()` returns `[]`

## MODIFIED Requirements

### Requirement: The docs writer uses the one attempt-record seam

`scripts/semgrep_rules.py::docs()` SHALL write its capture row through the same `record_attempt()`
helper, with an explicit disposition, so the re-pin and the independent record path cannot disagree
about the record shape.

#### Scenario: docs writes a disposition-bearing row once

- **WHEN** `docs()` is called twice for the same capture date and sha
- **THEN** the attempt file contains exactly one row for that pair, with its disposition
