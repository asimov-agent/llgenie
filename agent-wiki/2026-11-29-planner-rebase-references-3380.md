# 2026-11-29 — planner orchestration references state rebase-when-behind (issue #3380)

## What was verified

- Re-read at `origin/main=957505b249b859c0345ee1c680a8c9257f9d3449` (measured 2026-11-29T21:05Z),
  the three `agents/llgenie-planner/skills/llgenie-bot-orchestration/references/` files named in #3380
  still taught the conflict-only reading of #1015: `rebase-conflict-measurement.md` ("main advancing
  under a MERGEABLE head is not a rebase trigger"), `conflict-delegation-by-base.md` (delegation set
  `base=main ∧ CONFLICTING`, with a `#1015`-forbidden re-work reason), and `pass-contract-and-sweep.md`
  ("#1015 rebase only on real conflict").
- Their five stale passages now state the current rule: a `main`-based PR whose head does not contain
  the just-fetched `origin/main` is a rebase target, **including `mergeStateStatus BEHIND`**; a head
  already containing that sha is already-clean; drafts, `do-not-merge`, engine-chore bumps
  (`chore/engine-bump-*`) and stacked non-main bases stay excluded; never rebase through a live run.
- The diff is limited to those passages; every other rule in the three files is byte-identical
  (`git diff` touches only the three reference files under `agents/llgenie-planner/`).
- No change to the rebase lane's soul/skill (#3376 / PR #3378), to sweeper dispatch behaviour, or to
  any gate.

## Decision

The owner directive of 2026-11-29 supersedes the conflict-only clause of #1015 (stated in #3376 / PR #3378).
This note records the planner-reference half of that supersession; the rebase lane's own soul and skill
are #3376 / PR #3378. The three named files were synced tree→live by targeted copy and byte-compared
with `cmp` (empty diff); `make sync-agent-profile PROFILE=llgenie-planner CHECK=1` no longer lists them.
Full write-mode sync was deliberately not run: `prompts/llgenie-auto-rebase-resolve.md` is live-richer
in this base and `verifying-pr-state.md` live carries #3378's current-rule text, so a blanket sync
would truncate/regress both; those resolve when #3378 lands.
