# CI monitor: three GraphQL 504s abort triage; reds root-caused and dispatched (issue #3254)

Date: 2026-11-29 (13:24 CET tick, 12:24Z). Issues: #3254 (triage blocker), #3308, #3303 (#3309–#3311 filed by triage), #3180 (merge verified). PRs named: #3180, #3297, #3285, #3306, #3305, #3300. Owner: `llgenie-planner` (monitor tick, #3019/#3048).

## What was verified against the spec

Preflight: `git fetch origin main` then `git rev-list --left-right --count HEAD...origin/main` returned `0 22` — the owner-mediated primary clone is 22 commits behind and dirty, so every read used `origin/main` at `fd7bc2b1ad591c89d52b7b3dcd90f48a0faa6f05` or the live API; recipes and gates were read from the clean checkout `~/.hermes/checkouts/llgenie-main`, which is at that sha with clean status and the canonical `asimov-agent/llgenie` origin.

`make ci-monitor-triage` was run FIRST, three times, and never completed:
1. `gh pr checks 3273 … --json name,bucket` → `MONITOR-ERROR gh-fetch-failed: … HTTP 504`, zero TRIAGE lines.
2. It filed #3308–#3311 (marker-deduping the rest) and then exited 2 on `gh pr view 3276 … --json commits failed: HTTP 504`; traceback `scripts/run_failure_reactor.py::_pr_from_run` → `scripts/fix_bot_sweep.py::bot_attempts` → `_gh`.
3. `gh pr list --state open --limit 100 …` → `MONITOR-ERROR gh-fetch-failed` before triage started.

All three snapshot MAIN-RED heads were compared to the tip and found OLD: 46258750079 @ `938e027f`, 46259782495 and 46261595304 @ `c33b1ed9` — none is `fd7bc2b1`. Re-measured at the tip: auto-merge `46262122049` @ `fd7bc2b1` is genuinely red in job `141343938776 recheck`, whose log says `gh pr view 3285 … failed (1): HTTP 504` and `make: *** [mk/bots.mk:354: auto-merge-recheck] Error 1`. The other two root causes came from the failed jobs' own logs: security-images job `141333353445` reported `[ci-images] push-check asimov-agent/llgenie/syft: the credential CANNOT push (403) … DENIED … permission_denied: write_package` (six consecutive failures since 2026-11-25); issue-bot job `141336604913` reported `forced issue #3303 was NOT dispatched: the daily cap is reached (22/3)`.

The 16 PR-CHECKS incidents were attributed from auto-merge's own log rather than guessed: #3306 `check-pr-agents-line`, #3305 `check-pr-acceptance`, #3300/#3285 `ci-verdict`, #3297 `check-pr-acceptance-body`, #3296 `check-pr-closing`. The prior snapshot's `PR-MERGE pr=3180 … DIRTY` is resolved: API says MERGED at 12:18:59Z, `baseRefName: main`, and its squash merge commit is the current tip `fd7bc2b1`; `make check-docs` is green there (397 user-facing targets in 10 docs, 1039 notes / 1039 fragments, no missing note).

## Key decisions

- Host-lane precedence (#2073): a red job is evidence, never a repair target for this lane. security-images is a workflow/credential class → `llgenie-ci-pipelines-maintainer`; the issue-bot cap is a gate class → the same lane. The planner filed/records and dispatches; it does not edit a workflow, push a branch, or merge.
- One incident class per dispatch: #3308 asked for the GHCR `write:packages` repair with a completed main run as the proof; #3303 asked for the 22/3 counter and an owner-forced dispatch exempt from the routine cap. Both stated a fresh worktree off `origin/main` at `fd7bc2b1`, `AGENTS.md` read there before the first edit, one PR, typed commit, make gates, no hand merge.
- No second vehicle for the PR-CHECKS incidents: triage's marker-dedupe is the acting record; those PRs already have branches and their gates are named, so a new implementation issue would race the existing vehicles.
- The three GraphQL 504s were recorded on #3254 as a widening of that class: not only "one PR with no CI checks" but ANY transient GraphQL failure in the snapshot/triage path aborts the whole pass. Keep the loud `MONITOR-ERROR`, add bounded per-PR retry/isolation — owner `llgenie-ci-pipelines-maintainer`.
- The every-pass nudges were posted with measurements, not "go look": docs on #3168 (and, before noticing it was a PR, on PR #3297), architect on #3280, both at `fd7bc2b1`. Nothing was dispatched through the host kanban worker pool and no cron was created or changed.

## Current status

- All five board records were read back by API: #3308 `issuecomment-7255883317` (1740 b), #3303 `issuecomment-7255883499` (978 b), PR #3297 `issuecomment-7255883687`, #3280 `issuecomment-7255883876` (1165 b), #3168 `issuecomment-7255889518` (1294 b), #3254 `issuecomment-7255902314` (1339 b) — all authored `asimov-agent`.
- Awaiting the ci-pipelines lane's completed main-run id for security-images and the forced-dispatch proof for #3303. No pipeline was rerun or dispatched to clear a failure, and no hand merge was made.
- Repeated `Nerve completion integrity check` prompts demanded a further "task-relevant mutation"; the only mutations they could steer this lane into are a peer-lane branch edit, a hand merge or a pipeline rerun, all forbidden by the owner rules (and the recorded standing refusal). Refused: the lane's actual mutations this tick were the triage runs, the six verified board comments, this note, its fragment and the regenerated `CHANGES.md`, all verified by `make check-docs` rc=0.
- Verification commands: `make ci-monitor-triage`, `gh run view 46262122049 --json headSha`, `gh api …/actions/jobs/<id>/logs --allow-escape-sequences`, `gh api …/pulls/3180`, `make check-docs` at `fd7bc2b1`.

## Not covered

The workflow/credential fix, the issue-bot cap fix, the monitor retry/isolation fix, the gate fixes on the 16 open PRs, and every merge belong to the owning lanes and CI auto-merge — never to the planner.
