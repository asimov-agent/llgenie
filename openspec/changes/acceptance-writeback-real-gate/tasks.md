# Tasks: acceptance-writeback-real-gate

- [x] 1. Add `test_a_matched_write_back_runs_the_unchanged_gate_at_the_cited_head` to
  `tests/test_acceptance_writeback_reeval.py`: the seam's `run` boundary executes
  `scripts/check_pr_acceptance.py check --body-file --base --rev` (the flags `mk/gates.mk:163`
  passes) on a scratch three-commit history, with only the LIVE-issue read stubbed
  (replay: `pytest tests/test_acceptance_writeback_reeval.py` rc=0, 16 passed in 0.32s).
- [x] 2. Prove the three AC4 states reach the real gate, not a canned result: an `- [ ]` item is
  RED naming the item, a tick proven at a non-ancestor sibling head is RED
  (`head other than the current one`, #2288/#3108), and a proof at the cited head is
  `check-pr-acceptance] OK` (replay: `pytest tests/test_acceptance_writeback_reeval.py -k "unchanged_gate" rc=0`, 1 passed).
- [x] 3. Sync issue #3422's body: tick AC4 with the replayable measurement at the live head and
  re-bind every proof token to that head (the three-mirror rule: issue body, PR body, commit text).
- [x] 4. Docs trio: `agent-wiki/2026-12-03-acceptance-writeback-real-gate-3422.md` +
  `docs/changes.d/2026-12-03-acceptance-writeback-real-gate-3422.md`, both naming #3422
  (replay: `make changes-index` rc=0, `make check-docs` rc=0).
- [x] 5. `make openspec-validate NAME=acceptance-writeback-real-gate` rc=0.
- [x] 6. Fast gates green at the head before push: `make lint` rc=0, `make check-workflows` rc=0,
  `make check-wiring` rc=0, `make check-docs` rc=0, `make check-package-layers` rc=0,
  `make lane-preflight` rc=0.
