## ADDED Requirements

### Requirement: A workflow `name:` is read as GitHub parses it

The shared YAML scalar decoder SHALL mirror GitHub's handling of a top-level plain scalar: a `#`
preceded by whitespace SHALL end an unquoted value, and a `#` inside single or double quotes SHALL
remain literal. Every reader of a workflow `name:` (`workflow_names`, `poster_workflows`, the
`workflow_run.workflows:` roster reader and the coverage gate) SHALL use that one decoder, so the
guard's name for a workflow SHALL equal the name GitHub reports for it.

- **When** a top-level `name:` value is read by any of those consumers,
- **Then** every consumer SHALL see the same parsed string, and a key recorded under GitHub's
  parsed name SHALL be recognised by the roster guard.

#### Scenario: An unquoted issue reference in a name is a comment

- **Given** a workflow declaring `name: a-bot — waits on the producer (issue #1633)` with no quotes
- **When** the guard reads that workflow's name
- **Then** it reads `a-bot — waits on the producer (issue`, matching GitHub's parsed name, and a
  roster key recorded under that parsed name is accepted
- **Test:** `tests/test_workflows_valid.py::test_a_bare_hash_comment_and_a_quoted_hash_are_read_as_github_reads_them`

#### Scenario: A quoted issue reference in a name stays literal

- **Given** a workflow declaring `name: "a-bot — waits on the producer (issue #1633)"`
- **When** the guard reads that workflow's name
- **Then** it reads the full quoted string including `#1633`, matching GitHub's parsed name
- **Test:** `tests/test_workflows_valid.py::test_a_bare_hash_comment_and_a_quoted_hash_are_read_as_github_reads_them`

#### Scenario: Every shipped workflow matches its YAML parse

- **Given** every file under `.github/workflows/` in this repository
- **When** the gate reads each file's top-level `name:` with `workflow_names()`
- **Then** each returned name equals the `name:` value a YAML parser reads from that file, and the
  count of mismatches against `GET /actions/workflows/<file>` is zero at the measured sha
- **Test:** `tests/test_workflows_valid.py::test_every_workflow_name_is_the_one_github_parses`; live
  measurement: `python3 scripts/check_workflows.py check` plus the `gh api` per-file name read used
  in the issue's Technical section

### Requirement: The roster guard still refuses a genuinely stale key

The exemption/coverage check SHALL keep reporting `workflow-run-exemption-stale` and
`workflow-run-uncovered` when a recorded key names a string that is not any workflow's parsed
`name:`. Accepting the GitHub-parsed spelling SHALL NOT make the guard accept an arbitrary key.

- **When** a roster or exemption key names a string that no workflow in the tree declares,
- **Then** the coverage gate SHALL report the stale key and the uncovered workflow, never accept it
  as a spelling variant.

#### Scenario: A pre-fix full-string key is stale on the fixed tree

- **Given** an exemption key carrying the old untruncated `... (issue #1633)` while the workflow's
  parsed name is `... (issue`
- **When** the gate evaluates that key and then the key carrying the parsed name
- **Then** the old key is reported as `workflow-run-exemption-stale` and the parsed name is accepted
  with no other finding
- **Test:** `tests/test_workflows_valid.py::test_a_pre_fix_full_string_exemption_is_stale_but_the_parsed_name_is_accepted`
