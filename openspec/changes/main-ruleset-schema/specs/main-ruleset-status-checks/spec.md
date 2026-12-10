# Main ruleset status-checks guard

## MODIFIED Requirements

### Requirement: The guard reads the required contexts from the shape a ruleset returns

`check_main_ruleset.py` SHALL read the contexts of the `required_status_checks` rule from
`parameters.required_status_checks`, the array of `{context: ...}` entries GitHub's ruleset API returns,
and SHALL still accept the legacy `parameters.contexts` list so an older fixture or an org-level ruleset
parses. A rule present with an empty context list is the same finding as a rule absent from the rules:
the guard names the missing pinned contexts rather than reporting a clean pass.

#### Scenario: the measured live ruleset reads green

Given a fixture copied byte-for-byte from the live ruleset id 24862727 as measured 2026-12-08, whose
`required_status_checks` parameters carry `required_status_checks: [{context: "guard"}, ...]` covering
every pinned context (`tests/fixtures/main-ruleset-live-shape.json`),
when `check_main_ruleset.py check --fixture` runs,
then it exits 0 and prints every pinned context under `required_status_checks contexts:`.

- **Test:** `tests/test_check_main_ruleset.py::test_live_shape_fixture_is_green` and `::test_required_contexts_reads_the_ruleset_array`

#### Scenario: the legacy contexts spelling still parses

Given a ruleset whose `required_status_checks` parameters list the contexts as `contexts: [...]`
(`tests/fixtures/main-ruleset-covered.json`),
when `required_contexts()` is called on it,
then it returns the same set of contexts the array-shaped fixture returns.

- **Test:** `tests/test_check_main_ruleset.py::test_legacy_contexts_key_still_parses`

#### Scenario: the apply body is a body GitHub accepts

Given any ruleset, when `apply_body()` builds the add-only PUT,
then the `required_status_checks` rule it appends carries `parameters.required_status_checks` as an array
of `{"context": <name>}` entries for every pinned context and never emits a `contexts` key.

- **Test:** `tests/test_check_main_ruleset.py::test_apply_body_emits_the_ruleset_array_shape`

#### Scenario: a rule present with no contexts is still red

Given a ruleset carrying a `required_status_checks` rule whose `required_status_checks` array is empty,
when `check_main_ruleset.py check --fixture` runs,
then it exits non-zero and names every pinned context as not listed.

- **Test:** `tests/test_check_main_ruleset.py::test_empty_array_rule_is_still_red`
