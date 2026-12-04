# The tick audit reads proof, not punctuation (#3425)

**Issue:** [#3425](https://github.com/asimov-agent/llgenie/issues/3425)
**OpenSpec change:** `audit-ticks-proof-scope` (capability `acceptance-evidence`)

## What was verified

`make audit-ticks` (#2288, #2631) counted any `run=<digits>` on a ticked criterion as a
cited proof (`RUN_RE.findall(line)`). Two closed issues with correctly-proven criteria
were flagged stale anyway: #3358 AC2 quotes `run=327001` as the expected output of the
code under test, and #2665 AC3 names `run=42608937982` as the lane's *first red* while
its unblock condition is recorded in the proof marker.

`scripts/audit_acceptance_ticks.py` now extracts cited run ids only from the
`(proven: ...)` marker segment (`proof_run_ids`); inline-code quotes and
red-labelled mentions are narrative, not proof; legacy marker-less ticks fall back to
the whole line. Regression fixtures cover both false-red shapes and both negative
controls (proven marker citing only failures still stale; legacy whole-line tick still
stale). Measured 2026-12-05 on the live corpus at the fix head: 465 ticked criteria
cite proof runs, 0 stale, 164 superseded, `make -s audit-ticks` exits 0 — with no edit
to the two issue bodies.

PR: [#5900](https://github.com/asimov-agent/llgenie/pull/5900).
