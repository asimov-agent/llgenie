# How the llgenie bots work together

This page is the map of the thirteen Hermes lanes on the host: who owns a piece of
work, which planner cron starts it, and what happens to a red pull request. The
procedure those lanes follow — the pipeline a work item walks, the lane table, the
handoff contract and the escalation path — is
[`docs/FLEET-SOP.md`](FLEET-SOP.md), gated by `make check-fleet-sop` (issue #6212).
The catalog of make targets, secrets, and CI legs stays in
[`docs/BOTS.md`](BOTS.md). The behaviour each lane loads is the tree under
`agents/`, not a private edit of `~/.hermes/profiles/`.


Measured 2026-12-10 against `origin/main` `353013b6dcb889cca6eccf4a4cce7b68192f7cd0`.
<!-- fleet-measure: profiles=13 workflows=39 docs=11 entity-pages=13 make-targets=525 -->

Re-measure with `make check-tick-prompt` and `make check-cron-drift`. A later main
moves the sha; the jobs and the order below are the contract.

## The thirteen lanes

`agents/manifest.json` is the roster. A prose sentence is not. The spellings below
are the directory names, including `llgenie-issse-implementer` and
`llgenie-pr-reviever`.

| Profile | Owns | Does not |
|---|---|---|
| `llgenie-planner` | The only scheduler. Triage, kanban cards, dispatch. `never-implement` and `never-merge`. | Commit, push a branch, merge, tick an acceptance box. |
| `llgenie-pr-merge-conflict` | Rebase a main-based pull request that does not contain the just-fetched `origin/main`, including a clean `BEHIND` head, and hand-resolve a real conflict. Push with plain `--force-with-lease` to that pull request's head repository. | Merge. Open a second pull request. Prune a worktree. |
| `llgenie-pr-reviever` | Read the diff and the failing log. Post `gh pr review -r` or `gh pr review -a` bound to the head sha and the run id. Write back an acceptance tick only with a `proven:` marker that names that run or `command rc=<n> <sha>`. | Implement the change it will later approve. Merge. |
| `llgenie-issse-implementer` | Product code on the branch it was dispatched onto. | Merge. |
| `llgenie-ci-pipelines-maintainer` | Workflows, gates, and scripts, including `check-pr-commit-checkboxes` and `check-pr-closing` when those are the failing step. | Merge. |
| `llgenie-documentation-maintainer` | Docs, the change-note pair, and this kind of page. | Implement product code. |
| `llgenie-engine-improver` | Engine and serving work, including `chore/engine-bump-*` branches the rebase sweep skips. | Merge. |
| `llgenie-tester` | Test evidence. | Merge. |
| `llgenie-security` | Security review of a dispatched pull request. The manifest rule is `never-implement`. | Implement product code. Merge. |
| `llgenie-architect` | Architecture notes and the census. | Merge. |
| `llgenie-product-manager` | Acceptance text on an issue before `agent:implement`. | Implement. Merge. |
| `llgenie-business-analyst` | Sharpen a versioned sentence through a pull request. | Implement. Merge. |
| `llgenie-status-keeper` | Board status. | Implement. Merge. |

Host-lane working takes precedence over CI (issue #2073). A red CI job is
evidence. The planner files a card for the lane in the table. It does not repair
the workflow file itself.

Each lane may run 10 workers. The host sets `kanban.max_in_progress_per_profile`
to 10 and `kanban.max_in_progress` to 130 (13 × 10). That pair is stated in
`agents/llgenie-planner/skills/llgenie-bot-orchestration/SKILL.md`. Extra cards
stay `ready`. A lane at 10 is not idle.

## Where the instructions live

| Layer | Path | Who edits it |
|---|---|---|
| Versioned soul and skills | `agents/<profile>/SOUL.md`, `agents/<profile>/skills/` | A pull request. Then `make sync-agent-profile PROFILE=<profile>` copies the tree into the Hermes home. The copy never deletes files the tree does not carry. |
| Versioned cron prompt | `agents/llgenie-planner/prompts/<job>.md` | A pull request. The live string is the `prompt` field of `~/.hermes/profiles/llgenie-planner/cron/jobs.json`. |
| Live Hermes home | `~/.hermes/profiles/<profile>/` | The running process. A longer live file is drift until a pull request versions it. |
| Kanban | `~/.hermes/kanban.db` | `hermes kanban`. One card is one assignment. |

Inside a lane's tree, `SOUL.md` is authoritative for lane rules and a `skills/` file
must not restate a SOUL-governed rule in contradictory terms; a rule change updates
every versioned restatement in the lane in the same issue and PR. The byte gates named
above (`sync-agent-profile`, `agent_lanes_check`) prove tree-to-live parity, not
internal consistency — the profile owner is the lane that fixes a contradiction in its
own tree (issue #3488; instances: https://github.com/asimov-agent/llgenie/issues/3484,
https://github.com/asimov-agent/llgenie/issues/3454).

`make fleet-sync-tick-install` installs `scripts/fleet_sync_tick.py`. That script
syncs each `llgenie-*` profile from the tree with no `--force`. A live file that
is newer than the tree, or a copy that would delete live lines, is refused and
named. `make profile-drift` is the host report of a tree copy that is a prefix of
the live rulebook (issue #928). Do not satisfy that report by a full profile sync
that overwrites the live file with the shorter tree copy.

`make check-tick-prompt` compares the live orchestrator prompt to
`agents/llgenie-planner/prompts/llgenie-orchestrator-tick.md` after stripping
exactly one trailing newline (issue #2159). `make check-cron-drift` does the same
for the other planner jobs (issue #2359). Exit 1 names the job and both lengths.
The tick job id is `cc5d2bd4083a`.

## The five planner cron jobs

All five run inside the gateway of profile `llgenie-planner`. They are not the
inactive `hermes-cron` unit. Each is about every 30 minutes. A pass that is more
than one interval late is a fleet outage in the tick's own report, not "the lanes
are idle".

| Job | Id | Versioned prompt | What a pass may do |
|---|---|---|---|
| `llgenie-orchestrator-tick` | `cc5d2bd4083a` | `llgenie-orchestrator-tick.md` | Measure the board, dispatch kanban cards, load un-PR'd `agent:implement` issues. No commit, no merge, no box tick. |
| `llgenie-auto-rebase-resolve` | `71c5192ebdba` | `llgenie-auto-rebase-resolve.md` | Dispatch `llgenie-pr-merge-conflict` for every open main-based pull request whose head does not contain the sha just fetched. Record once on issue #2652. |
| `llgenie-auto-approve-merge` | `db0a3e1a3d7c` | `llgenie-auto-approve-merge.md` | Run `~/.hermes/profiles/llgenie-planner/bin/cross_approve_recheck.sh`, which runs `make auto-merge-recheck`. Record once on issue #2652. |
| `llgenie-ci-monitor` | `857ee38c40ce` | `llgenie-ci-monitor.md` | Triage red main runs and red pull-request checks into the run-failure reactor. It does not merge. |
| `llgenie-fleet-sync-tick` | `79ab6036c411` | `llgenie-fleet-sync-tick.md` | The job is the script, not a model pass. Fast-forward clean checkouts. Sync profiles with no `--force`. |

Issue #2652 stays open. It is the rolling record, not a piece of work to close.
The approve line is `[sweep <UTC-stamp>] merged=N approved=N deferred=N`. The
rebase line is `[rebase-sweep <UTC-stamp>] dispatched=N rebased=N deferred=N`.

## One pass, in the order the board actually moves

The five jobs do not share a lock. A rebase can land in the same minute as an
approve. Read each report's `origin/main` sha before comparing them.

1. **Fetch.** The rebase prompt and the tick both fetch `asimov-agent/llgenie`
   `main`. A remote named `origin` that points at a fork is not that main.
   `~/repository/git/llgenie` is the sweeper checkout. A pass does not commit
   there. `~/.hermes/checkouts/llgenie-main` is the parent of new worktrees.
2. **Rebase what is behind.** A head that already contains the fetched sha is
   already-clean. `UNKNOWN` is decided with
   `git merge-base --is-ancestor origin/main <head>`. Drafts, `do-not-merge`, and
   engine-chore bumps are skipped. A stacked pull request (base is not `main`) is
   replayed onto its own base, not onto `main`. One card per pull request for the
   rebase itself (issue #824). The push uses plain `--force-with-lease` because a
   rebased head does not contain the old remote tip, so `--force-if-includes`
   would refuse it (issue #1960). The push may cancel a check run that was in
   progress at the old head. That cost is accepted (owner 2026-11-29). The rebase
   is not done until `git ls-remote` on the head repository equals the rebased
   sha (issue #3388). A dirty worktree is reported and not reset (issue #3385).
3. **Hand the red to the owning lane.** The rebase prompt says to push even when
   `check-docs` or unit is still red, record the red, and dispatch the owning
   lane onto that same branch. The planner does not open a second pull request
   and does not push `main`.
4. **Review against that head.** The reviewer reads the failed job log. A proof
   that does not name the current head is stale (issue #1293). `check-pr-acceptance`
   and `check-pr-acceptance-body` stay red until the tick names `run=<id>` or
   `command rc=<n> <sha>` for the criteria this pull request actually delivers.
   An unticked box is not a license to tick it from the dispatch text.
5. **Approve and merge only a concluded-green clean head.** The approve prompt
   loads `llgenie-cross-approve`. A pull request opened by `andyholst` is approved
   as `asimov-agent`. A pull request opened by `asimov-agent` is approved as
   `andyholst`. GitHub returns 422 on a self-approval. The other token comes from
   `gh auth token --user` inside the sweeper script. It is never printed and it
   is never written into the prompt. A red check, a queued run, or a run that has
   not concluded is deferred. The script does not pass `--admin` while a check is
   red. `DIRTY` is not merged; it goes back to step 2. Green and `BLOCKED` on
   `REVIEW_REQUIRED` is the set step 4 of the approve prompt explains with
   `make auto-merge-explain` when the sweep merged nothing.

Lanes are turn-based. A card runs, the worker exits, and the next cron is what
picks up the next card. Ten workers on a lane means ten cards in `running`. The
rest wait.

## A red pull request

`scope` and `guard` on a pull request are usually these make targets, matched by
the failed step name, longest name first:

| Failed step contains | Owning lane | What "fixed" means |
|---|---|---|
| `check-pr-acceptance-body` | `llgenie-pr-reviever` | The pull request's own acceptance boxes carry a proof for this head. The same make target on two pull requests is two pieces of work. |
| `check-pr-acceptance` | `llgenie-pr-reviever` | The linked issue's boxes that this pull request delivers are proved at this head. |
| `check-pr-commit-checkboxes` | `llgenie-ci-pipelines-maintainer` | The commit range carries at least as many ticked `- [x]` lines as the body's acceptance items, and no unticked acceptance box (issue #2519). |
| `check-pr-closing` | `llgenie-ci-pipelines-maintainer` | A claimed issue has the same adjacent close in the commit and in the pull request body. `Issue: #N` counts only when that adjacent close is present. A subject or title ending in `(#N)` is also a claim. |

A shared assertion on the default branch, such as one unit test that fails on
every head for the same reason, is one card on its existing vehicle. It does not
absorb the four checks above. A lane under its cap takes the next unowned
concluded red.

The host planner, on the 2026-11-30 measurement below, also runs
`python3 "$HOME/.hermes/profiles/llgenie-planner/bin/red_head_dispatch.py" --apply`
from the live tick prompt and the live rebase prompt. That script is not in this
tree. The open vehicle is issue #3430 and pull request #3431. Until that vehicle
is on `main`, this page does not describe the script as versioned behaviour. The
versioned rebase and tick prompts on this commit dispatch the owning lane in
prose. They do not name that script.

## Why a repaired pull request is red again after the next rebase

The acceptance proof is bound to a head. The rebase soul pushes when `main` moves,
even if the reviewer just ticked that head and even if CI is still running. The
new head does not contain the old proof. `check-pr-acceptance` and
`check-pr-acceptance-body` fail again. The next tick sees a new concluded red and
cards it again. The approve cron then sees either a red head or a run that the
rebase just cancelled, and it records `merged=0`.

That sequence is the three prompts running as written. It is not a silent lane.
A card in `done` with a summary that names an older sha is a finished assignment,
not a green pull request. Re-read `gh pr view <n> --json statusCheckRollup,headRefOid`.

Measured 2026-11-30, after the 10:39 rebase pass onto `f51aa6e` (35 pull requests,
one card `t_5eb82210`) and the 10:40 approve pass: `merged=0 approved=0 deferred=37`
(13 red, 24 still running). At 10:49 the open set was 31 pull requests: 7
concluded red, 16 in flight, 2 green but `DIRTY`, 6 with no check rollup yet.
`origin/main` had already moved to `b5cf0977` during that rebase pass and later
to `99077b0f`. The next rebase pass repeats step 2 for any head that does not
contain the sha it fetches.

## Issues

`agent:implement` is the work-queue label. The tick's backlog step lists open
issues with that label and cards the ones that have no pull request and no live
card. Parked issues (`#1343`, `#1345`, `#1346`, and any other issue the owner
parked) stay parked until the owner adds `ready-to-go`. The planner does not add
`agent:implement` until the product manager has written acceptance.

A pull request is the vehicle. The planner does not open a second pull request
for an issue that already has one. `do-not-merge` is the reviewer's hold; lifting
it is the dispatcher's, and only with the reason closed.

The in-repository `issue-bot` workflow is a separate CI leg. It implements at most
three issues per UTC day and never merges. It is not one of the five host cron
jobs. [`docs/BOTS.md`](BOTS.md) is the reference for that leg.

## What was synced on 2026-11-30

Compared live `jobs.json` prompts to this tree at `99077b0f`, after stripping one
trailing newline:

| Job | Equal | Live bytes | Tree bytes |
|---|---|---|---|
| `db0a3e1a3d7c` approve | yes | 1996 | 1996 |
| `79ab6036c411` fleet-sync | yes | 1423 | 1423 |
| `71c5192ebdba` rebase | no | 4108 | 3486 |
| `cc5d2bd4083a` tick | no | 22122 | 21106 |
| `857ee38c40ce` ci-monitor | no | 1698 | 2562 |

The approve prompt on the host and in the tree both name `llgenie-cross-approve`
and `cross_approve_recheck.sh`. Pull request #3408 is merged. The tick step that
tells the planner to dispatch per pull request is on `main` through pull request
#3397. The skill paragraphs for that rule are pull request #3399, which was still
open at this measurement. The extra host sentences in the rebase and tick prompts
are the dispatcher paragraph tracked by #3430 and #3431. The ci-monitor prompt on
the host is shorter than the tree; the drift gate reports that the other way
round. None of those three mismatches was repaired by copying one side onto the
other for this page.

`make check-cron-drift` and `make check-tick-prompt` are how the next reader
checks the table. A green drift gate means the live prompt and the versioned file
match. It does not mean every open pull request is green.

## What a pass refuses

- Print a token, or write `APPROVER_TOKEN` into `jobs.json`.
- `gh pr review --approve` as the author of that pull request.
- `gh pr merge --admin` while any check is red, queued, or unfinished.
- Tick an acceptance box whose tick does not name `run=<id>` or a command exit at that sha.
- `closes`, `fixes`, or `resolves` on an issue whose boxes are not proved against the landed head.
- A commit subject or a pull request title that ends with `(#N)`.
- Push `main` by hand. The approve cron is the merge path.
- `sync-agent-profile` with a force that replaces a longer live soul or skill with the tree copy.
- Edit `~/.hermes/**/cache` or scratch copies of a skill. Cron loads the profile's `skills/` directory.
- Copy `llgenie-bot-orchestration` into the other twelve profiles. Only the planner has that skill.
- Prune worktrees, or reset a dirty sweeper checkout.
- Kill a live kanban card with a raw signal. A card whose only named `PR #N` has merged is completed with `hermes kanban complete`, and `--force` when the card is still claimed.

## How to re-read the board

```bash
make check-tick-prompt
make check-cron-drift
make profile-drift
gh pr list --repo asimov-agent/llgenie --state open --limit 100 \
  --json number,mergeStateStatus,reviewDecision,statusCheckRollup
```

The cron reports are
`~/.hermes/profiles/llgenie-planner/cron/output/<job-id>/`. Quote the pass's
`merged=` or `dispatched=` line and the `origin/main` sha it names. A `done`
kanban card is evidence about that card. The pull request is green only when its
own check rollup says so at its current head.
