# Acceptance write-back re-eval proven against the unchanged gate (#3422)

## What was verified

Issue #3422 shipped the narrow write-back re-evaluation
(`scripts/acceptance_writeback_reeval.py`), but its fourth acceptance criterion stayed marked
`- unproven:`: nothing showed that a matched write-back runs the **unchanged**
`make check-pr-acceptance` at the exact head it cites. The only seam test
(`test_gate_rc_decides_the_verdict_and_the_item_is_named`) stubs `run` with a canned
`Result(1, ...)`, so it exercises plumbing, never the gate — and a criterion naming the gate's own
footprint cannot be proven by a fake return value (#2094, #3402).

`tests/test_acceptance_writeback_reeval.py` now drives the seam through the real
`scripts/check_pr_acceptance.py`, with the same flags `mk/gates.mk:163` passes
(`--body-file`, `--base`, `--rev`), over a scratch three-commit history (base, head, sibling fork).
Only the gate's one external read — the LIVE linked issue — is stubbed by a fixture `gh` script;
the gate's decision logic runs unchanged (#796).

## Measured at the head

- `pytest tests/test_acceptance_writeback_reeval.py` → 16 passed in 0.32 s (15 existing + 1 new).
- The gate reached through the seam returns, at the cited head `01f5b21f8e00` of a scratch history:
  - an issue with one `- [ ]` item → rc=1, naming `acceptance item 2 … still - [ ]`;
  - every box ticked but one proof measured at the sibling head `7d0f86971ca3` (not an ancestor of
    the head) → rc=1, `a ticked criterion's proof names a head other than the current one`
    (#2288/#3108);
  - every box ticked with a proof at the cited head → rc=0, `check-pr-acceptance] OK`.
- Gates: `make lint`, `make check-workflows`, `make check-wiring`, `make check-docs`,
  `make changes-index`, `make check-package-layers`,
  `make openspec-validate NAME=acceptance-writeback-real-gate` all rc=0.

## Decision

The proof test builds its own git history in `tmp_path` rather than borrowing live branch shas, so
the ancestor rule is measured on commits and the test cannot rot when branches move. The seam's
`make -s check-pr-acceptance` invocation shape is asserted inside the test
(`cmd[:2] == ["make", "-s"]`), which keeps the claim "the unchanged gate, through the make target"
verifiable rather than assumed.

## Status

Test-only change; no behaviour in `scripts/acceptance_writeback_reeval.py` was touched. Issue
#3422's AC4 is ticked with the replayable measurement. No merge, no push to `main`.
