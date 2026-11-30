# Tasks — doc-exemption-count-gate

- [x] 1. `scripts/check_workflows.py`: add the exemption-count rule (parse `docs/SECURITY.md`,
      compare with the fixture's `workflows` count, locate the sentence line, fail on a missing or
      drifted count) and wire it into `findings()`.
- [x] 2. `tests/test_workflows_valid.py`: hermetic tests for the drifted-count finding (both counts
      and real line), the missing-sentence finding, and the green correct-count case.
- [x] 3. Record the change in the same commit: `agent-wiki/2026-11-29-doc-exemption-count-gate-3168.md`
      (naming issue #3168 and its PR) and its `docs/changes.d/` row, rendered through `make changes-index`.
- [x] 4. Verification with rc=0 evidence: `python3 -m pytest tests/test_workflows_valid.py -q` rc=0
      (46 passed), `make check-workflows` rc=0, `make check-docs` rc=0,
      `make openspec-validate NAME=doc-exemption-count-gate` rc=0, and `make test-unit` rc=0
      (4612 passed) all at the final head; `make lane-preflight` is the pre-push gate, and the ship
      actions (commit, push, PR) follow outside this checklist.
