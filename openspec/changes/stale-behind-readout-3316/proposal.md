# Proposal: stale-behind-readout-3316

## Why

Issue #3316 (AUDIT-1245, rebase-domain staleness). At the audit main `a708c909`, ten open PRs
were 6-10 commits behind `main`, `MERGEABLE / BLOCKED`, with no live check-run and no landing
plan. The sweep printed each as an ordinary pass-over; once the run's log scrolled there was no
repo-local signal distinguishing a deferred PR from an abandoned one. The correct response is a
durable read-only deferral, not a push: #1015 forbids rebasing a branch solely because it is
MERGEABLE/stale, and #3257 already showed that a live check-run must never be cancelled by a
rebase decided from a stale measurement.

## What Changes

- `scripts/rebase_bot_sweep.py` emits one `deferred=stale-behind` line per qualifying open PR on
  its stdout block. Each line carries state, live head sha, measured `behind_by`, GraphQL
  `mergeStateStatus`, measured `main` sha, live-run count, head repo, UTC stamp and a named
  next owner/event. A full scan runs before the decision loop's first pick, because that loop
  returns at the one PR it rebases; a fork head absent from the base repo is re-measured by
  immutable sha.
- The readout is read-only: it never feeds `outcome()`, claims or pushes. A live bot-claim, an
  active landing task (`--landing-prs`), a fresh head (`behind_by < 5`) or a check-run still in
  flight at the head suppresses the line, and a failed read is never invented as a deferral.
- `scripts/rebase_sweep_record.py` copies the lines verbatim into the persisted sweep artifact
  and reports `stale-behind=N` on the fixed first line; `.github/workflows/rebase-bot.yml`
  routes the lines into that artifact, so the board needs no chat history.
- Regression tests cover the read-time fields and next owner/event, all four negative controls,
  a two-PR case where the decision's early pick must not hide the later stale PR, and the fork
  sha fallback.

## Impact

- Affected specs: `rebase-sweep-stale-behind` (ADDED requirements: read-time evidence, read-only
  deferral, suppression rules, persisted handoff).
- Affected code: `scripts/rebase_bot_sweep.py`, `scripts/rebase_sweep_record.py`,
  `.github/workflows/rebase-bot.yml`, their tests, dated `agent-wiki/` note and `docs/changes.d/`
  index row.
- Out of scope: rebasing any PR for staleness alone, changing #1015's rebase decision, weakening
  a gate, merging, and any worktree prune.
