# run-fixer-tracker-acceptance-loop

## ADDED Requirements

### Requirement: the acceptance gate recognises the run-fixer tracker's self-CI criterion shape as `gate-circular`

`make check-pr-acceptance` (`scripts/check_pr_acceptance.py`) MUST, in addition to the existing
gate-footprint match (`check-pr-acceptance`, `check-pr-acceptance-form`, `ci-verdict`,
`ci-scope-decision`, `guard job`, `judge job`), classify a criterion as `gate-circular` (distinct,
non-blocking) when it uses the run-fixer reactor's self-CI wording: "green in the fixing PR's CI
run", "the guard firing on that/the job id", or "the same/that job that failed". `_requires_own_gate_verdict()`
MUST honour this shape via a dedicated `GATE_OWN_FIXING_CI` detector. A bare mention of "guard"
or an ordinary "green in CI on <some other job>" criterion MUST NOT be trapped — only the
self-CI closed-loop shape. The `## Not covered` + linked `#<n>` exemption MUST still win over the
classification. The gate MUST stay exit-zero when the only findings are `gate-circular`.

WHEN a PR `closes #N` closes a run-fixer tracker whose unticked criterion demands the fixing PR be
green in its own CI run / on the same job that failed,
AND the criterion is not named out of scope,
THEN the gate reports `gate-circular` (non-blocking) and never `acceptance-unchecked` for it.

#### Scenario: the two reactor self-CI criteria are gate-circular

- **Given** an issue whose unticked criteria include "job id `141535957132` ... is green in the
  fixing PR's CI run — the guard firing on that job id is what this tracker watches" and "the PR
  that fixes it is green in CI on the same job that failed"
- **When** `make check-pr-acceptance` runs on a PR closing that issue
- **Then** both are reported `gate-circular`, non-blocking, never `acceptance-unchecked`
- **Test:** `tests/test_check_pr_acceptance.py::test_run_fixer_tracker_self_ci_criteria_are_GATE_CIRCULAR_not_unchecked`

#### Scenario: a non-gate job stays unchecked

- **Given** an unticked criterion "the published-engine image is green in CI on the linux unit job"
- **When** the gate classifies it
- **Then** it stays `acceptance-unchecked` (red, blocking) — the new shape recognition is not
  over-broad
- **Test:** `tests/test_check_pr_acceptance.py::test_a_run_fixer_criterion_for_a_non_gate_job_stays_unchecked`
