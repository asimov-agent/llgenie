# Verdict write-back claim specification

## ADDED Requirements

### Requirement: a trusted write-back is announced on the PR before it starts
The reviewer lane SHALL post a `bot-claim:` marker on the PR before beginning a
trusted-verdict write-back. The marker SHALL name the reviewer bot, the timestamp,
the `verdict` work, a `ttl=` deadline and the run/task id holding the claim. The
human-readable comment carrying it SHALL state that other bots must leave the head
alone for the window. When the verdict is written or abandoned, the lane SHALL post
a `bot-done:` release naming the same bot.

#### Scenario: no claim, no write-back
- GIVEN a PR whose thread has prose `BOT · working on #N` but no `bot-claim:` from the reviewer
- WHEN the write-back gate runs at the judged head
- THEN the gate exits non-zero and no verdict is written back

#### Scenario: the release frees the PR
- GIVEN a live `bot-claim:` followed by a `bot-done:` from the same bot
- WHEN a write-back is attempted at that head
- THEN the gate exits non-zero until a fresh claim is posted

#### Scenario: the deadline frees the PR
- GIVEN a claim whose `ttl=` window has elapsed at the current clock
- WHEN the write-back gate runs
- THEN the gate exits non-zero with the expiry; a dead marker cannot park the PR

### Requirement: the head is re-measured at write time
The gate SHALL read the PR's current `headRefOid` and SHALL refuse the write-back
when it differs from the head the verdict was measured at, with a note telling the
reviewer to post a head-correction and wait for a fresh run at the live head.

#### Scenario: rebase lands mid-write-back
- GIVEN a live claim at head `A` and a PR now at head `B`
- WHEN the gate re-measures `headRefOid`
- THEN it exits non-zero with a head-correction note; prose from head `A` is never re-pinned onto `B`

#### Scenario: another bot's claim is not this reviewer's cover
- GIVEN a live `bot-claim:` from `rebase-bot` and none from `llgenie-pr-reviever`
- WHEN the reviewer's write-back gate runs at the same head
- THEN it exits non-zero; a claim is the statement of one bot and does not transfer

### Requirement: the producer and the gate share one marker shape
`scripts/bot_verdict.py` SHALL be the single producer of the claim and release
markers and the single reader of them for the write-back gate. The `run=` slot
SHALL accept a numeric Actions run id or a task id such as `t_85e4f6f2`. The module
SHALL NOT edit `scripts/bot_claims.py` (sibling issue #3270) and SHALL NOT open the
run-liveness probe that `scripts/claim_reader_guard.py` fences (issue #799).

#### Scenario: round trip
- GIVEN a marker written by the `claim` command with `ttl=45m run=t_85e4f6f2`
- WHEN the gate parses it
- THEN bot, stamp, `verdict` work, ttl and run/task id all survive the round trip
