# Tasks

- [x] Add `RUN=` to the `bot-verdict-done` help line, usage guard and recipe in `mk/bots.mk`.
- [x] Show `[RUN=<run-or-task-id>]` in the claim-cycle block of `docs/BOTS.md` and state which token the release carries.
- [x] Extend `tests/test_bot_verdict_targets.py`: the done recipe forwards `--run`; a real `make -s bot-verdict-done REPO=… PR=1 RUN=4242 DRY=1` prints `run=4242`; the usage line names `RUN=`.
- [x] Run the unit file for the targets in the `llgenie/test:latest` image and confirm it passes.
- [x] Run `make -s lint`, `make -s check-wiring`, `make -s check-docs` and `make -s changes-index`.
- [x] Add the `agent-wiki/2026-12-03-bot-verdict-run-token.md` note and its `docs/changes.d/` fragment (same name).
- [x] Validate the change: `make openspec-validate NAME=bot-verdict-run-token` exits 0.
- [x] Run `make -s lane-preflight` on the committed tree and confirm `preflight: OK`.
