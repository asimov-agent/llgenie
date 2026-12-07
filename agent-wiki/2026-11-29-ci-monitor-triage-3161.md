# CI monitor triage: three main-tip reds reduce to two pipeline defects (issues #3161, #3162)

Date: 2026-11-29 (02:38 CET tick). Issues: #3161, #3162, #3156. Owner: `llgenie-planner` (monitor tick).

## What was verified against the spec

The monitor snapshot changed from one `MAIN-RED` (issue-bot `46210911486`) to three. Preflight against
`origin/main` tip `11681f11b4b1d28a79764fdb25c8d13bf228af2e`: all three red runs carry `headSha` equal
to that tip, so they are genuine main-tip failures, not a verdict about a superseded commit (the
primary clone is 18 behind `origin/main`, expected for the owner-mediated checkout — every read was
against `origin/main`, never the stale working tree).

`make ci-monitor-triage` was run first (per #3019) and again when a fresh issue-bot run appeared
mid-tick. It filed two six-section issues and deduped the rest:

- `46211673792` (`publish-agent-image`, `workflow_dispatch`) → filed **#3161**, label
  `agent:ci-pipelines-maintainer`. Failing step's own log: Dockerfile layer 20/27
  (`containers/agent/Dockerfile:224`, `scripts/install_nerve_ci.sh`) — `hermes pm` installing python
  `3.14.9+20261021` dies with `pm.package.InstallError: python: install failed: [Errno 18] Invalid
  cross-device link: '/home/agent/.hermes/tools/python-3.14.9+...' ->
  '/home/agent/.hermes/tools/.previous-python-3.14.9+...'`. A build-layer rename defect, not runner flake.
- `46211597019` (`rebase-bot`, `workflow_dispatch`) → filed **#3162**, label
  `agent:ci-pipelines-maintainer`. The sweep itself succeeded (`DISPATCHED=0 REBASED=0 FAILED=0`); the
  summary step failed with `[rebase-record] gh issue comment failed rc=1: GraphQL: Resource not
  accessible by integration (addComment)`. Verified on `origin/main`:
  `.github/workflows/rebase-bot.yml` grants `contents: write, pull-requests: write` and no `issues: write`.
- `46211882342` and `46212128029` (issue-bot) both fail `make agent-image-source-check`:
  `source-check agent: STALE — image labels its source b1202a84b468, this checkout hashes to
  211e4de836ee`. Triage deduped both to the existing class **#3156** (agent-image-stale marker); no new
  issue. Root cause is #3161: the publish build cannot produce `agent:211e4de836ee`, so `:latest` stays
  pinned at the old source hash and every agent-leg preflight reddens.

No `PR-CHECKS`, `PR-MERGE` (DIRTY/BEHIND), `PR-REVIEW` or `MONITOR-ERROR` incidents in the snapshot.

## Key decisions

- Root-cause diagnosis was posted as durable comments on each issue (#3161 `issuecomment-7248951715`,
  #3162 `issuecomment-7248952950`, #3156 `issuecomment-7248954311`) so the owning lane need not
  re-derive it from an expiring log. No workflow rerun, dispatch, hand-merge or force-push — queue-pumping
  stays forbidden by the monitor contract and CI pipeline discipline.
- The two new issues are pipeline/gate failures, so host-lane precedence routes both to
  `llgenie-ci-pipelines-maintainer`, not to the CI bot that found them.
- The monitor contract caps this tick at one agent run, so the docs-maintainer and architect nudges were
  deferred (reported, not silently skipped); three incidents consumed the tick.

## Current status

- #3161: board task `t_6c6c8550` reads `running`, assignee `llgenie-ci-pipelines-maintainer`; the lane
  posted `working on #3161 · branch fix/3161-nerve-cross-device-link`. The fork branch was not yet
  pushed at read time (404) — running, not landed. Fix direction: remove the cross-filesystem rename in
  the `install_nerve_ci.sh` / Hermes python-pin layer of `containers/agent/Dockerfile`.
- #3162: live `bot-claim: implementer … ttl=180m run=46212128029` with branch
  `agent/issue-3162-ci-rebase-bot-keeps-every-open-pr-curren`; one implementer, so no second dispatch.
  Fix direction: grant `issues: write` on `.github/workflows/rebase-bot.yml` (least privilege).
- Gate verification: `make check-docs` rc=0 in both trees — the worktree off `origin/main`
  (`11681f11b`) counted 1017 `agent-wiki/` entries and this primary checkout (18 behind) counted
  1000; every entry references an issue/PR and carries its own `docs/changes.d/` index row, including
  this note.
- Verification commands: `make ci-monitor-triage`, `gh run view <id> --log-failed`,
  `git show origin/main:.github/workflows/rebase-bot.yml`,
  `gh api repos/.../issues/<n>/comments`, `hermes kanban list --json`.

## Not covered

Product-code implementation, the actual fixes, and any merge — those belong to the owning lanes and to
CI's auto-merge, never to the planner. Out-of-scope work is filed as #3161 and #3162, not left as prose.
