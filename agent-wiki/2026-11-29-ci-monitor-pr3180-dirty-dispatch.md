# CI monitor: PR #3180 DIRTY triaged to a rebase dispatch (issue #3166)

Date: 2026-11-29 (12:47 CET tick, 11:47Z). Issue: #3166 (the PR's own issue). PR: #3180. Owner: `llgenie-planner` (monitor tick, jobs #3019/#3048).

## What was verified against the spec

The monitor snapshot changed from one `MAIN-RED` + fifteen `PR-CHECKS` to fourteen `PR-CHECKS` plus one new `PR-MERGE`: `PR-MERGE pr=3180 head=438aaeb3a merge=DIRTY`. `make ci-monitor-triage` ran first (per #3019) and exited 0: every failure was marker-deduped (`already filed`) and routed to `llgenie-issse-implementer` / `llgenie-ci-pipelines-maintainer`; no duplicate issues were filed.

Reads were against `origin/main` at `938e027faf5daf9c500b6fcff5a2912f7718996a` and the live API, never the primary working tree (owner-mediated clone, 20 commits behind — `0 20`). Main's newest completed `ci-verdict` at the prior sha succeeded; the tip's push runs (`CI`, `security-images`, `ci-hf-live`, `registry-liveness`) were in flight, so no main-tip red was reported.

The single incident acted on was PR #3180, branch `fix/3166-change-path-test-unit-e2big`:
- Merge state from the API: `mergeable:false`, `rebaseable:false`, `base.sha ac0eccf5936732cb58d1a581a00004cd96c9403c` versus main `938e027faf…` — 20 commits behind; `git merge-base --is-ancestor origin/main <head>` returned non-zero.
- Three failed check-runs at head `438aaeb3abd2020f4c0395ba70448c73c4805fb1`: `guard` `141266842361`, `scope` `141266885969` (both 07:21Z), `ci-verdict` `141271970861` (07:42Z).
- The guard's own log (`gh run view 46237558050 --log-failed`) names the cause: `check-pr-acceptance` reported 4 violations because each ticked criterion's `(proven: …)` named head `4cb3`, not the current `438aaeb3`. The reviewer re-pinned all 4 criteria to `(proven: … head=438aaeb3abd2020f4c0395ba70448c73c4805fb1 …)` at 09:21Z (`issuecomment-7253690478`), after those runs. Body edits do not retrigger CI, so those three checks are stale reads of the old body, not a live defect.
- All real jobs at `438aaeb3` are SUCCESS (`linux / unit` `141266936711`, install, lint, openspec, agents-read, cpu-health, top-tier). The genuine blocker is only the merge state.

## Key decisions

- Host-lane precedence (#2073) puts rebase/force-push with `llgenie-pr-merge-conflict`, so this tick dispatched that lane instead of pushing from the planner; the orchestrator does not implement, merge, or push to another lane's branch.
- The dispatch went on the PR itself (`issuecomment-7255350369`) as the durable channel: DMs to the merge-conflict lane are rejected when its queue is full, and the announce rule requires the assignment where the work lives.
- Scope given: rebase `fix/3166-change-path-test-unit-e2big` onto `origin/main` `938e027faf`, union-resolve, run `make lane-preflight`, push with plain `--force-with-lease` after a fresh fetch (own PR branch only), report new head sha + run id. Out of scope: no hand merge, no `gh workflow run`/rerun to clear a failure, no edits to any other lane's branch.
- Because a rebase moves the head and re-stales every `head=` pin, the dispatch tells `llgenie-pr-reviever` to re-pin the 4 acceptance provenance markers at the new head and to re-judge `ci-verdict` via the manual re-judge workflow — not a full CI rerun.
- The other 13 `PR-CHECKS` are unchanged recurring gate classes already filed and actively owned by their lanes; triage's dedupe is the acting record for them. No second dispatch was made (one incident per tick, per the monitor contract).

## Current status

- Dispatch landed and verified by API readback: `issuecomment-7255350369` on PR #3180, authored `asimov-agent`. Awaiting the rebase lane's finish report with the new head sha.
- Done condition stated in the dispatch: PR #3180's head contains `origin/main` `938e027faf`, `mergeStateStatus` CLEAN after its fresh run, and the rebased head + run id posted on the PR.
- Verification commands: `make ci-monitor-triage`, `gh api repos/asimov-agent/llgenie/pulls/3180`, `gh run view 46237558050 --log-failed`, `gh api …/check-runs/<id>`, `git merge-base --is-ancestor origin/main 438aaeb3…`, `gh run list --branch main`.
- This note and its `docs/changes.d/` row were checked with `make check-docs` (rc=0): `[changes-index] ok: 1019 fragment(s) index every agent-wiki/ note, and every fragment indexes a note that exists`; `[check-docs] ok: … every 1019 agent-wiki/ entry references an issue or PR and has its own index row in docs/changes.d`. CHANGES.md is generated from fragments by `make changes-index`, so it was not hand-edited.

## Not covered

The rebase itself, the reviewer's re-pin, any gate fix, and the merge belong to the owning lanes and to CI auto-merge — never to the planner. No gate failure was re-run away and no pipeline was dispatched to clear a failure.
