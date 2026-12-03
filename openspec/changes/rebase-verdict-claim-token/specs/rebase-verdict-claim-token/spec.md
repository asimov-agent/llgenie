# Spec Delta: rebase-verdict-claim-token

## ADDED Requirements

### Requirement: The verdict consumer shall read the claim with the producer's run-token grammar

`scripts/rebase_bot_sweep.py` SHALL parse the `run=` token of a verdict claim with the shared
`scripts/bot_claims.py::RUN_TOKEN` grammar, not a local decimal-only spelling, so every run token
the producer can publish — a decimal workflow run id or a kanban task id such as `t_8d737592`
(issue #3358) — is readable back by the rebase lane. The parsed run value SHALL be kept as an
opaque string, since a kanban id is not a number.

#### Scenario: a task-id verdict claim defers the rebase

- **Given** a behind PR whose thread carries `<!-- bot-claim: llgenie-pr-reviever <at> verdict ttl=45m run=t_8d737592 -->`
- **And** settled green checks
- **When** the rebase sweep judges that PR
- **Then** the PR is deferred with `deferred=#<pr>`, the reason names the holder, and no rebase is chosen

#### Scenario: a decimal verdict claim still defers the rebase

- **Given** the same PR with `run=327001` instead of a task id
- **When** the rebase sweep judges that PR
- **Then** it is deferred exactly as the task-id case is

#### Scenario: a foreign `bot-done` never releases either shape

- **Given** a live verdict claim (task-id or decimal)
- **And** a `<!-- bot-done: rebase-bot <at> rebased -->` from a different bot
- **When** `live_verdict_holder` is read
- **Then** it returns the reviewer's bot for both shapes

#### Scenario: the claim releases on the reviewer's own done, its TTL, or an ended run

- **Given** a live verdict claim
- **When** the reviewer's own `bot-done` lands, the announced TTL elapses, or the run is read as ended
- **Then** `live_verdict_holder` returns None for both token shapes, and the next sweep rebases the PR
