# bot-claim-make-targets — proposal

Issue: [#5032](https://github.com/asimov-agent/llgenie/issues/5032)

## Why

`scripts/bot_verdict.py` carries three verdict-claim commands — `claim`, `done` and `claim-check`
(issue #3272) — that no `make` target reaches. `mk/bots.mk` exposes only `bot-verdict` (`post`) and
`bot-verdict-read` (`show`). Measured at `origin/main@4f2c6fc030400dde0b2ed3a3fbdb43b04d83145d`,
`python3 scripts/check_wiring.py` reports every script wired to a target CI runs, but the claim
half of `bot_verdict.py` is reachable only as a bare `python3 scripts/bot_verdict.py claim …` line
written into `docs/BOTS.md:1991`. AGENTS.md is explicit: every command a CI workflow runs must be a
make target, and a script invoked bare from a workflow bypasses the gate — so a leg that claims or
releases a verdict runs unreusable, unlintable by the wiring guard, and undocumented in the
make-target census (`make check-docs` covers 415 user-facing targets; these three are not among
them). The consequence measured in #5030 is concrete: the release marker a CI lane writes is the
only way a task-id claim ages, and the writer has no target to call.

## What Changes

- `mk/bots.mk` gains three targets that wrap the existing subcommands, with the same usage-guard
  style as `bot-verdict`: `bot-claim` (`REPO= PR= BOT= VERDICT= [RUN=] [TTL=] [DRY=1]`),
  `bot-claim-release` (`REPO= PR= BOT= [WHAT=] [RUN=] [DRY=1]`) and `bot-claim-check`
  (`REPO= PR= BOT= HEAD= [DRY=1]`).
- Each target names the issue it exists for in its help text, so `make help` and the docs census
  describe it, and the wiring guard can see the script is reachable from a target CI runs.
- `docs/BOTS.md` and the reviewer's reference
  `agents/llgenie-pr-reviever/skills/software-development/llgenie-pr-review/references/verdict-writeback-claim.md`
  present the claim/claim-check/release sequence through the make targets instead of bare
  `python3 scripts/bot_verdict.py …` lines.
- A regression test proves the three targets exist, call `scripts/bot_verdict.py` with the
  documented subcommand, and refuse a missing required argument with the usage line.

## Not covered

- `bot-verdict-done` cannot yet carry the END-state run token: `scripts/bot_verdict.py done` has no
  `--run` argument in `main` (measured at `origin/main@4f2c6fc030400dde0b2ed3a3fbdb43b04d83145d`).
  That pass-through is its own work item,
  [#5034](https://github.com/asimov-agent/llgenie/issues/5034), and it depends on the #5030 lane
  (PR #5033) landing first.
- Wiring the new targets into a workflow lane: no lane is added or re-triggered here (issue #2701
  discipline), and no schedule is created.

## Impact

- Files: `mk/bots.mk`, `docs/BOTS.md`, the reviewer reference file above, `docs/changes.d/`,
  a new test file `tests/test_bot_verdict_targets.py` (5 tests), and an `agent-wiki/` entry.
- Gates: `make lint`, `make check-wiring`, `make check-docs`, `make changes-index`,
  `make openspec-validate NAME=bot-claim-make-targets`.
