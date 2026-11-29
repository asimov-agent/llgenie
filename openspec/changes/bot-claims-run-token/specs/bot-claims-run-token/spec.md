# bot-claims-run-token

## ADDED Requirements

### Requirement: run= accepts the id shapes the fleet actually emits

The claim marker's `run=` token MUST accept one opaque token of `[A-Za-z0-9_.-]+`: a decimal
workflow run id and a kanban id such as `t_8d737592` are both legal, and `run=` remains optional
so a legacy marker still parses. `claims()` MUST preserve the token as a string; it MUST NOT
coerce it to an integer. The same token grammar MUST be used by `CLAIM_RE`, `DEFER_RE`,
`claim_comment()` and `defer_comment()` so a published marker is always readable back.

WHEN a reviewer publishes a verdict claim with a kanban run id
THEN a reader sees `work=verdict`, the announced TTL, and the run token verbatim.

#### Scenario: a kanban run id round-trips through claim_comment -> claims -> occupied

- **Given** a verdict claim published with `run_id='t_8d737592'`
- **When** `claim_comment()` writes the marker and `claims()`/`occupied()` read it
- **Then** the marker contains `run=t_8d737592`, the parsed run is the string `'t_8d737592'`,
  and a rebase reader is held while that run is live
- **Test:** `tests/test_bot_claims.py::test_a_live_verdict_claim_is_not_released_while_a_rebase_lands`

#### Scenario: a decimal run id still works

- **Given** a verdict claim published with `run_id=327001`
- **When** the marker is parsed
- **Then** it carries `run='327001'` and the same liveness/release behaviour as before
- **Test:** `tests/test_bot_claims.py::test_a_live_verdict_claim_is_not_released_while_a_rebase_lands`

### Requirement: a run token cannot break out of the marker

Widening `run=` MUST NOT let a writer inject whitespace, a second marker, or a `bot-done:` line
through the token. Both writers MUST reject anything that is not exactly one allowlisted token
with `ValueError`.

#### Scenario: a token with comment punctuation is refused

- **Given** `run_id='t_1 --> <!-- bot-done: x 2026-11-29T00:00:00Z'`
- **When** `claim_comment()` or `defer_comment()` writes a marker
- **Then** it raises `ValueError` and no marker is published
- **Test:** `tests/test_bot_claims.py::test_a_run_token_cannot_break_out_of_the_marker`

### Requirement: a defer marker is deduped by its token, not by int()

`surface_deferrals()` MUST compare the `run=` token of a `bot-defer` marker as a string, so a kanban
id dedupes instead of crashing the sweep. Decimal tokens MUST keep their current dedupe behaviour.

#### Scenario: a kanban defer token is not reposted

- **Given** a `bot-defer` marker published with `run=t_8d737592`
- **When** the rebase sweep reads that PR's comments in the same run
- **Then** it posts no second defer marker
- **Test:** `tests/test_rebase_bot_sweep.py::test_a_kanban_run_token_dedupes_a_deferral_marker`

### Requirement: releasing a claim does not depend on the id shape

`occupied()`, `released()` and `run_is_live()` MUST apply the same rule to a kanban run id and a
decimal run id: a live run holds, an unreadable state never releases, a `bot-done:` marker or TTL
expiry releases, and a run the injected probe reports as finished releases with a reason naming
the run token.

#### Scenario: a concluded run releases either shape

- **Given** a live verdict claim for each token shape and an `is_live=` probe reporting it finished
- **When** a rebase reader calls `occupied()` and `released()`
- **Then** the subject is free and the reason names `run <token> is no longer running`
- **Test:** `tests/test_bot_claims.py::test_a_live_verdict_claim_is_not_released_while_a_rebase_lands`
