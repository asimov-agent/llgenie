# workflow-exemption-docs

## ADDED Requirements

### Requirement: The documented exemption count matches the fixture roster

The `check-workflows` gate SHALL parse the documented exemption count from `docs/SECURITY.md` and
compare it with `len(json.load(open('tests/fixtures/workflow-run-exemptions.json'))['workflows'])`.
The fixture SHALL be the roster of record. When the counts differ, the gate SHALL emit a violation
whose location is the sentence's real `docs/SECURITY.md:<line>` and whose evidence names BOTH the
documented count and the fixture count. When the sentence is absent or unparseable, the gate SHALL
emit a violation at `docs/SECURITY.md` so the routing claim cannot disappear silently.

#### Scenario: a drifted documented count reddens the gate at the sentence line

- **GIVEN** a tree whose `docs/SECURITY.md` says the `workflows` map has **34** entries while
  `tests/fixtures/workflow-run-exemptions.json` holds 35 workflows
- **WHEN** `check_workflows.check_security_exemption_count(root)` runs
- **THEN** it returns one finding with `where` equal to `docs/SECURITY.md:<line of the sentence>`
- **AND** the finding names 34 and 35, and the gate exits non-zero

#### Scenario: the correct documented count is green

- **GIVEN** a tree where the documented count equals the fixture's `workflows` entry count
- **WHEN** the rule runs
- **THEN** it returns no finding, and `python3 scripts/check_workflows.py check` on the live tree
  exits 0

#### Scenario: the count sentence is missing

- **GIVEN** a tree where `docs/SECURITY.md` has no parseable exemption-count sentence
- **WHEN** the rule runs
- **THEN** it returns a finding located at `docs/SECURITY.md` (never a silent pass), so a reader
  cannot delete the documented claim to make the check pass

### Requirement: Existing workflow gates remain green

The new rule SHALL be part of the `findings()` aggregation used by `make check-workflows`, and the
docs gate SHALL stay green with the corrected sentence. No exemption, fixture entry, or workflow
name SHALL be weakened to make the check pass.

#### Scenario: the full gate passes on the live tree

- **GIVEN** `origin/main` at `12d4f1ce2` or newer with the corrected sentence
- **WHEN** `make check-workflows` and `make check-docs` run
- **THEN** both exit 0 with the new rule included in the workflow findings
