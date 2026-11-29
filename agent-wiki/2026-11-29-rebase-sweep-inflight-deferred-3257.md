# 2026-11-29 — in-flight rebase deferrals are named, durable and recorded (issue #3257)

This is the fix for the own-domain gate-coverage finding filed by the empty-queue audit #1245.
At run `46224590787`, job `141226696557`, head `e8912bb8a47055730ceef56adfe89f82b00f67f4`,
`rebase-bot.yml` printed eight `pass-over: … has checks in flight` lines and **zero** `deferred=#`
lines. `scripts/rebase_bot_sweep.py` appended the reason and `continue`d; the deferral existed only
in a log that ended. The sweep ended `rebased=1 failed=5 picked=6`; #3178 and #3188 were rebased by
hand hours later because nothing on the PR or in the tracker said they were waiting.

## What changed

- `scripts/rebase_bot_sweep.py`: the in-flight branch now appends the PR number to `deferred` and
  to a new `deferred_inflight` subset, so `main()` prints `deferred=#<n>` and the drain's existing
  structural parser produces `- PR #<n>: <reason>` for the tracker. The reason states that the
  live head is re-measured before any push.
- `scripts/bot_claims.py`: new `DEFER_RE` / `defer_comment()` produce a `bot-defer` marker. It is
  deliberately **not** a `bot-claim`: a postponed rebase holds nothing and must not block the
  fix-bot. The marker carries `run=<id>` so repeated decisions in one drain cannot spam the PR.
- `.github/workflows/rebase-bot.yml`: the `#2652` record step is `if: always()`; a failed drain
  still posts every collected line. The in-run guard still refuses to turn a crashed decision
  (no outputs at all) into `dispatched=0 rebased=0 deferred=0` — it warns and stays silent.
- `docs/BOTS.md`, OpenSpec change `rebase-sweep-inflight-deferred`, this note and its `CHANGES.md`
  index fragment.

## Verified

- `docker … pytest tests/test_rebase_bot_sweep.py tests/test_rebase_sweep_record.py -q`: 88 passed
  (before the docs/spec additions).
- Sabotage: with the `deferred.append` line removed, five rebase-sweep tests fail on the missing
  `deferred=#` line; with the record step reverted to the old conditional, the wiring test fails on
  `if: always()`. Restored, tests green again.
- `make test-unit`, `make check-workflows`, `make check-docs`, `make openspec-validate`: see the PR
  conversation for the final run id; no gate was weakened or hand-merged.

## Decisions and out of scope

- A durable marker on the PR and a tracker line are the follow-up: the bot stays dispatch-only
  (#2701/#2703), so there is no automatic clock that could race an in-flight check run. No push
  ever happens through a live run.
- Rebasing other lanes' branches is not this lane's work; `llgenie-pr-merge-conflict` owns it.
