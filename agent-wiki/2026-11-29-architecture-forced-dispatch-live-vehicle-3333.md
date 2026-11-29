# 2026-11-29 — the architecture map states the post-#3305 forced-dispatch contract (#3333)

Measured at freshly fetched `origin/main` `1acfd50fed43a33eb56b4696eea28287d019a415` (AGENTS.md
re-read there: 109563 bytes / 1602 lines). `docs/ARCHITECTURE.md` still taught the pre-#3305
forced-pick rule in two rows:

```text
docs/ARCHITECTURE.md:207   issue_implementer.py cell (Bots and automation group)
docs/ARCHITECTURE.md:1249  issue-bot.yml workflow row
```

Both said a pinned `FORCE_ISSUE` dispatch onto a collision was "naming the skip `branch-exists`"
and "refuses even a pinned `FORCE_ISSUE` dispatch ... before the claim comment". At that baseline
`grep -c 'branch-exists' docs/ARCHITECTURE.md` returned 2 and
`grep -cE 'live-vehicle|skipped-forced' docs/ARCHITECTURE.md` returned 0.

Commit `b6b3d02e6` (#3305) had already changed the shipped path: `live_vehicle()` in
`scripts/issue_implementer.py:367-381` reads three signals — `_remote_lane_branches` (a pushed
`agent/issue-<n>…` ref), `_fresh_fleet_claim` (a recent `BOT … · working on #… · branch …`
comment), and `bot_claims.occupied` (a live `bot-claim:` implementer marker) — and a forced pin
onto any live vehicle now prints one `skip-reason=live-vehicle issue=<n> vehicle=<…>` line,
returns `action=skipped-forced`, emits `verdict=skipped-forced` + `dispatch=false` in
`.github/workflows/issue-bot.yml:178-182`, exits 0, while only a genuinely ABSENT vehicle at the
3/day cap fails loud with `refusal-reason=cap`. `branch-exists` now names only the automatic
picker's exhausted-pool case (`scripts/issue_implementer.py:551-556`). `docs/BOTS.md:442` already
stated the new rule; the two governing rows in the architecture map did not.

At this fix head those two clauses are corrected in place: both rows state the green
`skip-reason=live-vehicle` / `verdict=skipped-forced` contract and all three live-vehicle signals,
and `branch-exists` survives only where it is still true — the automatic-pick exhausted case,
citing #2671 for that half and #3305 for the forced half. `docs/BOTS.md:442` is byte-identical.
No gate, script, test, workflow, `mk/`, `agents/` or openspec file changed; the prose was wrong,
not the picker. The PR closes #3333.
