# Tasks: agent-image-cli-pin

- [x] Drop `docker.io` from the agent image's apt install list and copy the CLI + buildx plugin from a pinned `docker:29.10.1-cli` stage (verified: `grep -c docker.io containers/agent/Dockerfile` = 0, two `COPY --from=docker:29.10.1-cli` lines)
- [x] Pin the test image's CLI stage to the same explicit version (verified: `grep -c 'docker:29.10.1-cli' containers/test/Dockerfile` = 2)
- [x] Add `tests/test_agent_cli_pin_5862.py` covering the three spec scenarios (verified: pytest tests/test_agent_cli_pin_5862.py rc=0, 3 passed)
- [x] Write the dated `agent-wiki/` note and the `docs/changes.d/` row, regenerate `CHANGES.md`, and pass `make check-docs` (verified: rc=0)
- [x] Run `make lint`, `make openspec-validate NAME=agent-image-cli-pin` and `make lane-preflight` on the tree (verified at the head named in the PR body's proven clauses)
