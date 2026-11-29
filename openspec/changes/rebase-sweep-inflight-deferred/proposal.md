# Proposal: rebase-sweep-inflight-deferred

## Why

Issue #3257 (AUDIT-1245, own-domain gate-coverage review). Measured on run `46224590787`, job
`141226696557`, head `e8912bb8a47055730ceef56adfe89f82b00f67f4`: the rebase bot printed eight
`[rebase-bot] pass-over: #<n> has checks in flight; rebasing now would cancel that run` lines and
**zero** `deferred=#<n>` lines. `scripts/rebase_bot_sweep.py` appended a reason and `continue`d,
so the deferral existed only in the log of a run that ended; no tracker line, no marker on the PR,
and no next attempt. The drain ended `rebased=1 failed=5 picked=6`, and the tracker record was
conditional on the drain's outputs: a pick that dies before those outputs are exported leaves
the whole sweep unrecorded. #3178/#3188 needed a manual host rebase hours later because the
deferral was invisible.

## What Changes

- The in-flight branch appends the PR number to `deferred` (and to a new `deferred_inflight`
  subset), so `main()` prints `deferred=#<n>` and the drain's structural parser turns it into a
  `- PR #<n>: <reason>` line.
- `scripts/bot_claims.py` gains a `bot-defer` marker helper that is deliberately **not** a
  `bot-claim`: it records a durable next attempt on the PR thread, deduped per run id, with an
  explicit "no push through a live run; the next sweep re-measures the live head" promise.
- The tracker record step runs under `if: always()`; a failed drain posts every collected line.
  A crashed decision with no outputs stays silent with a warning instead of inventing zeros.
- Tests cover in-flight → `deferred=#` + marker, green on the next decision → selected with the
  live head re-measured, and a genuinely fresh PR never deferred.

## Impact

- Affected specs: `rebase-sweep-deferrals` (ADDED requirement: named, durable check-in-flight
  deferrals; unconditional tracker record).
- Affected code: `scripts/rebase_bot_sweep.py`, `scripts/bot_claims.py`,
  `.github/workflows/rebase-bot.yml`, their tests, `docs/BOTS.md`, docs note/index.
- Out of scope: re-adding a schedule to `rebase-bot.yml` (#2701/#2703 keep it dispatch-only),
  rebasing any branch in another lane, and weakening any gate to make a red run green.
