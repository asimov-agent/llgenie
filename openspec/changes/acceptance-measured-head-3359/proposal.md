# Proposal: acceptance-measured-head-3359

## Why

Issue #3359. At canonical `origin/main=bcd262254b3bc72ee082e3d59ef5e738014b0256`
(AGENTS.md 109563 bytes / 1602 lines), `scripts/check_pr_acceptance.py` selected the head of a
command+rc `(proven: …)` tick with `GIT_SHA.finditer(ref)` over the WHOLE marker. A marker that
said `re-measured at <old-sha>` but appended `head=<current-sha>` therefore went green although
the command never ran at the current head. The tester's hermetic control at PR #3345 / issue #3337
showed 0 findings as posted and 5 `tick-stale-head-unflagged` findings with only the label removed.

## What Changes

- Add `MEASURED_AT` and `_measured_heads()` and use them in the no-run stale-head branch of
  `acceptance_verdict()`: only the sha a `re-measured at <sha>` / `measured at <sha>` clause names
  is the measured head; an appended `head=<sha>` / `live_head=<sha>` is a label, not evidence.
- Require EVERY measured sha in a marker to be the current head or a verified ancestor, preserving
  the #3108 ancestor rule and never weakening non-ancestor rejection (#2288/#3108).
- Keep the historical `(proven: <command> rc=<n> <sha>)` shape unchanged when no measured clause
  exists, and keep the separate run-cited escape hatch unchanged.
- Correct the gate's finding text: it must tell producers to re-measure, not to append a head label.
- Add behaviour tests and an executed negative control (pre-fix script: 2 failures; restored
  script: 95 passed).

## Impact

- Affected spec: `acceptance-evidence` (ADDED requirement: measured-head selection; labels are not
  measurements).
- Affected code: `scripts/check_pr_acceptance.py`, `tests/test_check_pr_acceptance.py`, this change,
  the dated note and its index row.
- Out of scope: the run-cited `live_head=` escape hatch, the reviewer's write-back markers (#3289),
  PR-body ticks and every other gate. No gate is weakened, no box is hand-ticked.
