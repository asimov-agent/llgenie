## ADDED Requirements

### Requirement: Publishing legs log in to GHCR with the owner PAT

WHEN a workflow leg logs in to GHCR to publish THEN it SHALL use `secrets.BUMP_TOKEN`, guard against
an empty secret, and `make check-workflows` SHALL fail when a non-exempt leg uses the job token.

#### Scenario: a job-token leg is refused by the gate

- **Given** a workflow logging in to GHCR with `secrets.GITHUB_TOKEN`, directly or through an env var
- **When** the credential gate reads it
- **Then** it reports a finding naming the secret
- **Test:** `tests/test_workflows_valid.py::test_a_publish_leg_on_the_job_token_is_a_violation`

#### Scenario: the owner PAT passes

- **Given** a workflow logging in with `secrets.BUMP_TOKEN`
- **When** the gate reads it
- **Then** there is no finding
- **Test:** `tests/test_workflows_valid.py::test_a_leg_on_the_owner_pat_passes`

#### Scenario: exemptions are recorded and cannot rot

- **Given** one exempt workflow on the job token and one already on the PAT
- **When** the gate reads them
- **Then** only the stale exemption is reported
- **Test:** `tests/test_workflows_valid.py::test_a_recorded_exemption_passes_and_a_stale_one_fails`

#### Scenario: the shipped lanes use the PAT

- **Given** the committed workflows
- **When** the gate reads them
- **Then** it is clean and the three lanes of the issue log in with the PAT
- **Test:** `tests/test_workflows_valid.py::test_every_ghcr_login_in_this_repository_is_the_owner_pat_or_recorded`
