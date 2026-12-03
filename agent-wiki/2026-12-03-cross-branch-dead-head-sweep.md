# Cross-branch dead-head sweep on the zero-job clock (issue #5055, PR #5058)

## What was verified

Measured on 2026-12-03 from the workflow-runs API (500 rows, `engine-build`, workflow id 395994204):
**98 dispatches sit `pending`/`queued` with zero jobs**, and the split is by branch head, not by age:

| branch | live head | queued dispatches on superseded heads |
|---|---|---|
| `fix/engine-base-tags-internal-only` (PR #5048) | `c6ab46b688ce` | `453f9edbc4` x22, `7a9f9399f8` x19 |
| `fix/base-image-digest-pins` (PR #5013) | `1586f700173b` | `e8676e4f27` x18, `c45b707ff7` x12, `8de22dc66d` x1 |
| live heads | — | `c6ab46b688ce` x14, `1586f700173b` x12 |

72 of the 98 are dead: they were dispatched by a push that replaced their head sha, and they are
parked on the **other** PR's branch. PR #5056 (issue #5053) teaches a trigger run to expire dead heads
of *its own* branch, so a trigger run can never reach them — the queue stays starved until GitHub
decides to retire the runs. The same head has already proven the cost: 8 dispatches at `c6ab46b688ce`
between 13:13:28Z and 13:18:03Z concluded `failure` with zero jobs instantiated (check suite
127416038354 created 13:13:28Z, concluded 13:13:30Z), which reddens the PR lane and burns a full CI
cycle.

## Key decisions

- The sweep lives in the watchdog, not in `engine-build.yml`: the workflow definition at the head is
  byte-identical to `main`, so the failure is queue volume, not a workflow difference.
- `dead_head_rows` is a **pure predicate** so the rule is testable without GitHub: a row is dead when
  its branch has an open PR and its head sha differs from that PR's live head. Age plays no role —
  superseded means dead immediately.
- A branch with **no open PR** is deliberately out of scope: main/schedule pushes have no live head to
  compare against, and merged-branch dispatches belong to main's own re-pin wave (#1410/#2600).
- Every cancel goes through `cancel_stranded`, so the existing safety gate is reused rather than
  restated: a dispatch that did get jobs is skipped (#1822/#1823), a cancel racing a conclusion is
  `already` (#2600), only a real failure is a `DELIVERY FAILED` exit 3 (#294).
- `SWEEP=1` is opt-in on the make target; the CI lane passes it, and the lane already holds
  `actions: write` from issue #2600.

## Status

Gates run before push: `pytest tests/test_check_zero_job_pending.py -q` (27 passed, 7 new),
`make lint`, `make check-wiring`, `make check-workflows`, `make check-docs`,
`make openspec-validate NAME=cross-branch-dead-head-sweep`, `make lane-preflight`. The live proof —
the pending count falling after the clock fires — is read on `main` after merge.
