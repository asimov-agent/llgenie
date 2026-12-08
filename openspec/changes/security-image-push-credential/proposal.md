# Proposal: publish the scanner images with the credential that can write them

## Why

`security-images.yml` publishes the scanner images with the Actions **job** token. For every
package that token has already created, GHCR answers `202` to the push-check; for a package that
does not yet exist it answers `403 permission_denied: write_package`. Syft's content-hash tag
`1844da087d23` is therefore never published, and the lane is red on every scheduled run — main run
48087487125 (2026-12-08T14:56Z) fails on exactly that line. Issue #5006 recorded the same refusal
on run 46754808092 and left the question open: *which principal may create a package under
`asimov-agent/llgenie`?*

Measured on 2026-12-08 against `main` `2bd3162c3`: the owner credential (the PAT behind
`secrets.BUMP_TOKEN`, the one the repository already uses to land merges and engine images)
answers `202 the credential may push` for `agent`, `grype`, `syft` and a brand-new package name.
The job token does not. So the fix is not a registry permission change — it is a credential switch
the workflow can make itself.

## What changes

- The `build` job of `security-images.yml` logs in to GHCR with `secrets.BUMP_TOKEN` and authenticates
  as the repository owner, and passes that same credential as `GHCR_TOKEN` to `make ci-security-images`.
- `scripts/ci_images.py::pushcheck` names the credential it probed in its verdict line, so a refusal
  says *which* token was refused.
- `tests/test_scanner_images.py` pins the credential instead of the job token, so the leg cannot be
  silently reverted.

## Not covered

- Whether `publish-agent-image.yml`, `engine-build.yml` and `registry-liveness.yml` (which also log in
  with `secrets.GITHUB_TOKEN`) need the same switch: filed as its own issue, linked from the PR.
