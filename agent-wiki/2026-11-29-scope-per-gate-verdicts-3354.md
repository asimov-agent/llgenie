# One published verdict per scope gate (issue #3354)

## Finding

At `origin/main b6b4043090925d2132e16da9e016feda9588e539` (2026-11-29Z),
`.github/workflows/scope.yml` ran ten `make check-*` gates as sequential steps of ONE `scope` job.
GitHub publishes one check-run per job, so `gh pr view <n> --json statusCheckRollup` exposed a single
`scope=FAILURE` row. Reading 19 red PRs from their own job logs (job head sha == PR `headRefOid`)
showed four DIFFERENT failing gates behind that row: 15 `check-pr-acceptance`, 2 `check-pr-closing`,
1 `check-pr-acceptance-body`, 1 `check-pr-openspec-change` (#3340, job `141415478202`). The same
head's live rollup confirmed no per-gate rows. #3352 had reported "20/20 missing OpenSpec change"
for the same PRs; only 1 of 20 actually failed that gate. A board-wide reader could not route a red
without opening every job log.

## Change

`scripts/ci_scope.py` gains `gate_check_run_payload()`, `gate_verdict_payloads()` and
`publish_gate_verdicts()` behind `make publish-scope-gates`. The last step of `scope.yml` writes the
captured step outcomes into a `gate=outcome` file and publishes one `scope/<gate>` check-run per gate,
each with the gate name, run id and head sha in its output, plus `details_url` back to the run.
Job-level `checks: write` is added to `scope` only; the top-level read scopes are repeated.

The ten gates, their order and their blocking semantics are UNCHANGED. Each gate step gets
`continue-on-error: true` solely to CAPTURE its outcome; the publisher exits 1 when any outcome is
`failure`, so the aggregate `scope` row still fails exactly as before, and a gate that never ran is
published as `skipped`, never as a green it did not prove. A fork PR's read-only token cannot post
check-runs; posting is best-effort and the gate verdict is still enforced by the exit status. No new
required-check or ruleset name is introduced — the ten names are informational verdicts beside the
unchanged `scope` rollup.

## Proof

`tests/test_ci_scope.py` derives the gate list from `scope.yml` (a SUBSET check, so adding a gate is
publishable without editing the test) and asserts every gate has a publication line. The negative
control was EXECUTED, not described: removing the `check-pr-openspec-change` printf line made the
guard red naming that gate; restoring it made the suite green. A swapped `GATE_CONCLUSIONS` label
was likewise shown to red naming `check-pr-acceptance`. The blocking control asserts the publisher
returns 1 on a failed gate and 0 when all pass.

## Scope

Corrects the gate-contract/visibility defect only. It does not touch a product gate, does not tick
an acceptance criterion, does not merge or arm anything, and does not rebase another lane's PR.
#3352 remains the mitigation for PRs already red; #3354 is the root contract fix.

## Evidence

`origin/main b6b4043090925d2132e16da9e016feda9588e539`, 2026-11-29Z; 19 open PRs' statusCheckRollup
and their own `ci-scope` job logs; issue #3354 audit comment at `eb79335c549574e3866e3967cf112799e99cfa56`.
