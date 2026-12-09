# Spec Delta: proof-patch-id

## ADDED Requirements

### Requirement: A proof may bind to the lane's change instead of a commit sha

WHEN a ticked criterion's `(proven: ...)` clause names `at patch <id>`,
THEN `check-pr-acceptance` SHALL treat the proof as current exactly when `<id>` (at least 12
characters) is a prefix of the patch-id of the head's change over `origin/main`, and SHALL report
`tick-stale-head-unflagged` otherwise; a cited commit still present in the checkout SHALL be
current when its own change has the live patch-id.

#### Scenario: the lane is rebased onto a moved main

Given a lane whose proof binds to its patch-id,
And main moved and the lane was rebased so its commit sha changed,
When the acceptance verdict judges the proof at the rebased head,
Then no stale-head finding is reported.

- **Test:** `tests/test_check_pr_acceptance.py::test_a_patch_bound_proof_survives_a_rebase_of_the_same_change`

#### Scenario: the old commit is still present

Given the pre-rebase commit is still in the object store,
When a proof cites its sha,
Then the proof is current because its change has the live patch-id.

- **Test:** `tests/test_check_pr_acceptance.py::test_a_sha_proof_from_before_the_rebase_is_current_while_the_object_exists`

#### Scenario: the change itself moves

Given a proof bound to a patch-id,
When the lane's own change is edited,
Then the proof is reported as `tick-stale-head-unflagged`.

- **Test:** `tests/test_check_pr_acceptance.py::test_a_patch_proof_goes_stale_when_the_change_itself_moves`

#### Scenario: a short token

Given a token shorter than 12 characters,
When it is compared with the live patch-id,
Then it never binds a proof.

- **Test:** `tests/test_check_pr_acceptance.py::test_a_short_patch_token_never_binds_a_proof`

#### Scenario: the lane prints its patch-id

Given a lane with a change over `origin/main`,
When `check_pr_acceptance.py patch-id` runs (`make lane-patch-id`),
Then it prints the id a clause binds with `at patch <id>`.

- **Test:** `tests/test_check_pr_acceptance.py::test_the_cli_prints_the_patch_id_a_clause_binds`
