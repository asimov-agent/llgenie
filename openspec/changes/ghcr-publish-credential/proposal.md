## Why

Three lanes still log in to GHCR with the Actions job token, the credential refused
`permission_denied: write_package` for a package that does not exist yet (issue #5006). They write
existing packages today, so the failure is latent until a new engine or agent image name appears
(issue #6564).

## What Changes

- `publish-agent-image.yml`, `engine-build.yml` and `registry-liveness.yml` log in with
  `secrets.BUMP_TOKEN` as `github.repository_owner`, and fail on an empty secret.
- `scripts/check_workflows.py::check_ghcr_publish_credential` (inside `make check-workflows`)
  reports every GHCR login's credential and fails RED on a job-token publish leg; `ci.yml` and the
  scanner lane carry recorded exemptions, and a stale exemption fails.

## Impact

Affected spec: `ghcr-publish`. Affected: three workflows, one gate, their tests.
