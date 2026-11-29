# approval-verdict-deciding-run-3174 — spec of record

## ADDED Requirements

### Requirement: the deciding run is verified at the judged head

`scripts/auto_merge.py` MUST NOT use `GITHUB_RUN_ID` as the run that decided/judged a tree in the
APPROVED review body or in the merge announcement. When a deciding run id is supplied it MUST be
read from the triggering `workflow_run` (`github.event.workflow_run.id`) and MUST be verified as a
`completed`/`success` Actions run whose `head_sha` equals the reviewed/merged head before it is
cited. An id that fails that check MUST NOT appear as a cited run.

#### Scenario: the workflow forwards the green CI run
- **WHEN** `auto-merge.yml` fires on a green `workflow_run` completion and forwards
  `DECIDING_RUN_ID` to `make auto-merge`
- **THEN** the APPROVED body and the merge announcement cite that id, and `gh api
  repos/<repo>/actions/runs/<cited-id>` shows `head_sha == the PR head`, `conclusion == success`

#### Scenario: the only available run names another tree
- **WHEN** the environment carries an approving workflow's own run id (`GITHUB_RUN_ID`) at the base
  head and the supplied deciding id is absent or unverifiable at the reviewed head
- **THEN** neither posted record cites that id, and the text says no single deciding CI run is
  available instead of claiming the run is green

### Requirement: the recheck path resolves or omits

With no forwarded run id (scheduled recheck or local `make auto-merge`), the script MUST either
resolve a concluded-green `pull_request` run at the judged head from the Actions API or omit the
run claim; it MUST NOT substitute the runner's own run id.

#### Scenario: a concluded-green run exists at the head
- **WHEN** the recheck path reads `actions/runs?head_sha=<head>` and a completed-success run at that
  head has an id
- **THEN** the posted record cites that id and the head still matches

### Requirement: behaviour is pinned by a negative control

A unit test MUST fail on the pre-fix tree with the old `GITHUB_RUN_ID` body and pass on the fixed
tree, and the existing citable-verdict regex test MUST keep passing.

#### Scenario: proving the guard catches the bug
- **WHEN** the new test runs with the fix stashed and then restored
- **THEN** the violation count goes from at least one failure to zero, without changing the gate
