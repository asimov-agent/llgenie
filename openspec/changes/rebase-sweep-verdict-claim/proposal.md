# Proposal: rebase-sweep-verdict-claim

## Why

Issue #3271 (measured at run `46237275041`, job `141266025229`, head `0116dafa9768`). The rebase
sweep's in-flight detector read CI check-runs only (`scripts/rebase_bot_sweep.py::_checks`). At
07:22:08Z it claimed #3262 despite a live reviewer verdict on that PR's thread, and at 07:22:44Z
force-pushed `edf68d4c` → `5cb90fef` while `pr-reviever` was writing a verdict against the old
head. The verdict premise needed two corrections (PR comments `7252256510` / `7252449471`).
The deferral machinery from #3257 exists, but a verdict claim was never an input to it.

## What Changes

- `scripts/rebase_bot_sweep.py` reads the shared PR-thread claim record for a live
  `bot-claim <bot> … verdict` marker and treats it as in-flight work. The verdict is checked BEFORE
  the generic `occupied()` reader, so settled green checks no longer make the bot push through a
  reviewer write. No second run-liveness reader: liveness still goes through
  `bot_claims.run_is_live` (issue #799).
- The pass-over names the verdict holder, appends the PR to `deferred` (so `deferred=#<n>` reaches
  the #2652 tracker on the established #3257 requeue path), and posts ONE deduped `bot-defer`
  record naming that holder on the PR thread. The marker uses `bot_claims.defer_comment` with
  `work=verdict`, i.e. the SAME shape as a check-run deferral and NOT a `bot-claim`: a postponed
  rebase holds nobody. The two deferral causes stay distinct in the decision (`deferred_inflight`
  vs `verdict_deferred`) and share one surface path.
- A claim releases only on that reviewer's own `bot-done`, its announced TTL, or its run ending;
  another bot's `done` does not free it. The next sweep re-measures the live head before deciding.

## Impact

- Affected specs: `rebase-sweep-deferrals` (ADDED requirement: a live verdict claim is in-flight
  work and has a named, durable deferral).
- Affected code: `scripts/rebase_bot_sweep.py`, `tests/test_rebase_bot_sweep.py`, plus the dated
  docs note/index record. `scripts/bot_claims.py` is NOT changed: #3270 / PR #3276 owns the
  producer-side verdict shape.
- Out of scope: rebasing or pushing any PR, changing claim TTL, a new workflow schedule (issue
  #2701/#2703 keep rebase-bot dispatch-only), weakening any gate, implementing #3270 or the
  reviewer's claim publication.
