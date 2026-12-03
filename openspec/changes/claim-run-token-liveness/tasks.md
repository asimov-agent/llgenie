# Tasks: claim-run-token-liveness

- [x] Add the board branch to `scripts/bot_claims.py::run_is_live`: decimal token -> GitHub probe
  (unchanged), non-decimal token -> `task_is_live()` on `HERMES_KANBAN_DB`.
- [x] Measure the three board states with the unchanged decision logic: a `done` task releases,
  a `running` task holds, a missing/unreadable board returns `None`.
- [x] Prove the regression fails on the pre-fix tree: the same task-id claim, inside its TTL, with
  a terminal board status, still reads as held.
- [x] Add the tests to `tests/test_bot_claims.py` covering terminal, running, missing-board, and
  the decimal token that must not open the board.
- [x] State the rule in `docs/BOTS.md` and sync issue #5027's body to it.
- [x] Run the gates at the head and record the proofs: `make lint`, `make check-claim-reader`,
  `make check-docs`, `make changes-index`, `make check-wiring`,
  `make openspec-validate NAME=claim-run-token-liveness`, `make -s lane-preflight`.
