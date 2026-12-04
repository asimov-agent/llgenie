## ADDED Requirements

### Requirement: A step that comments on a pull request declares the pull-requests scope

The write-scope roster SHALL include every workflow step whose make target posts a comment to a
**pull request** through `gh issue comment`, and that step's job or workflow SHALL declare
`pull-requests: write`. `issues: write` alone SHALL NOT be treated as sufficient for a comment
addressed to a pull request, because `gh` delivers it through the GraphQL `addComment` mutation on
the pull-request node.

#### Scenario: The stalled-job watchdog has no pull-requests scope

- **Given** `.github/workflows/zero-job-pending.yml` runs `make check-stalled-jobs FILE=1 CANCEL=1`
- **When** its effective permissions lack `pull-requests: write`
- **Then** the roster test fails and names the workflow, the job and the make target

#### Scenario: The scope is declared

- **Given** the same workflow declares `pull-requests: write` in its top-level `permissions:` block
- **When** `pytest tests/test_bot_write_tokens.py -q` runs
- **Then** the stalled-jobs step passes the scope assertion
- **Test:** `tests/test_bot_write_tokens.py::test_every_writing_step_has_the_permission_it_uses`

#### Scenario: The comment credential stays repository-scoped

- **Given** the stalled-jobs step is handed a credential
- **When** the roster checks it
- **Then** it is `${{ github.token }}`, never the owner PAT
- **Test:** `tests/test_bot_write_tokens.py::test_every_issue_writing_step_uses_the_repo_scoped_token`
