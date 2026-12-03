# bot-verdict claim targets (#5032, PR #5035)

## What was verified against the spec

`scripts/bot_verdict.py` has `claim`, `claim-check` and `done` subcommands (issue #3272), but only
`post` and `show` had make targets. Measured at `origin/main@4f2c6fc030400dde0b2ed3a3fbdb43b04d83145d`,
`mk/bots.mk:397-403` exposed `bot-verdict` and `bot-verdict-read` only, and the claim/release sequence
was prose: `docs/BOTS.md:1991-1993` and
`agents/llgenie-pr-reviever/skills/software-development/llgenie-pr-review/references/verdict-writeback-claim.md:14-22`
both wrote `python3 scripts/bot_verdict.py …`. A command no target wraps is invisible to
`make check-wiring`, so the half of the protocol that frees a claim had no usage line and no gate.

## Key decisions

- Targets are named after the existing pair (`bot-verdict`, `bot-verdict-read`):
  `bot-verdict-claim`, `bot-verdict-done`, `bot-verdict-claim-check`, each with the same
  `REPO=`/`PR=` usage-guard style as `bot-verdict-read`.
- `bot-verdict-done` does **not** pass `RUN=`. `scripts/bot_verdict.py done` has no `--run` argument
  in `main` yet — that flag is the #5030 lane (PR #5033). Shipping the pass-through before the flag
  exists would make a documented target fail on its own documented argument, so it is deferred to
  [#5034](https://github.com/asimov-agent/llgenie/issues/5034).
- The OpenSpec change `bot-claim-make-targets` is the checklist of record; the tests in
  `tests/test_bot_verdict_targets.py` read the real tree (recipes, `.PHONY`, the docs prose) and run
  `make -s <target>` with no arguments to prove the usage guard fires.

## Status

`make lint`, `make check-wiring` (542 documents, 532 run in CI), `make check-docs`,
`make openspec-validate NAME=bot-claim-make-targets` and
`pytest tests/test_bot_verdict_targets.py` (5 passed) all exit 0 at the branch head.
