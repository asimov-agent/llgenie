# Proposal: vehicle-verdict-denominator

## Why

Issue #5911 gave the tick audit a vehicle leg: an acceptance criterion whose cited run went green is
still suspect if the PR that closed the issue has a completed red check at its head. As written, the
leg reads **every** completed check at that head (`scripts/audit_acceptance_ticks.py`,
`vehicle_census()` → `bad = [c for c in checks if c[1] in RED]`), so a criterion proven by a green
`CI` run is declared vehicle-red because an unrelated lane — an engine image test, an optional
matrix job, a hold sweep — concluded `failure`.

That denominator is not the one the merge gate uses. `scripts/ci_verdict.py` and
`data/verdict-roster.json` (#2116) already decide which workflows the verdict judges: `ci.yml` is
judged, `scope.yml`, `holds.yml` and `engine-build-pr-trigger.yml` are deliberately outside the
roster with a dated reason each. A supersession note built on the un-judged lanes is noise a reviewer
cannot act on, and it makes the audit's exit code red for findings that are not findings.

## What changes

- The vehicle finding is narrowed to the check-runs posted by the **judged** workflows — the ones
  `data/verdict-roster.json` marks `judged: true`, resolved through
  `scripts/verdict_roster.py`'s `judged_files()`/`poster_workflows()` — so the audit and the merge
  gate share one denominator.
- The red lanes outside that set are **not thrown away**: they are recorded in the roster under
  `vehicle_unjudged_red` as `{issue: [{pr, head, checks, workflow}...]}`, labelled as demoted, and
  printed as their own census line.
- A workflow whose run cannot be resolved to a roster entry is treated as **judged**, so the narrow
  leg can never hide a red it cannot attribute: unattributed red stays a finding.
- Hermetic tests pin the narrowed denominator: green judged lane + red unjudged lane is not
  vehicle-red; a red judged lane still is.

## Impact

- `scripts/audit_acceptance_ticks.py` — the vehicle leg gains the roster denominator and a demoted
  bucket.
- `scripts/verdict_roster.py` — consumed by the audit (a stated cross-group edge in
  `scripts/package-layers.json`).
- `mk/bots.mk`, `README.md`, `docs/BOTS.md` — the census line and the demoted bucket are documented.
- No gate, tick or test is weakened: the vehicle leg keeps its semantics, it just measures the set
  the verdict measures.
