# The verdict-release target carries its run token — `make bot-verdict-done … RUN=<id>`

Date: 2026-12-03 · Issue: [#5034](https://github.com/asimov-agent/llgenie/issues/5034) · PR: [#5043](https://github.com/asimov-agent/llgenie/pull/5043)

## What was verified against the spec

`openspec/changes/bot-verdict-run-token/specs/bot-verdict-claim-cycle/spec.md` requires the release
target to forward `RUN=` and to document it. Both are measured by tests in
`tests/test_bot_verdict_targets.py` (9 passed in the `llgenie/test:latest` image):

- the `bot-verdict-done` recipe contains `--run` and its usage line names `RUN=<run or task id>`;
- `RUN=` is conditional (`$(if $(RUN),--run "$(RUN)",)`) so the #5030 recovery path — reading the
  token from the bot's own live claim — stays open when it is omitted;
- a real invocation, `make -s bot-verdict-done REPO=asimov-agent/llgenie PR=1 BOT=llgenie-pr-reviever
  WHAT=done RUN=4242 DRY=1`, prints
  `[bot-verdict] would release PR #1 claim as `llgenie-pr-reviever` with `done` at … (run=4242)`.
  `--dry` never reaches `gh`, so the test is real without being a network test.

Gates on the tree: `make -s lint` OK, `make -s check-wiring` OK, `make -s check-docs` OK,
`make -s changes-index` OK.

## Key decisions

- The token is passed, not inferred. `scripts/bot_verdict.py done` already accepted `--run` and
  defaulted to `held_claim_run()`; the make target was the missing link, so the fix is one `if`
  clause rather than new logic in the script.
- `RUN=` stays optional: a leg that does not know its token keeps the fallback, so no existing
  caller breaks.
- Docs state which token wins, because a nameless release is the failure mode #5034 was filed for.

## Status

Branch `fix/bot-verdict-run-token`. The target, its tests and `docs/BOTS.md` agree with the change;
OpenSpec validates.
