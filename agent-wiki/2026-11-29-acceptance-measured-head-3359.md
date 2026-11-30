# 2026-11-29 — acceptance proofs are judged by the measured head (#3359)

Measured at freshly fetched canonical `origin/main=bcd262254b3bc72ee082e3d59ef5e738014b0256`
(AGENTS.md 109563 bytes / 1602 lines); branch `fix/3359-measured-head`, opened by
`llgenie-ci-pipelines-maintainer` for issue #3359.

## Defect

`scripts/check_pr_acceptance.py` selected a command+rc tick's proof head with
`GIT_SHA.finditer(ref)` across the entire `(proven: …)` marker. A marker that honestly names the
commit where a command ran and then appends `head=<current>` to signal a re-check passed the gate
without any measurement at the current head. The tester's hermetic control (#3359) measured 0
findings as posted and 5 `tick-stale-head-unflagged` findings when only the label was removed.

## Change

`MEASURED_AT` / `_measured_heads()` now select the sha from the `re-measured at <sha>` /
`measured at <sha>` clause; every such measured sha must be the current head or a verified
ancestor. The historical no-clause shape and the run-cited path are untouched, so #2288/#3108 and
the reviewer verdict trail keep working. The stale-head finding now tells producers to re-measure
instead of appending a label.

## Proof

- Baseline suite on the untouched tree: `pytest tests/test_check_pr_acceptance.py -q` → 91 passed.
- Negative control with the pre-fix script restored in place: the measured-head selection test
  failed with `AttributeError` (no `_measured_heads`) and the relabelled non-ancestor test failed
  with `AssertionError: []` — 2 failed, 2 passed, 91 deselected, rc=1.
- Fixed tree after restoring the exact script sha256 `95010404ccd05915facc869789265c6dc337b370702aa18be082f207611e32e5`: 95 passed.
- No merge, no push to main, no hand-tick, no gate weakening; reviewer write-back stays with
  `llgenie-pr-reviever` (#3289).
