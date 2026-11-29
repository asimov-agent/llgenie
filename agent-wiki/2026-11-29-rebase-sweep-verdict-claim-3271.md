# 2026-11-29 — rebase-bot stands down for an in-flight reviewer verdict (issue #3271)

At run `46237275041`, job `141266025229`, head `0116dafa9768`, rebase-bot measured #3262 as
BEHIND and force-pushed it at 07:22:44Z (`edf68d4c` → `5cb90fef`) while `pr-reviever` was writing
a verdict against the old head. Its in-flight detector read CI check-runs only
(`scripts/rebase_bot_sweep.py::_checks`), so a reviewer's live claim was invisible; the verdict
premise needed two corrections (PR comments `7252256510`, `7252449471`). This is the consumer half
of the claim protocol: issue #3270 / PR #3276 defines the `verdict` claim shape and this change
teaches the rebase sweep to read it.

## What changed

- `scripts/rebase_bot_sweep.py`: `VERDICT_CLAIM_RE` / `live_verdict_holder()` read the SAME PR-thread
  claim record the bot-claims protocol uses. A `bot-claim <bot> … verdict` marker is live until that
  reviewer's own `bot-done`, the announced TTL, or the run ending. No second liveness probe: the
  sole `gh run view --json status,conclusion` reader remains `bot_claims.run_is_live` (issue #799,
  `make check-claim-reader`).
- The sweep checks the verdict BEFORE the generic `occupied()` reader, appends the PR to `deferred`
  (so `deferred=#<n>` reaches the #2652 tracker with the established #3257 requeue path), names the
  holder in the pass-over reason, and posts one deduped `bot-defer` record on the PR thread naming
  that holder via the shared `bot_claims.defer_comment` helper (`work=verdict`, the SAME shape as a
  check-run deferral, not a second marker shape). The record is a deferral, NOT a claim — a
  postponed rebase holds nobody. Rebased onto #3262 (`945fcb4f3`), it coexists with that change's
  `deferred_inflight` bookkeeping: both causes are visible to the same tracker line and thread.
- `tests/test_rebase_bot_sweep.py`: a fake-gh PR with a live verdict and settled green checks, a
  foreign bot's `bot-done` (must NOT release it), TTL expiry, run completion, and the reviewer's
  own `done` (must make the PR eligible again). The fake gh now serves the run-state read from a
  fixture, matching the real claim reader's exit-code contract.

## Verified

- Sabotage control at `24d4effaf`: with only the source fix stashed, the new test named the actual
  wrong decision — `claimed #3271 for rebase-bot (30 min)` / `action=rebase` / `pr=3271` — and 3
  tests failed; restored, 3 passed. Repeated after the rebase with the pre-fix sweep swapped in:
  the same 3 tests fail (`3 failed, 77 deselected`), restored `3 passed`.
- At the published head: `tests/test_rebase_bot_sweep.py` 80 passed in `llgenie/test:latest`;
  `make check-wiring` OK (513 documents, 431 make targets); `make check-claim-reader` OK;
  `make lint` OK; `make check-docs` OK; `make openspec-validate NAME=rebase-sweep-verdict-claim`
  OK. The OpenSpec change `rebase-sweep-verdict-claim` records the scenarios and tests.
  No run at the head was cancelled; no merge, no push to `main`.

## Not covered

- #3270 / PR #3276 owns the shared `bot_claims.py` verdict-claim record; this change reads that
  marker shape locally without touching the producer or its TTL.
- `llgenie-pr-reviever` owns publishing the claim before writing a verdict back.

## References

- Issue: #3271 (this note's change). Implementing PR is linked from that issue's timeline.
- Complements #3257 (deferral record / requeue path), #3270 (claim record), #799 and #2652.
