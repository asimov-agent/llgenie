# tasks — bot-claim-make-targets (#5032)

- [x] Add `bot-verdict-claim`, `bot-verdict-done`, `bot-verdict-claim-check` to `mk/bots.mk`, each with a usage guard and a `## ` help line naming the subcommand it calls.
- [x] Point `docs/BOTS.md` and the reviewer's `verdict-writeback-claim.md` reference at the targets instead of the bare `python3 scripts/bot_verdict.py …` lines.
- [x] Add `tests/test_bot_verdict_targets.py` proving the targets exist, call the right subcommand, forward the optional flags, fail on a missing required argument, and that the prose no longer calls the script bare.
- [x] Render the changes fragment (`make -s changes-index`) and record the landing in `agent-wiki/`.
- [x] Verify locally: `make lint`, `make check-wiring`, `make check-docs`, `make openspec-validate NAME=bot-claim-make-targets`, and `pytest tests/test_bot_verdict_targets.py` all exit 0.
