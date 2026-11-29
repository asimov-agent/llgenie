# inflight-verdict-claim

## ADDED Requirements

### Requirement: the claim record can represent an in-flight reviewer verdict

The claim marker MUST accept a `verdict` work value and a reviewer identity spelled `pr-reviever`
(the live profile `llgenie-pr-reviever` minus its prefix, never renamed). `claims()` MUST parse that
marker with its own `ttl=` and `run=` terms, and the human sentence published with the marker MUST
name the state as a verdict rather than a gerund.

WHEN a reviewer publishes a verdict claim on a PR
THEN a reader can see both that a verdict is in flight and how long it may take.

#### Scenario: a verdict claim round-trips its own terms

- **Given** a `bot-claim: pr-reviever … verdict ttl=240m run=327001` marker
- **When** `claims()` parses the comment and `claim_comment()` publishes the same state
- **Then** the parsed claim has `work=verdict`, its own 240-minute TTL and its own run id, and the
  published sentence says "writing a verdict"
- **Test:** `tests/test_bot_claims.py::test_a_live_verdict_claim_is_not_released_while_a_rebase_lands`

### Requirement: a live verdict claim holds the PR for every reader but the reviewer

`occupied()` MUST return a live verdict claim to a reader other than the reviewer and MUST NOT
release it while a rebase lands. It MUST release on the reviewer's `bot-done:`, on the announced TTL
expiry, or when the named run is no longer live — the same liveness rule as every other claim. An
unreadable run state MUST NOT release it, and the reviewer MUST NOT be locked out of her own subject.

WHEN a rebase reader checks a PR whose verdict is still in flight
THEN it stands down until the verdict is concluded, expired, or its run ends.

#### Scenario: a verdict-gated claim is not released while a rebase lands

- **Given** a live `verdict` claim from `pr-reviever` with a fake `gh` reporting its run in progress
- **When** the rebase-bot reader calls `occupied()`
- **Then** a reason naming `pr-reviever` is returned and `released()` says nothing
- **And** the reviewer's own `bot-done:` releases the claim
- **Test:** `tests/test_bot_claims.py::test_a_live_verdict_claim_is_not_released_while_a_rebase_lands`
