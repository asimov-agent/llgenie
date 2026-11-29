# Tasks: rebase-sweep-inflight-deferred

- [x] 1. `scripts/rebase_bot_sweep.py`: append in-flight PRs to `deferred` and `deferred_inflight`;
      print `deferred=#<n>`; post one deduped `bot-defer` marker per run on those PRs; never push
      from a stale measurement.
- [x] 2. `scripts/bot_claims.py`: `DEFER_RE` + `defer_comment()` with a marker deliberately
      distinct from `bot-claim`, so a postponed rebase holds nobody.
- [x] 3. `.github/workflows/rebase-bot.yml`: record step `if: always()`, keeping the no-outputs
      guard that refuses to record zeros from a crashed decision.
- [x] 4. Regression tests (sabotage-verified): in-flight → reason + `deferred=#` + marker; marker
      not a claim; no duplicate marker in one run; green on the next sweep → selected with a fresh
      `compare`; fresh PR never deferred; failed drain still posts every line; workflow `always()`.
- [x] 5. Specs, `docs/BOTS.md`, dated `agent-wiki/` note and `docs/changes.d/` index row; gates
      `make test-unit`, `make check-workflows`, `make check-docs`, `make openspec-validate`.
