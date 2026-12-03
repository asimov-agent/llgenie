# bot-verdict-run-token — the release target carries the END-state run token

Issue: [#5034](https://github.com/asimov-agent/llgenie/issues/5034)

## Why

`scripts/bot_verdict.py done` accepts `--run` and stamps the release marker with
`run=<token>` (#5030), but the make target that calls it - `make bot-verdict-done` - has no `RUN=`
variable. The recipe is:

```
python3 scripts/bot_verdict.py done --repo "$(REPO)" --pr "$(PR)" $(if $(BOT),...) $(if $(WHAT),...) $(if $(DRY),--dry,)
```

so the token is always recovered by re-reading the comment thread (`held_claim_run`), and a leg
that never posted its own claim - or a claim whose marker the reader cannot parse - releases with
no end state at all. The help line says the deferral outright: "carrying the END-state run token is
#5034". The caller knows the run/task id it held the claim under; making it pass it is one `if`
clause, and it removes the only case where a release lands nameless.

## What Changes

- `make bot-verdict-done` gains `RUN=<run or task id>`: the recipe forwards `--run` when it is set,
  and the usage line names it.
- When `RUN=` is absent the behaviour is unchanged - `scripts/bot_verdict.py done` still reads the
  token from the bot's own live claim (#5030), so no caller is broken.
- `docs/BOTS.md` shows `RUN=` in the release invocation and states which token wins.
- `tests/test_bot_verdict_targets.py` proves the target forwards `--run` and that
  `make bot-verdict-done ... RUN=<id> DRY=1` prints the release with `run=<id>` - a real invocation,
  no mock, no network (`--dry` never reaches `gh`).
