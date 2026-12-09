# conflict-marker-gate

## MODIFIED Requirements

### Requirement: the gate flags a tracked file that carries a conflict marker at any indentation

`scripts/check_conflict_markers.py` MUST scan every file git tracks and report each file that
contains a line whose **stripped** content is exactly `<<<<<<<`, `=======` or `>>>>>>>` (with an
optional trailing label), at any leading indentation. A marker embedded in a longer line (prose or
a string literal that merely contains the characters) MUST NOT be a finding. A line of exactly
seven equals that underlines a non-blank line (a markdown setext heading) MUST NOT be counted as a
marker line, and a file whose only marker-shaped line is such a heading MUST NOT be a finding, since
a real conflict brings a chevron. Findings MUST be reported as
`path: conflict marker on line(s) N` — path and line numbers only, never file content.

WHEN a tree contains a Makefile recipe line `\t>>>>>>> 1c88475ea (...)`
THEN `check` exits non-zero and names that file and line number

#### Scenario: an indented marker inside a recipe is a finding

- **Given** a tree whose `mk/bots.mk` carries `>>>>>>> 1c88475ea (...)` indented one tab on line 3
- **When** `scripts/check_conflict_markers.py check` runs over it
- **Then** it exits 1 and names `mk/bots.mk` and `line(s) 3`
- **Test:** `tests/test_check_conflict_markers.py::test_an_indented_marker_in_a_recipe_is_a_finding`

#### Scenario: a marker inside a fenced snippet is a finding

- **Given** a markdown file whose fenced code block contains an indented `<<<<<<< HEAD` line
- **When** the gate runs
- **Then** it exits 1 and names that file
- **Test:** `tests/test_check_conflict_markers.py::test_a_marker_inside_a_fenced_block_is_a_finding`

#### Scenario: prose that contains the characters is not a marker

- **Given** a document with the sentence `a lone <<<<<<< in prose is not a merge conflict`
- **When** the gate runs
- **Then** it exits 0, because the marker-shaped text is not the whole line
- **Test:** `tests/test_check_conflict_markers.py::test_prose-containing-chevrons-is-not-a-finding`

#### Scenario: a setext heading is still not a conflict

- **Given** a markdown file whose only marker-shaped line is a bare `=======` under a heading
- **When** the gate runs
- **Then** it exits 0, because a real conflict brings a chevron
- **Test:** `tests/test_check_conflict_markers.py::test_a_setext_heading_is_not_a_conflict`

#### Scenario: a separator left behind after the chevrons are stripped is a finding

- **Given** a file containing `<<<<<<< HEAD`, some lines, `=======`, more lines, `>>>>>>> abc`
- **When** the gate runs
- **Then** it exits 1 and lists every marker line in that file, including the separator
- **Test:** `tests/test_check_conflict_markers.py::test_a_full_conflict_block_lists_every_marker_line`

#### Scenario: the exception allowlist still governs a file that must carry a marker

- **Given** a fixture file that carries a marker and a dated allowlist entry naming it
- **When** the gate runs
- **Then** it exits 0, and an entry whose file no longer carries a marker still fails as stale
- **Test:** `tests/test_check_conflict_markers.py::test_a_dated_exception_exempts_its_file`

### Requirement: the diff-side gate refuses an added marker at any indentation

`diff-check` MUST apply the same stripped-line rule to every added line of the PR's own diff, so an
added indented marker is refused before the squash lands.

WHEN a diff adds a line `    >>>>>>> abc123 (feat(x))`
THEN `diff-check` exits non-zero and names the file and the line the marker would land on

#### Scenario: an added indented marker is refused before merge

- **Given** a patch whose added line 12 of `docs/GUIDE.md` is an indented `>>>>>>>` marker
- **When** `scripts/check_conflict_markers.py diff-check --diff-file <patch>` runs
- **Then** it exits 1 and names `docs/GUIDE.md line(s) 12`
- **Test:** `tests/test_check_conflict_markers.py::test_a_recipe_marker_added_in_a_diff_is_refused`
