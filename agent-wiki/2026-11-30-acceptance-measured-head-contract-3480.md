# Acceptance proof heads are now named in the architecture gate contract (#3480)

## What changed

Measured at freshly fetched canonical `origin/main=9879e68cc5d68a00b693bf4aabc84555eaee7259`
(API sha == `git rev-parse origin/main` == clean worktree HEAD at branch creation; AGENTS.md 109563
bytes / 1602 lines / sha256 `24a4d602809cd829fac8c214f963ed95b79754e09cf3f53a200ae8d6c0a48280`,
re-read in that worktree before the first edit). The dispatch anchor
`5aaf45ce99b6db3891d4e8ecfcc4aa736f4e95d9` is its parent, not the tip; the one newer merge is
`9879e68cc` (engine-install inventory gate, #3277).

This doc-only change extends the `check_pr_acceptance.py` clause of the `| Structural gates |` row in
`docs/ARCHITECTURE.md` (line 205 at the measured baseline). Before the edit,
`grep -cE 'MEASURED_AT|_measured_heads|3359|3357|3265' docs/ARCHITECTURE.md` returned `0`: the row
stated only the #3108 ancestor rule, so a reader could not predict how the proof head was chosen.

The row now states, additively in the same cell:

- a command+rc tick with no cited run takes its proof head from a `re-measured at <sha>` /
  `measured at head <sha>` clause (`MEASURED_AT` / `_measured_heads()`), every measured sha must be
  the current head or a verified ancestor or the gate reds with `tick-stale-head-unflagged` naming
  it, and an appended `head=<sha>` / `live_head=<sha>` label is NOT a measurement (issue #3359 at
  `c29efe97416a0b381be4722871fc70a625f94bbd`);
- a run-cited tick judges the cited run's LIVE `head_sha` first, so an appended label cannot carry
  a proof measured elsewhere across a rebase (issue #3357, merge `649216d24`);
- a sha binds as proof only in a structured token (`head=`, `live_head=`, `head:`, `at head <sha>`,
  `rc=<n> <sha>`), never merely by appearing in prose (issue #3265 at
  `d0d2cc7ea7efa14e92641ceed5b1e7b745120737`).

## Why

The row is the written contract a PR author or reviewer reads to predict which acceptance tick is
refused. With only the older sentence, a clause shaped `re-measured at <non-ancestor>: <cmd> rc=0
… head=<current>` reads as accepted while the gate emits `tick-stale-head-unflagged` — the exact
relabelling #3359 added. This is the #3099 / #3483 class: a `change→note` row for the gate change
is not evidence the rule's own governing doc changed. The #3149 amendment to this same row is the
precedent for the shape of the fix.

## Decisions

- Additive only. The #2288 run-conclusion seam, `acceptance_writeback` verdict-ref,
  `review_finalize`, #3108 ancestor rule, #3075 draft-stub refusal and the #1792/#2187/#2267/#2352
  body-gate seams stay verbatim; no gate behaviour, script, test, workflow or agent file is touched.
- The #3357 and #3265 refinements are named in the same edit as #3359, as the audit note on #3480
  requested, so this row does not need a second later issue for the same cell.
- Reference, do not duplicate, the existing dated notes for the three gate changes. The note trio
  here records the documentation change only; `CHANGES.md` is rendered by `make changes-index` from
  its one-row fragment, never hand-edited.
- No OpenSpec change: this is a docs-only wording edit with no product code or gate behaviour. The
  sibling doc vehicles #3491 and #3492 use the same note + fragment shape.
- The prose names the selection clauses, not a total count of gate refusals, so a later legitimate
  addition cannot make the sentence false by addition.

## Verification

- Baseline measured at `9879e68cc` before the first edit: the #3359/#3357/#3265 token counts in
  `docs/ARCHITECTURE.md` were all `0`; the row carried #2288 x2, #3108 x2, and #3075/#2187/#2352/
  #2630 once each.
- After the edit: the new tokens are present in the row and the listed seam tokens keep their
  baseline counts.
- Pre-commit gate battery at the working head, all rc=0 (logs kept on the task): `make -s lint`
  (`LINT OK`), `make -s check-docs` (1098 fragments index every note; census referent `d43b1df8`
  is an ancestor), `make -s check-wiring` (528 documents, 446 targets), `make -s check-pr-authors`,
  `make -s check-issue-bodies`, `make -s check-pr-hygiene`. The same battery is re-run after the
  commit because `change→note` reads the committed diff, and the final head sha plus result are in
  the vehicle PR body.
- `make changes-index` rendered the index from 1098 fragments; the one new 2026-11-30 row was
  inserted at its sorted position and the base's existing 2026-11-29 row ordering was left as it
  was, so the diff carries no unrelated row churn.

Issue #3480 is the only vehicle for this doc gap; no second PR is opened. Closes #3480 on merge.
