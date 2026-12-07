# Proposal: agent-installer-sha-repin

## Why

`containers/agent/Dockerfile:99` pins `ARG HERMES_INSTALL_SCRIPT_SHA="8d965a522cc93defb2690c3928591fb0a2a8b85e8ed727efe385cf868a89068a"`, while
`curl -fsSL https://hermes-agent.nousresearch.com/install.sh | sha256sum` measured 2026-12-07 on
`origin/main` `2ef29b02c72c2a3982cc3dc4c0b8a850cacd3d8c` returns
`834210f073bf44b46d7831cb909287a5582de9dcad322c76e8fd7a70339faa39`. The gate that exists to catch
this (`make agent-image-installer-sha`, issue #6225) reports the drift, and the unit battery's
`tests/test_agent_image_refresh.py::test_the_pinned_installer_sha_matches_the_bytes_the_url_serves`
fails on every lane that runs it: PRs #6386, #6379 and #6389 are red on `linux / unit` for nothing
in their own diff. GitHub issue: #6392.

## What Changes

- Re-measure the installer the URL serves and write that sha into the Dockerfile pin in the same
  commit, so the agent image builds against bytes the repo has actually seen.
- Keep the detector unchanged: `make agent-image-installer-sha` prints the drift and exits 1, and
  the unit test keeps the contract live so the next upstream move is caught before a build dies.
- Record the landing in the wiki corpus (dated record + `docs/changes.d/` row) so the lane's memory
  carries the measured numbers.

## Impact

The board stops reddening on a stale pin, and the agent image stops failing its verify step an hour
into a build. No interface changes: one ARG value and its proof.
