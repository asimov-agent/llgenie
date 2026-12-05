# 2026-12-05 — acceptance write-back reads back its own stamp (issue #3503)

Verified against the OpenSpec change `acceptance-writeback-readback` (validated:
`make openspec-validate NAME=acceptance-writeback-readback`, rc=0).

**What was verified.** `scripts/acceptance_writeback.py` now re-fetches every body it PATCHes
and asserts the verdict-ref's run tokens and head sha are present in the acceptance section;
`--pr` mirrors the ticks to a PR body and reads it back too. Controls in
`tests/test_acceptance_writeback.py`: a simulated PATCH that strips the run token reds naming
the body and token; the undropped write greens with `read-back OK`. Battery:
`pytest tests/test_acceptance_writeback.py -q` rc=0, 25 passed.

**Key decision.** The read-back runs after the write, not before: the #2288 pre-write gate
(`assert_runs_green`) stays authoritative for run *conclusions*; the new step only proves the
stamp survived the write (issue #3503's defect was loss of an already-green token, not a red run).

**Dogfooded live.** The seam re-anchored issue #3316's five criteria and PR #3329's five mirrors
with `run=46279136031` (completed/success at `264b4659036f…`) and the merge-head green run
`run=46415376648` (completed/success at `de07b1287d54562732d38fe88b2e9a1c7c244443`). Fresh
`gh api` reads count 5× each token in both bodies; five `- [x]` boxes on #3316.

**Status.** PR open against `asimov-agent/llgenie:main` from `feat/acceptance-writeback-readback`;
merge left to CI/humans. Issue #3503 acceptance boxes ticked with these proofs.
