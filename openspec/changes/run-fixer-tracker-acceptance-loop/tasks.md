# run-fixer-tracker-acceptance-loop — Tasks

Issue: [#3402](https://github.com/asimov-agent/llgenie/issues/3402)

- [x] 1. `scripts/check_pr_acceptance.py`: add `GATE_OWN_FIXING_CI` and have
      `_requires_own_gate_verdict()` honour it, so run-fixer tracker self-CI criteria are
      `gate-circular` (non-blocking), not `acceptance-unchecked`. No bare "guard" is trapped.
- [x] 2. `tests/test_check_pr_acceptance.py`: pin the two exact #3402 reactor criteria as
      `gate-circular`, plus the over-breadth control (a non-gate job stays `acceptance-unchecked`).
      Sabotage proof: with the fix stashed the new test fails
      (`['acceptance-unchecked', 'acceptance-unchecked']`); restored it passes (93 passed).
- [x] 3. `docs/BOTS.md`: the `check-pr-acceptance` states paragraph names the run-fixer self-CI
      shape as a second wording of `gate-circular`.
- [x] 4. `agent-wiki/2026-11-30-run-fixer-tracker-acceptance-loop-3402.md` + its `docs/changes.d`
      row and rendered `CHANGES.md`: the dated change note.
- [x] 5. Gates green at the fix head: `make lint`, `make check-wiring`, `make check-docs`,
      `make openspec-validate NAME=run-fixer-tracker-acceptance-loop`, `make openspec-tasks-check`,
      the acceptance module tests, `make lane-preflight`, `make check-pr-acceptance` on the PR body.
- [x] 6. One atomic commit, one ready-for-review PR (never a draft) closing #3402 with the
      `AGENTS:` / `BASE:` stamp, `Issue:` / `Fix:` / `Benefit:` / `Technical:` fields, and honest
      evidence-backed ticks on the issue's own criteria; no merge, no push to main.
