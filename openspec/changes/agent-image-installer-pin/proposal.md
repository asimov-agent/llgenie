## Why

The agent image installs the Hermes CLI by fetching `https://hermes-agent.nousresearch.com/install.sh`
over an unversioned URL and verifying it against `ARG HERMES_INSTALL_SCRIPT_SHA` (issue #2958). The
pin ages silently: on `main` run 47613313178 (2026-12-06T05:29:27Z) the Dockerfile stage failed with
`install script content drift: sha256 8d965a52... != pinned c73dad4d...`, `make publish-agent-image`
(mk/images.mk:17) exited 2, and the two issue-bot runs that followed (47614778907, 47614779184) died
at `make agent-image-source-check` because the published `:latest` image is the last one built
before the drift. Nothing in the repo could see the pin had aged until an hour-long build died on
it.

## What Changes

- Re-pin `ARG HERMES_INSTALL_SCRIPT_SHA` to the installer measured on 2026-12-06
  (`8d965a522cc93defb2690c3928591fb0a2a8b85e8ed727efe385cf868a89068a`).
- ADD `make agent-image-installer-sha`: measure the bytes the pinned URL serves against the pin,
  print the verdict, exit 1 on drift (issue #6225).
- ADD the pre-build step to `publish-agent-image.yml` so the lane fails in seconds, not after a
  60-minute build.
- Pin the behaviour with tests, including the live measurement against the real URL.

## Impact

- Affected capabilities: the agent image publish lane, the CI gate surface.
- Affected code: `containers/agent/Dockerfile`, `scripts/ci_images.py`, `mk/images.mk`,
  `Makefile` (`.PHONY`), `.github/workflows/publish-agent-image.yml`,
  `tests/test_agent_image_refresh.py`, `README.md`, `docs/BOTS.md`, `agent-wiki/`.
- No new dependency, no schema change, no engine touched.
