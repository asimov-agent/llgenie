# Proposal: acceptance-run-proof-measured-head-3357

## Why

Issue #3357. At freshly fetched canonical `origin/main=e42b613640d1b3f9fe2e9f8f9b271e39cc00453c`
(AGENTS.md 109563 bytes / 1602 lines), the failing job's own log for PR #3340 at head
`ecbe463b851f` (scope job `141423385386`, run `46287485399`) reads:

`acceptance item 1 … is - [x] and its (proven: …) names head(s) 6a03, none equal to the current head ecbe463b851f or an ancestor of it (#2288/#3108). Re-measure at the live head or flag it in the marker.`

The run-cited branch of `acceptance_verdict()` (`scripts/check_pr_acceptance.py:618-708`) takes
`named` from **every** hex token in the marker except run ids. A criterion that cites a green run
measured at a non-ancestor head and appends `live_head=<current-head>` therefore satisfies
`_proven_head_current(named, …)` and emits no finding. Measured locally at this sha with
`acceptance_verdict()` and a run lookup returning `("completed", "success", "a"*40)` at
`rev_sha="f"*40`: `findings: []`. The same laundering is pinned as *correct* behaviour by
`tests/test_check_pr_acceptance.py:1036`
(`test_tick_stale_proven_but_ref_names_the_live_head_is_clean`). This is the run-cited half of the
#3359 class: the command+rc half is being fixed in PR #3394, whose own note states "the run-cited
path is untouched".

## What Changes

- In the run-cited branch only, derive the proof head from the cited run's **actual** head
  (`head_sha` from the live `gh api` lookup) and from an explicit `measured at <sha>` /
  `re-measured at head <sha>` clause. A bare `head=<sha>` / `live_head=<sha>` label is a label,
  never a measurement.
- Keep the current-head and verified-ancestor cases green (#3108), keep a genuinely red cited run
  blocking (`tick-cites-red-run`, #2288), keep unreadable/unfinished runs unchanged, and keep the
  command+rc branch exactly as it is (PR #3394 owns that branch).
- Update `test_tick_stale_proven_but_ref_names_the_live_head_is_clean` into a negative control that
  reds on the laundered marker; add green controls for a run measured at the live head, at an
  ancestor, and for an explicit measured-at clause.
- Add a dated `agent-wiki/` note, its `docs/changes.d/` row and the `CHANGES.md` index row, and
  validate through the OpenSpec CLI.

## Impact

- Affected spec: `acceptance-evidence` — ADDED requirement: run-cited proof heads come from the
  measured run/measurement clause, not an appended label. This refines scenario
  "a stale head is flagged by naming the live head alongside it" of
  `acceptance-evidence-honesty`: "names" means a measurement clause or the run's own head, not a
  label pasted after the fact.
- Affected code: `scripts/check_pr_acceptance.py`, `tests/test_check_pr_acceptance.py`, this change,
  the dated note and index rows.
- Out of scope: #3394's command+rc fix, reviewer write-back markers, PR-body ticks, the 18 PRs whose
  stale proofs must be re-measured by their owners, and every other gate. No gate is weakened, no
  acceptance box is hand-ticked, no PR is rebased or merged by this change.
