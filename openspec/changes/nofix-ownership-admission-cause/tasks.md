# Tasks: nofix-ownership-admission-cause

- [x] 1. `security_issues.py`: include no-fix advisories under `no-fix-available`; reconcile stale
      `auto-fixable`; add `rollup-nofix` and `ownership` commands + `check()` guards; no policy change.
- [x] 2. `security_bot.py`: skip `component:container` candidates in `select()`, name the skip, and
      keep `no-fix-available` out of the select set.
- [x] 3. `security-scan.yml` + `security_scan.py::check`: `id: images` / `continue-on-error: true`,
      LAST raises on images failure and names `finding-red` vs `scan-step-failed` with run/job id.
- [x] 4. Tests: six negative controls that FAIL on the pre-fix tree and PASS on the fix; update the
      old `require_fix` test to the new non-gating contract and the admission-gate simulation.
- [x] 5. Live backfill at the base sha: download the named run's `image-agent.trivy.json`, file the
      no-fix rollup with 87 rows, file the republish vehicle, claim the orphaned HIGH findings,
      re-measure counts, and record the commands + sha in issue #3319.
- [x] 6. `make` gates (unit, agents-read, installs, openspec validate), docs/wiki/CHANGES, PR body
      with the three-mirrored acceptance criteria, `closes #3319`, and `openspec archive` instruction.
