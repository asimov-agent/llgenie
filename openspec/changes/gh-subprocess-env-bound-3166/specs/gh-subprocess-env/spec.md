# gh-subprocess-env-bound-3166 — spec of record

## ADDED Requirements

### Requirement: the child `gh` environment is bounded

`scripts/issue_implementer.py` MUST NOT pass `dict(os.environ)` unfiltered to a `gh` subprocess.
The child environment MUST drop any inherited variable whose value exceeds the per-value ceiling
and MUST stay below the aggregate ceiling before the spawn; small variables MUST be preserved, and
the token explicitly passed by the caller MUST still be applied as `GH_TOKEN` in the child.

#### Scenario: a leaked oversized variable is present in the parent process
- **WHEN** the parent process carries a 256 KiB environment variable and `open_pr()` spawns the
  real fake `gh` binary
- **THEN** the spawn succeeds, all three writes (comment, PR, done marker) still happen in order,
  and the child does not receive the oversized variable

#### Scenario: ordinary environment is unaffected
- **WHEN** the parent process has only small variables (the normal change-path and push-CI env)
- **THEN** `gh` inherits those variables exactly as before, including `GH_TOKEN`/`PR_TOKEN` handling
  and any fixture knobs the fake uses, and the token-per-write assertions of issue #430 still pass

### Requirement: the recurrence is pinned by a negative control

A unit test MUST exercise the real `_gh()` subprocess seam with an oversized inherited variable and
MUST fail on the pre-fix tree with `Argument list too long` and pass on the fixed tree. It MUST
assert the observed child behaviour (the writes happen and the leaked value is absent in the child),
not the source text of the fix.

#### Scenario: proving the guard catches the bug
- **WHEN** the negative control runs against the tree at `11681f11b4b1d28a79764fdb25c8d13bf228af2e`
- **THEN** it fails with E2BIG; with the bounded-env helper applied it passes, and the same test image
  `llgenie/test:latest` (`ghcr.io/asimov-agent/llgenie/test:faff8524969c`) runs both cases

### Requirement: no gate is weakened

The change-path `make test-unit` target, the workflow's step env and the gh-spawning tests MUST
remain in place; the fixing PR's own CI run MUST show the change-path unit gate green.

#### Scenario: the fixing PR lands
- **WHEN** the PR's CI runs the change-path `make test-unit`
- **THEN** the gate passes at the PR head with the three formerly-red tests green and `rc=0`
