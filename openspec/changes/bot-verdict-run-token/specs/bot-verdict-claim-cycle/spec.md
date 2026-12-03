## ADDED Requirements

### Requirement: The verdict-release target forwards the END-state run token

`make bot-verdict-done` SHALL accept `RUN=<run or task id>` and forward it to
`scripts/bot_verdict.py done --run`, so the `bot-done:` release names the run whose claim it
closes. The usage line the target prints when a required argument is missing SHALL name `RUN=`.

**Test:** `tests/test_bot_verdict_targets.py::test_the_done_target_forwards_the_run_token`

#### Scenario: RUN= is given

- **WHEN** `make bot-verdict-done REPO=<owner/repo> PR=<n> RUN=<id> DRY=1` is run
- **THEN** the printed release line carries `run=<id>`

#### Scenario: RUN= is omitted

- **WHEN** `make bot-verdict-done REPO=<owner/repo> PR=<n> DRY=1` is run
- **THEN** the recipe passes no `--run` flag, and `scripts/bot_verdict.py done` falls back to
  reading the token from the bot's own live claim (#5030)

#### Scenario: the required arguments are still required

- **WHEN** `make bot-verdict-done` is run with no `REPO` or no `PR`
- **THEN** the target exits non-zero printing its usage line, which names `RUN=`

### Requirement: The release token is documented in the bot docs

`docs/BOTS.md` SHALL show the release invocation with `[RUN=<run-or-task-id>]` and state that an
explicit `RUN=` wins over the recovered claim token.

**Test:** `tests/test_bot_verdict_targets.py::test_docs_show_the_run_token_on_the_release`

#### Scenario: a reader follows the docs

- **WHEN** a leg reads the claim-cycle block in `docs/BOTS.md`
- **THEN** it sees `make bot-verdict-done ... [RUN=<run-or-task-id>]` and the sentence naming which
  token the release carries
