# merge-time-conflict-marker-check - tasks

- [x] `scripts/check_conflict_markers.py` gains the `diff-check` action (reuse `MARKER`/`CHEVRON`, track new-file line numbers, exempt allowlisted paths, name file+line)
- [x] `mk/gates.mk` gains `check-pr-conflict-markers` with `##` help and a `.PHONY` entry
- [x] `.github/workflows/scope.yml` runs `make check-pr-conflict-markers` in the scope lane for PR runs, no-op on a push to main, and publishes it as a named gate verdict
- [x] `tests/test_check_conflict_markers.py` proves: a marker added in a diff is refused, a clean diff passes, a bare `=======` added alone is not a finding, an indented marker is content, an allowlisted file is exempt, the finding names file and line, and the wiring is present
- [x] `scripts/ci_scope.py` registers `check-pr-conflict-markers` in `SCOPE_GATES` and `scope.yml` prints its verdict line, so the publication test's every-gate-has-a-verdict rule holds
- [x] `docs/ARCHITECTURE.md` records the merge-time check next to the tree gate
- [x] `agent-wiki/2026-12-03-merge-time-conflict-marker-check.md` + `docs/changes.d/2026-12-03-merge-time-conflict-marker-check.md` describe the change and reference issue #5042
- [x] Verified before push: `pytest tests/test_check_conflict_markers.py -q` rc=0 (14 passed), `make -s lint` rc=0, `make -s check-docs` rc=0, `make -s check-wiring` rc=0, `make openspec-validate NAME=merge-time-conflict-marker-check` rc=0
