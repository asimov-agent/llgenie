# Tasks: agent-installer-sha-repin

- [x] 1. Measure the served installer: `curl -fsSL https://hermes-agent.nousresearch.com/install.sh | sha256sum`.
- [x] 2. Write the measured sha into `ARG HERMES_INSTALL_SCRIPT_SHA` in `containers/agent/Dockerfile`.
- [x] 3. Prove the pin: `make -s agent-image-installer-sha` rc=0 and `pytest tests/test_agent_image_refresh.py -q` rc=0.
- [x] 4. Wiki record + `docs/changes.d/` row, `make changes-index` and `make check-docs` rc=0.
- [x] 5. Gate sweep at the head: `make lint`, `make check-wiring`, `make check-workflows`, `make openspec-validate NAME=agent-installer-sha-repin`, `make lane-preflight`.
