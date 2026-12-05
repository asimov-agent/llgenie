# The vehicle leg counts only the lanes the verdict judges (issue #5913)

## What was verified against the spec (`openspec/changes/vehicle-verdict-denominator/`)

- **The leg reuses the roster, it does not invent a list.** `scripts/audit_acceptance_ticks.py`
  imports `judged_workflows` from `scripts/verdict_roster.py` (the same #2116 roster
  `data/verdict-roster.json` records: judged = `ci.yml`/`CI`; not judged = `scope.yml`,
  `holds.yml`, `engine-build-pr-trigger.yml`). `judged_denominator()` returns that set, or
  `None` when the roster cannot be read — a leg that cannot name its denominator narrows
  nothing.
- **Attribution comes from the check row itself.** `_head_check_rows()` now returns the raw
  newest-attempt rows (not just name/conclusion), and `head_run_names()` reads
  `gh api repos/<repo>/actions/runs?head_sha=<head>` once per head so `row_workflow()` can
  resolve each row's run id from its Actions link. A row with no link, or a run absent from
  the head's run list, is counted as a finding: the narrowing never hides a red it cannot
  attribute.
- **Off-roster reds are kept, not dropped.** `vehicle_census()` returns `{"red": …,
  "unjudged": …, "unreadable": …}`; `audit()` stores `vehicle_unjudged` in the roster and
  prints "red lanes outside the verdict roster (demoted, not findings): N check(s) across M
  vehicle(s)". Only `red` drives the exit code.
- **Tests pin the shape.** `tests/test_audit_acceptance_ticks.py` gains five cases: the
  denominator equals `verdict_roster.judged_workflows(REPO)` and excludes
  `engine-build-pr-trigger`; an engine-lane red at a closing head is demoted and the sweep
  exits 0; a `CI` red at the same head is still a vehicle finding (exit 1); an unattributed
  red is never dropped; an unreadable roster narrows nothing. 23 tests pass in the file.

## Live census

`make audit-ticks` over the closed-issue corpus, measured at the branch head (see the
PR body for the numbers).

## Decisions

- "Not judged" is a property of the roster, so a lane added to the verdict roster changes the
  vehicle denominator in the same change — no second list to drift.
- Unattributed red stays a finding (fail-closed), because a leg that guesses "outside the
  denominator" is the same leg that could hide a real red CI-adjacent lane.
- No gate, tick or test is weakened: the vehicle leg keeps its semantics, it just measures the
  set the merge gate measures.
