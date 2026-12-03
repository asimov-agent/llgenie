# merge-time-conflict-marker-check

## ADDED Requirements

### Requirement: a PR diff that adds a git conflict marker is refused in the PR lane

`scripts/check_conflict_markers.py` MUST provide a `diff-check` action that reads a unified diff,
tracks the new-file line number of every added line, and fails when an added line is exactly a
conflict marker at column 0 (`<<<<<<<`, `=======`, `>>>>>>>` with an optional label). The action MUST
reuse the existing `MARKER` and `CHEVRON` definitions rather than redefining the shape, and MUST report
the offending file path and line number. An added `=======` with no chevron added in the same file is
not a finding (a setext heading), and a path on the dated allowlist is exempt.

WHEN the diff of a PR contains an added line `>>>>>>> 1c88475ea (feat(bots): ...)`
THEN `diff-check` exits non-zero and its output names the file and the line number

#### Scenario: a diff that carries the marker is refused

- **Given** a unified diff whose only change adds `>>>>>>> abc123 (feat(x): y)` to `mk/bots.mk`
- **When** `diff-check` runs over that diff
- **Then** it returns 1 and prints `mk/bots.mk line <n> adds a git conflict marker`
- **Test:** `tests/test_check_conflict_markers.py::test_a_diff_that_adds_a_marker_is_refused`

#### Scenario: a clean diff passes

- **Given** a unified diff that adds ordinary Makefile and markdown lines
- **When** `diff-check` runs over that diff
- **Then** it returns 0 and reports OK
- **Test:** `tests/test_check_conflict_markers.py::test_a_clean_diff_passes_the_merge_time_check`

#### Scenario: a setext heading in a diff is not a conflict

- **Given** a unified diff that adds a bare `=======` line with no chevron in the same file
- **When** `diff-check` runs over that diff
- **Then** it returns 0
- **Test:** `tests/test_check_conflict_markers.py::test_a_setext_heading_added_in_a_diff_is_not_a_finding`

### Requirement: the merge-time check is a wired CI step and the tree gate stays the backstop

`mk/gates.mk` MUST define a `check-pr-conflict-markers` target that invokes the `diff-check` action with
the PR's `PR_BASE`/`PR_HEAD`, and `.github/workflows/ci.yml` MUST run that target in the scope lane for
pull-request runs. `make check-conflict-markers` MUST remain a `ci-unit` step so the rule is enforced
on the landed tree as well.

WHEN the scope lane runs on a pull request
THEN `make check-pr-conflict-markers` is one of its steps and `make check-conflict-markers` still runs in `ci-unit`

#### Scenario: the step is wired to the lane CI runs

- **Given** `.github/workflows/ci.yml` and `scripts/ci_unit.py`
- **When** the wiring guard scans them
- **Then** `check-pr-conflict-markers` appears in the scope lane and `check-conflict-markers` appears in the unit stage
- **Test:** `tests/test_check_conflict_markers.py::test_the_merge_time_check_is_wired_into_the_scope_lane`
