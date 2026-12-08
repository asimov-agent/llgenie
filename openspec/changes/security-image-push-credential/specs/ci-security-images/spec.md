# Spec delta: ci-security-images

## ADDED Requirements

### Requirement: the scanner publish authenticates with a credential that can write the package

The `security-images.yml` build job MUST authenticate to GHCR with the owner PAT
(`secrets.BUMP_TOKEN`) — the credential the repository already uses to land publishes — and MUST pass
that same credential to `make ci-security-images` as `GHCR_TOKEN`. The job MUST NOT publish with the
Actions job token (`secrets.GITHUB_TOKEN`), because that token is refused
`permission_denied: write_package` for a package that does not yet exist, which wedges the lane on
every schedule (issue #5006).

The push-check verdict MUST name the credential it probed, so a refusal is attributable.

#### Scenario: the login step carries the owner credential

- **Given** `.github/workflows/security-images.yml`
- **When** its `build` job's `docker login ghcr.io` step is read
- **Then** the token piped in is `secrets.BUMP_TOKEN` and the user is the repository owner
- **Test:** `tests/test_scanner_images.py::test_security_images_publishes_with_the_owner_credential`

#### Scenario: the make step gets the same credential it logged in with

- **Given** the `make ci-security-images` step of `security-images.yml`
- **When** its env is read
- **Then** `GHCR_TOKEN` is `secrets.BUMP_TOKEN`, not `secrets.GITHUB_TOKEN`
- **Test:** `tests/test_scanner_images.py::test_security_images_publishes_with_the_owner_credential`

#### Scenario: the push-check names the credential it probed

- **Given** `scripts/ci_images.py::pushcheck` with `GHCR_TOKEN` set
- **When** it prints its verdict
- **Then** the line names the environment variable the credential came from
- **Test:** `tests/test_ci_images_pushcheck.py::test_pushcheck_names_the_credential_it_probed`
