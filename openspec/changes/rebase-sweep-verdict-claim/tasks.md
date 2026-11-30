# Tasks: rebase-sweep-verdict-claim

- [x] 1. `scripts/rebase_bot_sweep.py`: read a live `bot-claim … verdict` marker from the PR thread
      before the generic `occupied()` check; defer the PR instead of pushing, and keep
      `bot_claims.run_is_live` as the only liveness reader.
- [x] 2. Name the verdict holder in the pass-over reason, add the PR to `deferred` (so
      `deferred=#<n>` reaches the #2652 tracker) and to `verdict_deferred`, and post one deduped
      `bot-defer` marker with work `verdict` via `bot_claims.defer_comment` — never a `bot-claim`.
- [x] 3. Release only on the holder's own `bot-done`, the announced TTL, or a dead run; re-measure
      the live head on the next sweep so the PR becomes eligible again.
- [x] 4. Regression tests in `tests/test_rebase_bot_sweep.py` with Given/When/Then markers: live
      verdict with settled CI, foreign `done` not releasing, live → done → eligible again, and the
      marker shape not registering as a claim.
- [x] 5. Negative control: the three new tests fail against the pre-fix sweep (3 failed), pass
      against the fix (3 passed); `tests/test_rebase_bot_sweep.py` 80 passed after rebasing onto
      `origin/main@945fcb4f3c9b45089c38fbe6680b5990dde063f3`.
- [x] 6. Gates green on the changed tree: `make check-wiring`, `make check-claim-reader`,
      `make lint`, `make check-docs`, `make openspec-validate NAME=rebase-sweep-verdict-claim`.
      Docs note + `docs/changes.d` fragment record the change; no run at the head was cancelled.
