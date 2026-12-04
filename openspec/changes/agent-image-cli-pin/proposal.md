# Change: pin the agent image's docker CLI to an explicit upstream version

Issue: #5871 (root cause of the 44 open `GO-2026-…` advisories, e.g. #5865)

## Why

`containers/agent/Dockerfile` gets the docker CLI from the Ubuntu `docker.io` deb, which is built with
Go 1.24.4. Grype reports that stack as 44 HIGH advisories against `agent:latest`, and no dependency
pin in the repository can move it — the findings are unfixable from the lanes that file them.

## What changes

- The agent image copies `docker` and the `docker-buildx` plugin from a version-pinned
  `docker:29.10.1-cli` stage and drops `docker.io` from the apt install list.
- The test image moves from the floating `docker:29-cli` tag to the same explicit version, so both
  images carry the same CLI.
- A test pins the shape: no distro deb, an explicit version tag, and the agent and test images naming
  the same version.

## Impact

- Affected specs: `agent-image-pinning` (ADDED requirement)
- Affected code: `containers/agent/Dockerfile`, `containers/test/Dockerfile`,
  `tests/test_agent_cli_pin_5862.py`
- No new make targets; the existing `make agent-image` / `ci-images` lanes rebuild and republish the
  content-hash tag, and the daily scan closes the advisory loop per #2706.
