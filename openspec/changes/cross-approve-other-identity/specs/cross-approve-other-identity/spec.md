# cross-approve-other-identity

## ADDED Requirements

### Requirement: A concluded-green pull request is approved by the other repo identity

The recheck sweep SHALL approve a concluded-green, review-blocked pull request as the identity that did not open it. A pull request opened by `andyholst` is approved as `asimov-agent`. A pull request opened by `asimov-agent` is approved as `andyholst`. The token SHALL NOT be printed. An `APPROVER_TOKEN` that is already set SHALL be left unchanged. A token that answers as the same account as the merge token SHALL be refused.

#### Scenario: the other identity is selected

- **GIVEN** the active login is `andyholst` and `APPROVER_TOKEN` is unset
- **WHEN** `fill_cross_approver` runs
- **THEN** `APPROVER_TOKEN` is the `asimov-agent` token and the log does not contain that token
- **Test:** `tests/test_cross_approve.py::test_fill_cross_approver_sets_the_other_token_and_does_not_print_it`

#### Scenario: a preset token is kept

- **GIVEN** `APPROVER_TOKEN` is already set
- **WHEN** `fill_cross_approver` runs
- **THEN** it does not call `gh auth token`
- **Test:** `tests/test_cross_approve.py::test_fill_cross_approver_leaves_a_preset_token`

#### Scenario: the same account is refused

- **GIVEN** the token fetched for the other login answers as the merge token
- **WHEN** `fill_cross_approver` runs
- **THEN** `APPROVER_TOKEN` stays unset
- **Test:** `tests/test_cross_approve.py::test_fill_cross_approver_refuses_a_token_that_is_the_same_account`

### Requirement: The host sweeper is the entry point

`make auto-merge-recheck CROSS=1` SHALL export `CROSS_APPROVE=1` for the recheck. The planner prompt SHALL run `cross_approve_recheck.sh` and SHALL say that `andyholst` and `asimov-agent` approve each other's concluded-green pull requests. The skill `llgenie-cross-approve` SHALL say a queued or red head is not approved.

#### Scenario: the prompt and the make target name the handoff

- **GIVEN** the versioned sweeper prompt, the script, the skill, and `mk/bots.mk`
- **WHEN** they are read
- **THEN** the prompt names both identities and the script, and `mk/bots.mk` contains `CROSS_APPROVE` and `CROSS=1`
- **Test:** `tests/test_cross_approve.py::test_the_sweeper_prompt_script_and_skill_name_the_other_identity`

#### Scenario: cross-approve is opt-in

- **GIVEN** `CROSS_APPROVE` is unset
- **WHEN** `recheck` runs
- **THEN** it does not call `fill_cross_approver`
- **AND** when `CROSS_APPROVE=1` it does
- **Test:** `tests/test_cross_approve.py::test_recheck_calls_fill_only_when_cross_approve_is_set`
