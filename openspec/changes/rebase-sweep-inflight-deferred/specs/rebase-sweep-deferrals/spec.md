## ADDED Requirements

### Requirement: An in-flight pass-over is a named, durable deferral

When a PR is skipped because its checks are still running, the rebase sweep SHALL append its number
to `deferred`, print `deferred=#<n>`, and give the PR one `bot-defer` marker per run on its own
thread. The marker SHALL NOT be a `bot-claim` (a postponed rebase holds nothing), and no push SHALL
be decided from the state measured during the pass-over: the next decision SHALL re-measure the
live branch before it rebases. A PR whose checks are green on that next decision SHALL be selected.
A PR that is genuinely fresh SHALL NOT appear in `deferred` or receive a marker. (`rebase_bot_sweep`,
issue #3257)

#### Scenario: Checks in flight defer with a name and a record

- **WHEN** the fake `gh pr checks` reports `IN_PROGRESS` for a behind PR
- **THEN** stdout carries both a `checks in flight` pass-over reason and a `deferred=#<n>` line,
  and exactly one `<!-- bot-defer: rebase-bot … run=… -->` comment is posted on that PR

#### Scenario: Settled checks are selected on the next decision with a live measurement

- **WHEN** the same PR's checks later report `SUCCESS` and the sweep is asked again
- **THEN** the sweep selects it for rebase and re-reads the live `compare` staleness before the
  decision; the deferral lists are empty

#### Scenario: A fresh PR is never deferred

- **WHEN** one PR is `CLEAN`/fresh and another has checks in flight
- **THEN** only the in-flight PR is named in `deferred=#` and marked; the fresh PR is untouched

### Requirement: The tracker record survives a failed drain

The tracker record step SHALL run under `if: always()` so every collected deferral line reaches
issue #2652 even when the drain fails. It SHALL remain silent only when the decision crashed
before producing any outputs, and then SHALL emit a warning instead of recording zeros.
(`rebase-bot.yml`, issue #3257)

#### Scenario: A failed drain still posts every line

- **WHEN** the drain picks six PRs, rebases one, and collects two in-flight deferral lines
- **THEN** the record step runs and posts `dispatched=6 rebased=1 deferred=2` with both
  `- PR #<n>: …` lines

#### Scenario: A crashed decision is not recorded as zeros

- **WHEN** the drain exported no `rebased` output at all
- **THEN** the record step warns that a crashed decision is not recorded as zeros and posts nothing
