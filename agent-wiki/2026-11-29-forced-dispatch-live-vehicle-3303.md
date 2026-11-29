# A live vehicle turns a forced cap hit into a green skip (#3303, run 46259434168)

**What was verified.** At freshly fetched canonical `main`
`c33b1ed9e2dfe7346098ec792218e2b9d90b619c`, run `46259434168` / job `141335496947`
(head == main) red on a forced owner dispatch for #3302. The dispatcher's own log said
`forced issue #3302 was NOT dispatched: the daily cap is reached (22/3)`, and the decision
step reported `the issue-bot's decision failed (make issue-bot-dispatch rc=2)`. The issue
thread already carried `BOT llgenie-security · working on #3302 · branch
agent/issue-3302-scanner-pin-test` at 11:55Z, and no branch had been pushed yet: there WAS
a vehicle, and only the counter was wrong. 22 was the number of `agent/issue-*` PRs opened
on the UTC day across the fleet, printed against a cap of 3.

**Decision.** A forced dispatch reads the thread BEFORE the cap and accepts three live-vehicle
signals — a pushed `agent/issue-<n>` lane branch, a live `bot-claim:` implementer marker, or a
recent `BOT … working on #<n> · branch <ref>` claim (bounded by the shared claim TTL). With
one, it emits exactly one `skip-reason=live-vehicle` line, returns `action=skipped-forced`
and the workflow exits 0 with `dispatch=false`/`verdict=skipped-forced`. Without one, #3116's
loud refusal remains: one `refusal-reason=cap issue=<n>` line and a nonzero exit. The cap
value stays 3; every dispatch now prints one `cap-state=limit=3 matched=<n> reported=min(n,3)
window=utc-day` line, and human-facing messages never print `22/3`. No second vehicle was
opened for #3302 (the security lane's card `t_7afe3352` is unchanged).

**Proof.** `tests/test_issue_implementer.py` and `tests/test_bot_decision_loudness.py` pin both
directions: the old action=cap shape reddens the workflow step for a forced issue, while the
live-claim shape greens it with the skip verdict; `cap_state(22)` reports `3/3`, not `22/3`.

**Not covered.** No workflow trigger, cap value, guard or merge setting changed. A forced
issue whose vehicle is genuinely absent still fails loudly. Run/gate proof at the final head
is recorded in the finish comment on #3303 and in the PR.
