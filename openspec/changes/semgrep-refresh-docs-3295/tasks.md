# Tasks: semgrep-refresh-docs-3295

## 1. Change and issue
- [x] 1.1 Open the OpenSpec change (proposal, spec delta, tasks) before implementation, referencing issue #3295 and the measured base `938e027f`.

## 2. Regression tests first (RED on the pre-fix tree)
- [x] 2.1 Add a test that the `check-security-scan` path reds for a doctored attempt newer than the committed capture (negative control) and greens when restored; prove the RED before wiring the gate.
- [x] 2.2 Add a test for the generated docs note/fragment/attempt record (parity with captured sha, stable stem, idempotent re-run).

## 3. Implementation
- [x] 3.1 Add `scripts/semgrep_rules.py docs` writing the note, the `docs/changes.d/` row and `containers/scanners/semgrep/refresh-attempts.json`.
- [x] 3.2 Add the `semgrep-rules-refresh-docs` make target (runs the docs command, re-renders `CHANGES.md`) and wire the workflow to call it only when the pack changed, staging all four/five paths.
- [x] 3.3 Add the unlanded-attempt gate to `scripts/security_scan.py` and leave the policy, baseline, allowlists, scanner pins and `check-docs` untouched.
- [x] 3.4 Re-capture p/default through the pinned image; verify `rules_sha == sha256(default.yml)`, fresh capture date and current rule count.

## 4. Gates and record
- [x] 4.1 `make check-docs`, `make secret-scan`, `make check-security-scan`, `make check-workflows`, `make check-wiring`, `make openspec-validate NAME=semgrep-refresh-docs-3295` green on a generated re-pin tree.
- [x] 4.2 Land the `agent-wiki/` note + `docs/changes.d/` fragment and re-render `CHANGES.md` for this fix.
- [x] 4.3 Push one branch, open one ready-for-review PR closing #3295, report head sha, run ids, negative control and PR number on the issue and to the board.
