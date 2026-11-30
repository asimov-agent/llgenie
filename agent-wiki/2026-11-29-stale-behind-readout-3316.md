# A stale-behind PR with no landing plan is now reported, not rebased (issue #3316)

At the audit main `a708c909`, ten open PRs sat 6-10 commits behind, `MERGEABLE / BLOCKED`,
with no live check-run and no landing task. The rebase sweep's prose called each one a
"pass-over"; once the chat scrolled there was no repo-local difference between a PR held
for a reason and one nobody owned. Rebasing them on staleness alone was never the fix:
#1015 gates a push on a real conflict or an owning decision, and a MERGEABLE branch is not
a broken branch.

`scripts/rebase_bot_sweep.py` now emits one read-only `deferred=stale-behind` line per
qualifying open PR, with the live head sha, measured `behind_by`, GraphQL
`mergeStateStatus`, measured `main` sha, live-run count, head repo, UTC stamp and a named
`next-owner=llgenie-ci-pipelines-maintainer` / `next-event=next-main-move`. Three seams
matter:

- the scan runs over every open PR **before** the decision loop's first pick. That loop
  returns at the one PR it rebases, so a readout emitted from inside it would describe only
  the PRs scanned before the pick — the board would still lose the tail of the queue;
- a fork's head branch is absent from the base repo (#3285), so the read-only scan retries
  the compare by immutable head sha. The fork case is reported, never pushed to a different
  remote;
- a live bot-claim, an active landing task (`--landing-prs`), a fresh head (`behind_by < 5`)
  or a check-run still in flight at the head each suppresses the line. A failed read is
  never invented as a deferral, and the readout never feeds `outcome()`, claims or pushes.

`scripts/rebase_sweep_record.py` copies the lines verbatim into the persisted sweep artifact
and reports `stale-behind=N` on its first line; `.github/workflows/rebase-bot.yml` routes the
lines into that artifact. The board can now tell a deferral from an abandonment without
chat history.

Measured at freshly fetched canonical main `1acfd50fed43a33eb56b4696eea28287d019a415`:
the ten tabled PRs were re-measured at read time (15:05Z) and a live read-only `sweep()`
call emitted ten lines, including the fork case, with `main=1acfd50f...`. #3300 was the
audit's fresh/live-run exclusion; at 15:05Z it reads behind 5 with zero live runs and no
claim, so the read-time rule reports it — the exclusion is a property of the measurement,
not a permanent carve-out. Negative controls (claimed / fresh / active landing task /
live run) each produce zero lines; 103 targeted unit tests and `make check-workflows` pass.
No PR head was pushed by this lane for staleness alone.
