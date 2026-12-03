# Tasks

- [ ] 1. Give `DONE_RE` the optional `run=<token>` group (shared `RUN_TOKEN` grammar) and make `done_comment()` emit it from its `run_id` argument or from `GITHUB_RUN_ID`.
- [ ] 2. Add `closed_runs(comments)` as the single reader of published end states, and release a claim in `_decide()` when its run token is closed by a `bot-done` stamped at or after the claim — before any board or run probe.
- [ ] 3. Extend `run_is_live()` with the `comments` seam: published end state answers `False` with no sqlite opened, otherwise the board read stays and stays `None` when the board cannot answer.
- [ ] 4. Make `scripts/bot_verdict.py` publish the end state it owns: `done_marker(..., run=)` plus `held_claim_run()` so `done` stamps the token of the claim it closes, and a `--run` override.
- [ ] 5. Regression tests for both CI-side shapes (published release with a live-status board present, nothing published with no board), the legacy marker, the re-claim ordering guard, and the reviewer leg's release carrying its claim's token.
- [ ] 6. Docs: `docs/BOTS.md` marker grammar, the reviewer's `verdict-writeback-claim.md` reference, an `agent-wiki/` entry naming the issue and PR, and a `docs/changes.d/` fragment.
- [ ] 7. Verify at the changed head with no gate weakened: `python -m pytest tests/test_bot_claims.py tests/test_bot_verdict.py`, `make lint`, `make check-claim-reader`, `make check-docs`, `make check-wiring`, `make check-workflows`, `make openspec-validate NAME=task-claim-end-state`, `make lane-preflight`.
