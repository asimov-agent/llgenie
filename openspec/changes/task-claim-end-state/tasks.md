# Tasks

- [x] 1. Give `DONE_RE` the optional `run=<token>` group (shared `RUN_TOKEN` grammar) and make `done_comment()` emit it from its `run_id` argument or from `GITHUB_RUN_ID`.
- [x] 2. Add `closed_runs(comments)` as the single reader of published end states, and release a claim in `_decide()` when its run token is closed by a `bot-done` stamped at or after the claim — before any board or run probe.
- [x] 3. Extend `run_is_live()` with the `comments` seam: published end state answers `False` with no sqlite opened, otherwise the board read stays and stays `None` when the board cannot answer.
- [x] 4. Make `scripts/bot_verdict.py` publish the end state it owns: `done_marker(..., run=)` plus `held_claim_run()` so `done` stamps the token of the claim it closes, and a `--run` override.
- [x] 5. Regression tests for both CI-side shapes (published release with a live-status board present, nothing published with no board), the legacy marker, the re-claim ordering guard, and the reviewer leg's release carrying its claim's token.
- [x] 6. Docs: `docs/BOTS.md` marker grammar, the reviewer's `verdict-writeback-claim.md` reference, an `agent-wiki/` entry naming the issue and PR, and a `docs/changes.d/` fragment.
- [x] 7. Verify at the changed head with no gate weakened: `python -m pytest tests/test_bot_claims.py tests/test_bot_verdict.py -q` rc=0 (60 passed), `make lint` rc=0, `make check-claim-reader` rc=0, `make check-docs` rc=0, `make check-wiring` rc=0, `make check-workflows` rc=0, `make changes-index` rc=0, `make openspec-validate NAME=task-claim-end-state` rc=0, `make lane-preflight` OK, `make test-unit` rc=0.
