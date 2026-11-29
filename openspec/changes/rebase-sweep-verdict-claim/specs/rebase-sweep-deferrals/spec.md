## ADDED Requirements

### Requirement: A live reviewer verdict is in-flight work for the rebase sweep

When a PR carries a live `bot-claim <bot> … verdict` marker on its own thread, the rebase sweep
SHALL treat it as in-flight work even when every CI check is settled, and SHALL NOT choose a rebase
push while that claim holds. The claim SHALL be live until that same reviewer posts `bot-done`, the
TTL announced in its marker expires, or its recorded run ends; another bot's `done` SHALL NOT
release it. Run liveness SHALL be read only through `bot_claims.run_is_live` (issue #799).
(`scripts/rebase_bot_sweep.py`, issue #3271)

#### Scenario: Settled green checks do not override a live verdict

Given a behind PR whose checks report `SUCCESS` and whose thread carries a live `pr-reviever`
verdict claim on the current head,
When  the sweep judges the open PRs,
Then  it selects no PR for rebase, prints a pass-over naming the verdict holder, and appends the PR
to `deferred` so a `deferred=#<n>` line reaches the tracker.

- **Test:** `tests/test_rebase_bot_sweep.py::test_a_live_verdict_claim_defers_the_rebase_and_names_the_holder`

#### Scenario: Only the verdict's own holder can release it

Given a live verdict claim by `pr-reviever`,
When  another bot posts `bot-done`, or the reviewer posts its own `bot-done`, or the claim's TTL
expires, or its run is no longer live,
Then  only the reviewer's own `done`, the announced TTL, or the dead run releases the claim; the
foreign `done` leaves it in flight.

- **Test:** `tests/test_rebase_bot_sweep.py::test_a_verdict_claim_releases_only_on_the_reviewers_done`

#### Scenario: The PR is eligible again once the verdict is done

Given the same PR whose verdict claim now carries the reviewer's own `bot-done`,
When  the sweep judges it again,
Then  it selects the PR for rebase on a freshly measured head, with neither `verdict_deferred` nor
`deferred` retaining the PR.

- **Test:** `tests/test_rebase_bot_sweep.py::test_the_pr_becomes_eligible_again_after_the_verdict_is_done`

### Requirement: The verdict deferral is named and durable, and is not a claim

For each PR deferred on account of a verdict, the sweep SHALL post exactly one `bot-defer` marker
per run on that PR's thread, using the shared `bot_claims.defer_comment` helper with work value
`verdict`. The marker SHALL name the verdict holder and SHALL NOT be a `bot-claim`, so a postponed
rebase locks nobody; a repeat decision in the same run SHALL NOT post a second marker.
(`scripts/rebase_bot_sweep.py`, issues #3271, #3257)

#### Scenario: One deduped, non-claiming deferral marker names the holder

Given a live verdict claim by `pr-reviever` and the run id exported by the workflow,
When  the sweep CLI defers that PR,
Then  exactly one `<!-- bot-defer: rebase-bot … verdict run=… -->` comment is posted on the PR,
its prose names `pr-reviever`, and `bot_claims.occupied()` finds no claim in it.

- **Test:** `tests/test_rebase_bot_sweep.py::test_a_live_verdict_claim_defers_the_rebase_and_names_the_holder`
