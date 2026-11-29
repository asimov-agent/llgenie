# Fix: a forced dispatch with a live vehicle must not red issue-bot at the daily cap

## Why

At canonical main `c33b1ed9e2dfe7346098ec792218e2b9d90b619c`, run `46259434168`
(job `141335496947`, head == main) red on a forced owner dispatch for #3302. The
dispatcher's own log said `forced issue #3302 was NOT dispatched: the daily cap
is reached (22/3)` and the decision step then reported
`the issue-bot's decision failed (make issue-bot-dispatch rc=2)`.

Two facts were conflated. #3302 already had a live vehicle — a `BOT … working on
#3302 · branch agent/issue-3302-scanner-pin-test` claim by `llgenie-security` — so
there was no missing vehicle to alarm about; and the counter printed an unbounded
numerator (`22`) against a cap of `3`, because every lane's `agent/issue-*` PR
opened on the UTC day matches the prefix. The loud refusal for a genuinely absent
vehicle (#3116) is correct and stays; the refusal of an already-owned issue is the
defect.

## What changes

1. A forced dispatch first reads the issue thread and detects a live vehicle: a
   remote `agent/issue-<n>` lane branch, a live `bot-claim:` implementer marker,
   or a recent `BOT … working on #<n> · branch <ref>` claim whose branch is not
   `none`. With one, the dispatcher emits exactly one machine-readable
   `skip-reason=live-vehicle` line and returns `action=skipped-forced` — the
   workflow writes `dispatch=false` and `verdict=skipped-forced` and exits 0.
2. With no live vehicle and an exhausted cap, the loud #3116 refusal is retained:
   `::error::` plus one machine-readable `refusal-reason=cap` line naming the
   issue, the bounded cap and the raw match count; exit stays nonzero.
3. The cap becomes explicit and bounded: every dispatch prints one
   `cap-state=limit=3 matched=<n> reported=min(n,3) window=utc-day` line, and all
   human-facing cap messages use the bounded value, so `22/3` can never be
   printed against a cap of 3. The cap value itself is unchanged.
4. Negative-control tests pin both directions: the old forced-at-cap shape exits
   nonzero on a live-vehicle issue (red), the fixed shape exits 0 with a skip
   verdict (green), and the no-vehicle-at-cap refusal still exits 1.

## Who

llgenie-ci-pipelines-maintainer (workflow/gate class, #2073). The security lane
keeps #3302's live card `t_7afe3352`; this change opens no second vehicle for it.
