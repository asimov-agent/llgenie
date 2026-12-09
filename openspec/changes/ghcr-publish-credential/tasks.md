## Tasks

- [x] Switch the three legs to `secrets.BUMP_TOKEN` with an empty-secret guard.
- [x] Add `check_ghcr_publish_credential` to `scripts/check_workflows.py` and `findings()`.
- [x] Update the tests that pinned the job token and add the gate tests.
- [x] Record the change in `agent-wiki/` with its `docs/changes.d/` row; run `make lane-preflight` and the targeted pytest modules green.
