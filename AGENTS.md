# Project Instructions for Hermes Agent in llgenie

MUST: follow this file over habit and memory.
NEVER: skip these rules to be “helpful.”
If unsure, ask before acting.

You are working in a small, self-contained repository that serves GGUF models
locally via llama.cpp's `llama-server`. This file defines the agent's durable
workflow. Follow it for any change.

## Execution environment

- **Foreground `terminal` calls run on the real host** (`~/repository/git/llgenie`).
  This is a plain macOS host with `node`/`npm`, `nerdctl` (Colima containerd),
  a gguf Python 3.10 venv at `~/llama-gguf-tools/.venv`, and a populated
  `~/models/**/*.gguf` tree. There is no separate sandbox — the host is canonical.
- Verify through the Makefile with real output. Prefer `make <target>` over
  hand-running the underlying tools so the defined gates are exercised.
- **Every command a CI workflow runs must be a `make` target** (or a `gh`/`git`
  orchestration call that has no repo logic). Never call `python3 scripts/…` or a
  `scripts/*.sh` directly from a workflow — that bypasses the Makefile and makes the
  command unreusable locally and by the pipeline. If a workflow needs a script, give
  it a make target (e.g. `fix-bot-sweep`, `fix-bot-report`, `agent-image-ref`,
  `fix-loop-image`) and call that. The wiring guard (`make check-wiring`) enforces
  that every script is wired to a target CI runs.

## OpenSpec is the checklist of record (MANDATORY)

Before implementing/answering a work request, convert it into an OpenSpec change
in this repo and drive it with the Dockerized CLI:

```bash
make openspec-new NAME=<kebab-name>        # openspec new change <name> via the container
# write proposal.md[/design.md] + specs/<cap>/spec.md + tasks.md
make openspec-validate NAME=<kebab-name>   # must pass before you claim done
```

Rules:

- **OpenSpec change + tasks FIRST, then implementation.** For every change,
  create the OpenSpec change (`make openspec-new NAME=<name>`) and write
  `proposal.md` + `specs/<cap>/spec.md` + `tasks.md` BEFORE implementing any code
  and BEFORE creating the feature branch or opening the PR. This keeps every
  change spec-tracked from its start (review-required discipline).
- **Create/validate through the CLI, never by hand-writing the change dir.**
  The CLI runs inside the `openspec/` container with the repo mounted at `/repo`
  (RUNTIME auto-detected: nerdctl → docker). `openspec/` Dockerfile +
  `docker-compose-files/openspec.yaml` define it; `make openspec-image` pulls it from GHCR
  (or builds it when its Dockerfile hash is not published yet).
- **Every implemented step maps to a task.** Keep `openspec/changes/<name>/tasks.md`
  as a tracked `- [ ]` checklist. **Tick each task the moment the work is verified** —
  never complete work while leaving the checklist item unticked.
- **Validate before declaring done:** `make openspec-validate NAME=<name>` must exit 0.
- **A change is "done" only after the loop gate is green** (see below). The final
  task in `tasks.md` MUST be a verification you can tick the moment the work is
  done — never a command like "run make phase7-archive" (which doesn't exist here)
  and never the loop command itself.
- **All changes MUST be committed and pushed to the current feature branch.** Do
  NOT wait for a human to ask. Commit each batch of completed work with a typed
  Conventional Commit message and push it to `origin feat/<branch>` as you go, so
  work never sits uncommitted. Never force-push / rewrite history, never commit
  `.env` or real secrets, and never push directly to `main`.
- **Every work item's GOAL lives in the GitHub issue; the issue drives the whole
  lifecycle (MANDATORY).** Each work item starts as a GitHub issue (the *issue
  file*). The issue's goal, the feature branch, the OpenSpec change, and the PR
  that closes it are one pipeline — the issue is the root, and every downstream
  artifact must trace back to it and describe the SAME objective:
  - **Issue → feature branch → OpenSpec change → code → PR.** Creating an issue
    means a feature branch will be created off `main` for it, that branch carries
    the OpenSpec change (created first) + the implementation, and the work ends
    by opening the PR against `main` from that branch. The PR body MUST reference
    the issue so the issue and PR are linked.
  - **Sync-back is bidirectional and continuous — even when BOTH an issue and a
    PR already exist.** If you change the OpenSpec change (`proposal.md`,
    `specs/**/spec.md`, `tasks.md`), you MUST update the issue body AND the code /
    files accordingly so the implementation reflects the OpenSpec change — and
    vice-versa. The OpenSpec change is the checklist of record and the driver of
    the code; the issue is what a reviewer reads to understand the PR. They must
    NEVER contradict each other. Any change to one MUST be mirrored in the others
    in the same commit batch:
    - change **goal** (scope/objective/acceptance, the `Why`/`What Changes` of
      the proposal) → update the issue body AND the OpenSpec change AND the code
      it implies, together;
    - change **code** (implementation) → make sure it matches the OpenSpec spec
      and is reflected in the issue;
    - change **OpenSpec** (proposal/spec/tasks) → update the issue and, where the
      spec implies a code change, the code.
  - Treat any drift between the issue, the OpenSpec change, and the code/files as
    a workflow defect. The OpenSpec change is the referee: if there is a conflict,
    the code and the issue must conform to the OpenSpec change, not the reverse.
  - **Alignment is a checked step, not an assumption (do it at every "done" claim).**
    Before reporting an issue/PR as ready (and before `make loop` finalization),
    *actively verify* the three artifacts agree: read the current issue body and diff
    the key claims (goal, interface, requirements, acceptance) against
    `proposal.md`/`spec.md`/`tasks.md`. Flag and fix any contradiction — do not assert
    "aligned" without running the check. This applies to naming, requirements
    (ADDED/MODIFIED/REM), constants/logic terms (e.g. dynamic-vs-hardcoded), and
    acceptance wording.
  - When starting/resuming work, if the issue's goal and the OpenSpec change are
    out of sync, reconcile them FIRST (update whichever is behind to match the
    intended goal) before implementing.
  - If a work request arrives without an issue (e.g. ad-hoc chat), create the
    GitHub issue as part of converting it into an OpenSpec change and a feature
    branch, so every OpenSpec change and PR trace to a GitHub issue that mirrors
    the goal.
  - **Out-of-scope work is a SEPARATE, linked issue — never prose (MANDATORY).**
    Every issue and PR body MUST close its scope with an explicit `Not covered` /
    out-of-scope section, and EACH item in it MUST be filed as its **own** GitHub
    issue, linked in BOTH directions: the issue/PR names the side issue (`#N`),
    and the side issue states which issue/PR it came from. Never leave
    out-of-scope work as prose in the original body (a reviewer cannot track it)
    and never fold it into the original scope. Separating them keeps each issue
    one objective: the original PR ships only its own change and the deferred
    behaviour becomes a first-class, linkable work item. Example: #223 fixed the
    order-brittle registry-sync tests and deferred the ranking rule to #225 — the
    PR's `Not covered` names #225 and #225 links back to #223.

## Git workflow — feature branch + PR (MANDATORY)

Every piece of work (bug fix, feature, tooling, docs) MUST be developed on a
**dedicated feature branch** off `main`, never directly on `main`. Work is only
merged into `main` through a **pull request**. This matches the remote's branch
protection (direct pushes to `main` are not allowed for new work).

**ALWAYS SYNC TO LATEST `main` — EVERY time, before and during any work (MANDATORY, unconditional).** This is NOT optional and NOT "on resume only" — it runs at the START of every session AND before you create/resume a feature branch AND immediately before you push/PR:

```bash
git fetch --all --prune
git fetch origin main
git merge-base --is-ancestor origin/main HEAD 2>/dev/null \
  || git rebase origin/main        # if not already at/after main, rebase onto it
# if rebase fails on conflicts: resolve them yourself (edit the conflicted files,
# git add, git rebase --continue) — resolving conflicts on the branch is YOUR job,
# not something to hand back.
```

- **Each agent works in its own git worktree, every time (MANDATORY).** Never edit
  the user's checkout (`/home/asimov/repository/git/llgenie` on Linux,
  `/Users/andy/repository/git/llgenie` on macOS). Leave that checkout on the branch
  the user left there. One agent, one worktree, one feature branch. A second agent
  uses a second worktree. Do not reuse another agent's worktree, and do not
  `git switch` the feature branch in the user's clone.
  ```bash
  git fetch origin main
  mkdir -p ../llgenie-wt
  git worktree add -b feat/<kebab> ../llgenie-wt/<kebab> origin/main
  cd ../llgenie-wt/<kebab>
  ```
  All edits, commits, `make` gates, and pushes happen in that worktree. `make test-unit`
  already mounts the parent repo when `.git` is a file, so the unit tests run from the
  worktree.
- **Before creating a feature branch**, fetch `origin/main` and cut the worktree from
  that tip with the `git worktree add -b` command above.
- **Before resuming an existing feature branch**, reuse `../llgenie-wt/<kebab>` when
  it is already a worktree of that branch. If the branch exists and the directory
  does not, attach it, then rebase onto `origin/main` before touching any code:
  ```bash
  git fetch origin main
  git worktree add ../llgenie-wt/<kebab> feat/<kebab>
  cd ../llgenie-wt/<kebab>
  git merge-base --is-ancestor origin/main HEAD 2>/dev/null || git rebase origin/main
  ```
- **Right before you push / open a PR**, from that same worktree, re-run the
  fetch+rebase above ONE final time so the PR is never behind. Then run
  `make lane-preflight` (issue #1058): it runs the FAST gates (`lint`,
  `check-workflows`, `check-wiring`, `check-docs`, `check-pr-hygiene`,
  `openspec-tasks-check`) and prints one line per gate plus a final `preflight: OK`
  or `preflight: FAILED (n)` — commit first, because it refuses a dirty tree so the
  verdict describes the tree the PR would actually carry, not an unpushed worktree.
  A gate outside that set can be checked on demand with
  `python3 scripts/lane_preflight.py run --gates <gate> [...]`.

- **Why:** `main` moves whenever another PR merges. A branch that falls behind
  `main` will be rejected at the merge gate (issue #9: never merge a PR that is
  behind main) and blocks itself on later work. Rebase (replay your commits on
  the new tip) rather than `merge` when you can, so history stays linear and the
  diff stays minimal; resolving merge conflicts from a rebase on your OWN branch
  is your responsibility.
- **Force-push is allowed ONLY on your own unpublished/PR feature branch** after
  a rebase you just performed — never force-push a shared branch or `main`, and
  never force-push to rewrite another commit's history. After rebasing a
  branch that already has an open PR, `git push --force-with-lease` is the
  correct way to update it.
- **Squashing your own PR branch before review is allowed (when the user asks).**
  While the PR has no approving review yet and every commit on the branch is your
  own, you may squash the branch into ONE Conventional Commit that references the
  issue (`git reset --soft origin/main && git commit`, after the fetch+rebase above)
  and update the PR with `git push --force-with-lease origin feat/<name>`. Once a
  reviewer has engaged, review fixes go on top as normal commits again (see "PR
  review comments"); never squash `main` or a branch someone else pushed to.

1. **Before starting, add your own worktree off the latest `main`:**
   ```bash
   git fetch origin main
   mkdir -p ../llgenie-wt
   git worktree add -b feat/<kebab-name> ../llgenie-wt/<kebab-name> origin/main
   cd ../llgenie-wt/<kebab-name>
   ```
2. **Do the work in that worktree** — create/update the OpenSpec change, write
   `proposal.md` + `specs/<cap>/spec.md` + `tasks.md`, implement the code, and
   tick each task as it's verified.
3. **Run the loop gate** (`make loop`) — it must be GREEN, and
   `make openspec-validate NAME=<name>` must pass, and every task in
   `tasks.md` must be ticked (`- [ ]` → `- [x]`), before the branch is ready.
4. **When all tasks are completed AND verified**, push the branch to the **fork**
   (`origin`) and open a PR against the **UPSTREAM** (`asimov-agent/llgenie`):
   ```bash
   git push -u origin feat/<kebab-name>
   # PR must ALWAYS target the upstream main, from the fork's branch:
   gh pr create \
       --repo asimov-agent/llgenie \
       --base main \
       --head andyholst:feat/<kebab-name> \
       --title "feat: <kebab-name>" \
       --body "Completes OpenSpec change <name>.<br>Issue: [#84](https://github.com/asimov-agent/llgenie/issues/84)<br>Loop gate GREEN, openspec validate passes, all tasks ticked."
   ```
   **Rules (MANDATORY, every single PR):**
   - The **base** repo is ALWAYS `asimov-agent/llgenie` (the upstream/mainstream).
   - The **head** repo is `andyholst/llgenie` (the fork). Use `andyholst:feat/<name>`
     (not just `feat/<name>`) so `--repo asimov-agent/llgenie` finds the branch.
   - Push the branch to `origin` (the fork) with `git push -u origin feat/<name>`.
   - NEVER create a PR against `andyholst/llgenie` (the fork). The PR always goes
     to the upstream.
   - NEVER push directly to `main` on either repo.
   - **A PR that implements an issue MUST close it — `closes #<issue id>`**
     (the deliberate closing keyword GitHub uses to link a PR to its issue, so
     merging the PR closes the issue). Three cases, no fourth:
     - **The PR implements the issue:** the body MUST end with `closes #<n>`.
       Measured on `main` (`4d999e3`), 13 of the last 38 merged PRs carried no
       closing reference — an issue whose implementation merged was left open, or
       was closed by hand with no implementing PR (#321: closed manually at
       02:47:40Z, and the defect it names still reproduces — run `38841759439`,
       `failure`, 0 jobs).
     - **The PR implements only PART of the issue:** the body MUST NOT close it.
       The issue stays open and the body names what remains as its own linked work
       item in `Not covered` — never prose the next reader has to find (#290 left
       #279 open with its remaining half described only in the PR text).
     - **The PR implements no issue** (a pure chore): say so in `Issue:`, name the
       change instead, and open a tracking issue if the change needs one.
   - **NEVER close an issue by hand while a PR implements it.** The PR closes it on
     merge; a hand-closed issue whose PR is still open (or never existed) makes the
     issue's state stop being evidence about the code.
6. Keep each PR to one change/OpenSpec change. Rebase or merge `main` in when the
   PR goes stale; never force-push shared branches.
7. **CI merges a green, conflict-free PR; the agent never merges it by hand
   (MANDATORY, durable).**
   - The `auto-merge` job in `.github/workflows/ci.yml` squash-merges a pull
     request that is **green and conflict-free**, with the branch deleted, no
     human click required. Green means every PR-relevant job of that run passed;
     conflict-free means `mergeStateStatus == CLEAN` — so a `DIRTY` (conflicting),
     `BEHIND` (stale), `BLOCKED` (required check or review pending) or draft PR is
     left alone, as is any PR whose head moved after the run started
     (`--match-head-commit`).
   - **The scope is narrow on purpose:** `pull_request` events only, a non-draft
     PR, a head that is **this repository or the owner's fork**
     (`andyholst/llgenie` — the branch every agent PR is pushed to), and a head
     branch that is not `main`. Any other fork stays manual. A fork head is merged
     **without** `--delete-branch`: the base token cannot delete a branch in the
     fork, so its branch is kept (and printed in the log), which is not an error.
   - **`do-not-merge` is the human hold.** A reviewer who is mid-read labels the
     PR and CI defers to them; the job prints the hold and exits 0, it is never a
     red run. An unbound `closes #n` is the other failure mode and it is loud:
     after the merge `make verify-closure PR=<n> REPO=<repo>` reads the PR's own
     closing references and fails, naming the issue, when one is still open.
   - The agent still never runs `gh pr merge` itself (no squash, no rebase, no
     merge commit, no `--admin`, no `--auto`) and never pushes to `main`. When the
     work is done it pushes the branch, updates the PR body, drives the PR green,
     and **stops**, reporting the PR URL: the CI job lands it, or a human does.
   - "Push to mainstream" means: the PR targets `asimov-agent/llgenie:main` and is
     green and mergeable. Landing it is CI's action (or the reviewer's, when the
     job defers).
   - Images reach GHCR only through that path: after the merge, the CI run on
     `main` builds, tests and then pushes each engine image. The merge is made with
     the owner PAT for exactly that reason — a merge made with the job token starts
     no workflows, so that run would never happen.

## Host-side task pacing (MANDATORY, durable)

- **One issue/PR at a time.** The host agent works exactly one work item at a
  time: issue → OpenSpec change → branch → PR. A second lane starts only after
  the current lane has been pushed. One interactive agent, one active lane.
- **Never foreground-wait on a CI pipeline.** After pushing a lane, the agent
  does NOT idle on `sleep`/poll chains waiting for that run to finish. The wait
  is set as a **background watching task**: a poll loop (with completion
  notification) that reports the run's conclusion, its failed steps, and
  `mergeStateStatus` when it ends.
- **Move to the next issue immediately.** While a lane's CI runs in the
  background, the agent starts the next issue/PR on the board (fresh worktree,
  OpenSpec change first) instead of blocking on the previous pipeline.
- **A pushed lane with CI in flight is DONE for scheduling (MANDATORY, durable;
  issue #2999).** The moment a lane is pushed, the agent's next foreground
  action is the next board issue — issue → OpenSpec change → worktree → gates →
  PR — never an idle `sleep`/re-poll chain and never holding the board because
  a CI verdict is pending. All CI re-polling lives in the background watcher
  task; a turn that only polls a pending pipeline between two lane starts is a
  pacing violation a reviewer can cite.
- **Return to the board at the end.** Once all lanes are pushed, re-poll every
  PR until each is fully GREEN and armed (auto-merge/auto-approve; rebase onto
  the latest `origin/main` whenever `mergeStateStatus` is `BEHIND`/`DIRTY`).
  The agent never merges by hand (see the CI merge rules above).

## Every issue carries the problem, why, the fix and the benefit — then the technical solution (MANDATORY, durable)

An issue is the root of the pipeline — issue → feature branch → OpenSpec change → code → PR →
`closes #n` — and it is the text an implementer starts from. A body that lists machine fields is
readable only by the run that filed it, so **every issue carries these six sections, in this order**:

```markdown
## Problem              what is wrong, observed — the measured symptom, never the ticket title
## Why it matters       the consequence of leaving it: what breaks, what it costs, what it blocks
## How we fix it        numbered, plain language — what changes, and why that addresses the cause
## Benefit              what the reader gets once it is fixed; what stops happening
## Acceptance criteria  one `- [ ]` item per provable outcome — what "done" looks like, tickable
## Technical            LAST, and the only technical section: files, targets, tests, gates, measured numbers
```

`## Not covered` is optional and, when present, sits between `## Acceptance criteria` and
`## Technical`. Each item in it names the issue it was filed as — out-of-scope work is its own linked
issue, never prose.

- **One renderer, never a hand-built body.** `scripts/issue_body.py::render` is the ONLY place those
  headings are spelled. Every producer that files an issue renders through it:
  `security_issues.body_for`, `code_review.issue_body`, `run_failure_reactor.issue_body`,
  `engine_skill_gap.issue_body`, `registry_change_issue.render`, `architecture_bot.render_issue`,
  `queued_run_alarm.file_label_issue`. A change that adds a producer adds it to
  `issue_body.PRODUCERS` in the same change.
- **The dedupe marker is the body's first line, unchanged.** Every producer's idempotence reads its
  marker back (`security_issues.MARKER_RE`, `filed()` in `code_review`/`run_failure_reactor`,
  `registry_change_issue`'s marker search, `queued_run_alarm.label_marker`). Restructuring a body
  must never cost a producer its memory of what it filed.
- **The mapping to a PR body is fixed**, so the two cannot drift: issue `Problem` ↔ PR `Issue:`,
  `How we fix it` ↔ `Fix:`, `Benefit` ↔ `Benefit:`, `Technical` ↔ `Technical:`. The PR body has its
  own gate (below); the issue body has `make check-issue-bodies`.
- **The agent legs enforce it on issues no script wrote.** `issue-triage`'s `REFINED:` block and
  `issue-refiner`'s `RESTATED:` block carry the same six sections — those two legs are the only
  mechanism that reaches a human-written issue.
- **`make check-issue-bodies` is the gate** (`scripts/check_issue_body.py`, inside `ci-unit`, and
  classified in `scripts/issue_bot_gates.py`): it fails on a producer that hand-builds a body, a rendered body
  missing a section / out of order / with `## Technical` anywhere but last, `## Acceptance criteria`
  with no `- [ ]` item, an `AGENTS.md` that has lost this section, and an issue skill that no longer
  states the shape. `make issue-bodies-report` prints what it reads.

## An issue's numbers name the commit they were measured on (MANDATORY, durable)

An issue that asserts a count, a file path or a line number is making a claim about **one commit**. Name
it in `## Technical`, and take `main` from the API — never from the checkout you happen to be standing in,
which is routinely parked on a feature branch:

```bash
gh api repos/asimov-agent/llgenie/commits/main --jq .sha      # the sha the issue will cite
git worktree add --detach ../llgenie-wt/<name> origin/main    # a read-only tree of that sha
```

State the counting method beside every number a reader could reproduce differently: targets come from
`make -qp`, not a line regex; "files containing the call" and "test modules containing the call" are
different denominators and both must be named. When two populations share a number, name the population —
a count that is right but answers a different question is worse than no count.

A number that is challenged is **re-measured, and the body is corrected** — not just a comment, because the
implementer reads the body. The comment carries the delta: the claim, what was filed, what it measures, and
whether the correction rescopes an acceptance criterion. Six issues were once filed against a PR tip while
claiming `main`; three needed rescoping after an independent re-measure.

## Every PR body and commit message carries the issue, the fix and the benefit (MANDATORY, durable)

A commit and a PR are read on their own. A reviewer, a `git log`, a `git bisect` must learn from
them what the **issue** was, how the change **solves** it and what the **benefit** is, without
opening the issue. An empty, placeholder or subject-only message is a defect, never a shortcut.

- **NEVER an empty or placeholder message.** Not a commit `-m "update"` / `-m "fix"` / `-m ""` /
  `-m "wip"`, and never a PR opened with no `--body`, `--body ""` or `--body "-"`. A body that says
  nothing is the same defect as no body at all.
- **The subject is a typed Conventional Commit:** `type(scope): imperative summary`. It is the index
  entry, not the explanation — it does not replace the body.
- **The body carries three labelled parts, in this order:**
  - `Issue:` — the problem or goal, naming its number (`#313`). State the measured symptom, not the
    ticket title.
  - `Fix:` — the mechanism that solves it: what changed, and why that change addresses the cause
    rather than the symptom.
  - `Benefit:` — what the change buys, and what it prevents from now on.
- **Then the technical extension** as a `Technical:` part: the files, functions, make targets, tests
  and gates the change touches, plus any measured number that proves the claim — the detail a
  reviewer needs to verify the work without re-deriving it.
- **A PR that implements an issue closes it — `closes #<issue id>` in the body** (required above); a
  partial implementation does not close it and names what remains as a linked work item. The commit
  references the issue, the PR closes it. Both exist for every change, both carry the three parts.
- **The in-repo producers follow the same rule.** `engine-bump.yml`, `issue-bot.yml` and
  `registry-sync.yml` build their commit message and PR body this way — a bot's commit is read by the
  same reviewer as a human's.

`make check-pr-hygiene` (`scripts/check_pr_hygiene.py`, run by `ci-unit`) is the gate: it reads every
producer the repository owns and fails on a commit with no message, a placeholder message, a subject
that is not a typed Conventional Commit or no body, on a PR opened with an empty or placeholder body,
and on an `AGENTS.md` that no longer carries this section. `make pr-hygiene-report` prints what it
reads.

## A PR that implements an issue closes it — the keyword must be adjacent to #N in the body (MANDATORY, durable)

A PR that implements an issue MUST carry the closing keyword in its **body**, directly before the
issue reference: `closes #1327` (or `fixes #N` / `resolves #N`), with nothing between the keyword and
the `#` but horizontal space. That exact adjacency is what GitHub's reference parser reads — a bare
`#N` in the **title**, a number only in the first-line prose, or a keyword with markdown between it
and the reference (`closes **#1327**`, `closes:#1327`) does **NOT** close the issue, and a merge leaves
it OPEN silently. Measured on main `010ea8d9`: PR #1328 read `Addresses and closes **#1327**` and
merged, yet #1327 stayed open (`closedAt:null`); PR #1326's first line `Fixes #1322` closed correctly.

`make check-pr-closing` (`scripts/check_pr_closing.py`, run by `ci-unit` and, on the cheap jobs, by
`ci.yml` and `scope.yml`) is the gate. It fails RED when an `agent/*` PR names an issue but carries
no adjacent closing keyword, and when this section is deleted. The report names the issues the body
refers to, so a lane sees precisely what GitHub will leave open.

The commit GitHub writes on a squash merge uses the pull request's own commit messages as its body
(`squash_merge_commit_message=COMMIT_MESSAGES`, measured on the repository settings). The gate joins
`git rev-list --no-merges PR_BASE..HEAD`. A claim is an `Issue: #N` line, or a commit subject or
pull-request title that ends in `(#N)`. Each claim must be an adjacent close in that joined text.
When the workflow passes the pull request body, the adjacent closes in the body and in the joined
commit text are the same set. A change that claims nothing and closes nothing passes, including a
push to `main` whose range is empty. A `#N` that is only prose, including a remainder under
`Not covered`, is not a claim. A partial that must stay open does not use `Issue: #N` or a trailing
`(#N)` for the issue it leaves open. The linux unit job passes the body into `make ci-unit`. The
branch name is `PR_BRANCH`, because `PR_HEAD` is the git revision the author gate reads (issue #1417).

## The ticked acceptance checklist is a three-mirror rule: issue body, PR body, commit text (MANDATORY, durable)

An acceptance criterion is ticked **once, at verification time**, and the same ticked set appears in
all three places a reviewer can read it: the **issue body** (lifecycle), the **PR body** (review), and
the **commit text GitHub lands on main** (permanent record). A squash merge uses the PR's own commit
messages as the merge commit body (`squash_merge_commit_message=COMMIT_MESSAGES`), so whatever the
implementation commit says is what main permanently says about the issue. Measured defect: PR #2509
merged as `49f0cc3be` carrying `checked=0 unchecked=3` — three unticked `- [ ]` acceptance boxes in
the main commit text.

The tick belongs to the verification moment, and closing is not a substitute: GitHub's auto-close is a
state flip with no evidence attached, and it does not tick anything. A merged PR with a `closes #N`
whose acceptance boxes are unticked is a merged PR with no evidence it accomplished its acceptance.

- Before pushing, the implementation commit ENDS with a ticked `Acceptance:` block mirroring the PR
  body's `## Acceptance criteria` items, each with its proven evidence — the tick happens once, at the
  verification moment, and travels with the close. Do not tick the body and leave the commits behind.
- `make check-pr-commit-checkboxes` (`scripts/check_pr_hygiene.py commit-checkboxes`, a live-body gate
  in `ci.yml`'s guard job, classified in `scripts/issue_bot_gates.py::DEFERRED` like `check-pr-closing`)
  fails RED when a bot range's commit text carries an unticked `- [ ]` under an acceptance heading, or
  when the PR body's declared acceptance items have no ticked `- [x]` mirror in the joined commit text.
- `scripts/auto_merge.py::commit_checkbox_hold` re-runs the same findings against the LIVE commits and
  body in the merge lane: an unmirrored PR is deferred before `gh pr merge` fires, beside the green and
  mergeability gates. The hold is a deferral, never a red run.
- A human-only range is skipped, never failed; unticked boxes outside an acceptance heading are not
  this gate's business.

## A PR's commits are authored through an allowed email — no one else

A commit's author is the attribution every reader trusts: `git log`, `git blame` and `git bisect` all
answer "who wrote this" from it. Two identity addresses may author a PR's commits, and no others:

```
andy.holst@protonmail.com
support@docondee.com
```

- **The EMAIL is the gate, and the display name is informational.** GitHub's squash of a PR commit writes
  the name from the account PROFILE, not the committer, so `Andy <andy.holst@protonmail.com>`,
  `andyholst <andy.holst@protonmail.com>` and `Mr. Asimov <support@docondee.com>` are the same two people
  under other spellings and they PASS (issue #840). Rewriting history to satisfy a field the committer
  cannot set is the wrong fix. A foreign ADDRESS fails whatever the name says — `Andy Holst
  <someone@else.example>`.
- **Every bot identity fails.** `github-actions[bot]`, `llgenie fix-bot`, `Hermes Agent`,
  `asimov-agent` and `llama-ai-agent` are outside the allowlist; the repo's own workflows therefore
  commit as `Asimov Agent` (`fix-bot.yml`, `issue-bot.yml`, `rebase-bot.yml`, `engine-bump.yml`,
  `engine-bump-rebase.yml`, `registry-sync.yml`). An automation that stamps the token owner's LOGIN
  (`gh api user --jq .login` → `asimov-agent`) is a violation, which is why those workflows pin the
  identity even though the PUSH and the PR still use `BUMP_TOKEN` (issue #136).
- **The scope is the commits a PR ADDS** (`git rev-list --no-merges <base>..<head>`). A merge commit
  is skipped — its author is the merge machinery, not the PR's — and a commit already reachable from
  the base branch is someone else's landed work. So the merge commit GitHub writes on `main` (authored
  `GitHub <noreply@github.com>`) never trips the gate, and neither does history on `main`.
- **A `Co-authored-by:` trailer is attribution too.** A commit whose author is allowed but whose
  trailer names anyone else fails, under its own finding key.
- **Remediation for a branch that is already off the allowlist:** set the identity
  (`git config user.name "Andy Holst"` / `git config user.email andy.holst@protonmail.com`), then
  `git rebase --reset-author` (or `git commit --amend --reset-author`) and
  `git push --force-with-lease` on your OWN PR branch (AGENTS.md allows the force-push there).

`make check-pr-authors` (`scripts/check_pr_authors.py`, run by `ci-unit`) is the gate: it reads the
PR's commit range, every `Co-authored-by:` trailer, the repository's producers, and the presence of
this section (so the rule cannot be deleted silently). `make pr-authors-report` prints every commit in
the range with its verdict. `PR_BASE` / `PR_HEAD` bound the range (defaults `origin/main` / `HEAD`);
`ci-unit` runs it with no range on a push to `main`, where the static half still applies.

## Every workflow file is validated before it can merge (MANDATORY, durable)

GitHub REFUSES a whole workflow file whose `${{ ... }}` expression it cannot parse, and the refusal is
silent: the run arrives `status=completed`, `conclusion=failure`, with **zero jobs**, a `name` equal to
the file PATH, and no log at all (`gh run view <id> --log-failed` → `log not found`). Measured on `main`
(issue #330): `.github/workflows/engine-bump-rebase.yml` was refused on every workflow-touching push
because of one comment inside the `rebase` job's `run: |` block —

```yaml
        run: |
          # folded into one `${{ ... }}` so the mode this run took is readable in the log.
```

Rules that follow:

- **A `#` line inside a `run:` block scalar is SCRIPT TEXT, not a YAML comment.** GitHub evaluates every
  `${{ ... }}` in the file's raw text, so an expression written in such a comment IS parsed, and an
  unparseable one refuses the whole file. Never write expression syntax there — describe it in words.
- **`yaml.safe_load` does not save you.** PyYAML has no notion of `${{ }}`, so it accepts a file GitHub
  rejects. A YAML parse is not a workflow validation; PyYAML also accepts a duplicate key that GitHub
  refuses.
- **A 0-job red run whose `name` is the file PATH is a startup failure, not a failed job.**
  `gh run view <id> --json name,jobs` → `name` = the path and 0 jobs = GitHub refused the file. Do not
  chase it as a regression in the code the run would have tested.
- **`make check-workflows`** (`scripts/check_workflows.py check`, run by `ci-unit`) is the gate: every
  YAML file in the repository must end with a newline, every `${{ ... }}` in it must parse, and every
  `.github/workflows/*.yml` must declare a top-level `name:` (a missing name is what makes a run present
  itself as a path). `make workflows-report` prints what it reads. Its tests are
  `tests/test_workflows_valid.py` in `make test-unit`, where a strict YAML parse with no duplicate keys
  also runs — the make gate is stdlib only, so `ci-unit` can run it on the host on Linux and macOS.
- **Since issue #2526 the gate also machine-checks the start surface of every `.github/workflows/*.yml`:**
  each file is classified by who can start it (the automatic PR-creation chain and its `workflow_run`
  followers, the merge-to-main push, cron, manual dispatch), and the gate enforces three rules on all of
  them — **R1** every workflow declares an explicit top-level `permissions:` and `write-all` is refused;
  **R2** `pull_request_target` is banned outright; **R3** every outsider-reachable trigger carries the
  `github.triggering_actor` guard outside `run:` script text, or derives it transitively through a
  `workflow_run` roster of already-guarded workflows (fixed point — cycles are not trust). Manual starts
  (`workflow_dispatch`), pushes and crons are write-capable-only at the platform level and need no guard.
  The fleet passes with **zero exemptions** and `tests/test_workflow_actor_gates.py` locks that state;
  `make workflows-report` prints each file's start classes and guard state. Write start-surface-compliant
  workflows from the first draft; do not wait for the gate to redden.

## PR review comments — check them and reply yourself (MANDATORY, durable)

When a feature branch has an OPEN PR, review commentary is a first-class source
of work. You MUST proactively read every comment/review thread on the PR for the
current branch, act on each one, and reply to it — WITHOUT waiting for the human
to paste the comment into chat.

1. **Check the PR for the current branch at the START of the session.** When work
   begins (or resumes) on a branch with an open PR, read its comments and review
   threads first:
   ```bash
   gh pr list --head <current-branch>            # find the PR number
   gh pr view <N> --json reviews,comments        # PR-level comments + review summaries
   # all inline (diff) review threads + any replies:
   _auth="Authorization: Bearer ${GITHUB_TOKEN}"
   curl -s -H "$_auth" \
     "https://api.github.com/repos/<owner>/<repo>/pulls/<N>/comments" | python3 -m json.tool
   ```
   Review threads live in the **pull-request comments endpoint** (inline
   `diff_hunk` comments), not just PR-level comments — check BOTH.

2. **Every comment is a work item.** Treat each review thread as an obligation:
   - Reproduce/verify what the comment flags (run the relevant `make` gate). The
     comment may be a genuine defect even when the CI stage is green — e.g. a
     lint that silently skips a file (an extension-less `Dockerfile`) and thus
     never turns red. Find the root cause, don't dismiss it.
   - Fix the root cause, add a regression test if applicable, verify with real
     `make` output, and **commit + push** the fix as a NORMAL (non-squashed)
     Conventional Commit — never a squash/rebase/force-push on an open PR.

3. **Reply to each thread yourself (B29a).** After the fix is pushed, post a
   reply on the SAME thread (`in_reply_to` the original comment) that states the
   fixing commit sha, the root cause, the change, and the verification:
   ```bash
   _auth="Authorization: Bearer ${GITHUB_TOKEN}"
   curl -s -X POST -H "$_auth" -H "Accept: application/vnd.github+json" \
     "https://api.github.com/repos/<owner>/<repo>/pulls/<N>/comments/<COMMENT_ID>/replies" \
     -d '{"body":"Fixed in <sha>: ..."}'
   ```
   Reply to EVERY comment/thread — including informational questions — with a
   direct answer. Do not wait for the human to relay them.

4. **Push / API auth.** The `gh` keyring token may lack push + private-write
   scopes. Use the repo's gitignored `.env` `GITHUB_TOKEN` (from `LLM-AI-TOKEN`
   in `~/zshrc`) for `git push` and `gh api`/`curl` calls — load it in-memory,
   never print it, never commit `.env`.

5. **CI must reflect the resolution.** If a review thread points at a violation
   that should have gone red, verify the *exit-code contract* end-to-end (broken
   file → non-zero → job RED; fixed → zero → job GREEN) and confirm the
   re-push triggers CI. Report the actual CI job result, not an assumption.

6. **The PR lands without the agent merging it.** Merging is CI's action now
   (rule 7 under "Git workflow"): the `auto-merge` job in `.github/workflows/ci.yml`
   squash-merges the PR the moment the run is green **and** the PR is conflict-free
   (`mergeStateStatus == CLEAN`), non-draft, a head in this repository or in the
   owner's fork (`andyholst/llgenie`), and carries no `do-not-merge`
   label. So there is nothing to wait for at a keyboard — and nothing for you to run:

   - **Never run `gh pr merge`** (no `--squash`, `--merge`, `--rebase`, `--auto`,
     `--admin`). A hand merge bypasses the one place that checks the merge state and
     pins the head commit, and a merge made with the job token starts no workflows —
     the post-merge run on `main` (which publishes the engine images) would never run.
   - What you DO own: drive the PR green (`make loop`, then `gh pr checks <N>`), reply
     to review threads, and keep the branch current (`rebase-bot` does this every six
     hours). If the job defers the merge, it printed why — `DIRTY` (conflicts),
     `BEHIND` (stale), `BLOCKED` (a required check or review), a draft, a fork, or
     `do-not-merge` — and that reason is the work item, not a reason to merge by hand.
   - A reviewer who wants to hold the PR labels it `do-not-merge`; remove the label
     when the review is done and the next green run merges it. An approval is no
     longer a precondition for landing, and it is no longer a licence to merge.
   - After it lands, prune the branch **and** the worktree with `make worktree-prune`
     (issue #431), never a hand-typed `git branch -D`: it removes them only for a
     branch whose PR is MERGED **and** whose merge commit is on `origin/main` (this
     repo squash-merges, so a squashed branch tip is never an ancestor of `main`).
     `make worktree-prune DRY=1` prints the plan and mutates nothing.
   - Verify what landed (`git fetch origin && git log origin/main -1`) and report the
     merge commit sha, exactly as before. `make verify-closure PR=<N> REPO=<repo>`
     proves the body's `closes #<n>` actually closed; CI runs it right after the
     merge, and you can run it yourself on any merged PR.

## Analysis: every change surfaces gaps → issues, never implementation (MANDATORY, durable)

Every change is also an opportunity to see what the codebase is becoming. While
you work, you MUST analyse the change for **real gaps and technical debt** — and
file them as **issues**, never as an implementation inside the current work:

- behaviours the tests pin only by accident (an order, a fixture, a golden value);
- data that is no longer accurate given how the product actually behaves;
- missing coverage, brittle assumptions, unclear or duplicated logic;
- refactor and technical-debt opportunities.

Rules:

- **Analysis ships issues, not code.** Each real finding MUST be filed as its own
  **detailed issue** — title, evidence (the code path / data point / scenario),
  why it matters, and what "done" looks like. The change you are shipping keeps
  its own single objective; do NOT fold findings into it.
- **Separate the issues** (see the out-of-scope rule above): a finding is its own
  issue, linked both ways — never a paragraph in the PR body.
- **A finding must be demonstrable** — a code path, a data point, a missing or
  failing scenario. Vague concerns are not issues.
- **Never implement from this analysis in the same change.** If a finding *is* the
  current task, it is the change; otherwise it is an issue, fixed later as its own
  reviewed change with its own issue and OpenSpec change.
- Do this every time, not on request — the codebase grows on every sync, so the
  re-examination is routine.

Example: fixing the registry-sync gate (#223) revealed the engine-ranking rule
(#225), the scope/filter question (#227), the per-engine list + matrix coverage
(#228) and the unskilled-engine gap (#229) — all filed as separate issues, none
folded into the fix.

## Loop gate (run before claiming done — B20-equivalent)

Run `make loop` before reporting any change done: it runs the stages in a fixed
order and fails closed. The eleven durable rules behind it — the dated
`agent-wiki/` note that carries its row in `CHANGES.md`, the given/when/then
spec scenarios, no skipped tests, no fallbacks — are kept in
[`agents/rules/loop-gate.md`](agents/rules/loop-gate.md), one file a rule dispute
can point at (issue #6204).

## Makefile targets (source of truth)

**All verification — locally and in CI — MUST run through the Makefile, never by
hand-running `pytest`/`nerdctl`/the container directly.** This is unconditional:
every stage (lint, unit, install, health, top-tier, openspec) is invoked
via `make <target>` both on the host loop and in the GitHub Actions jobs, so the
command executed is byte-identical in CI and locally. A Python test that exists
with no corresponding `make` target to drive it is a defect; a CI job that calls
`pytest` (or any tool) directly instead of `make <target>` is a defect.

Each verification step is an independent target; `make loop`/`loop-harness`
chains them all.

**Every target that produces no file of its own name MUST be in the `.PHONY:` block
(issue #392).** `make` runs a recipe when no file carries the target's name, so a target
that is not `.PHONY` and is shadowed by a file of that name (a left-over scratch file, a
checkout on a case-insensitive filesystem) prints `make: '<target>' is up to date.` and
runs nothing — a green run that verified nothing. `make check-wiring` (inside `ci-unit`)
fails on any parsed target that is neither declared in `Makefile`/`tools/Makefile`'s
`.PHONY:` block nor recorded under `not_phony` in `tests/fixtures/host-only-wiring.json`
(for a target that genuinely writes a file of its own name; the entry needs a reason and
is stale once the target is declared or gone). `make wiring-report` prints the counts.

### The unit suite is aggregated, never enumerated (mandatory, durable)

`make test-unit` does NOT name its test files. It runs `scripts/unit_tests.py`,
which **discovers** every `tests/test_*.py` minus the deliberate exclusions in
`tests/fixtures/unit-suite.json` (each with a reason, an issue, a date and the
target that runs it instead). A new test file is in the gate the moment it
exists — there is no shared line to edit and no conflict to resolve. Keeping a
file OUT of the gate is a dated decision, not an omission. De-selection inside a
selected file is by exact `--deselect file::test` node id, never a `-k`
expression (`-k` matches substrings, so a new test whose name CONTAINS a
deselected test's name would be silently dropped). `make check-wiring` asks the
aggregator what it selects, so a discovered file is wired through the target
that runs it. `scripts/unit_tests.py excluded` lists what is kept out of the
suite and by which target, and `make test-unit` prints the selection before
pytest runs. This
mirrors the sibling repo `trending-local-llms`, whose unit entry is one
aggregating call with the network/hardware checks in their own targets.

A target that runs a SUBSET of the suite — the loop's fast stage, `make test` —
does NOT name its files either. The subset is a **named group** in the same
roster (`groups.fast`, issue #403) and the target runs
`scripts/unit_tests.py run --group <name>`. So a new test that belongs to the
subset is added in the roster alone; there is no second shared line. A group
names a file the roster excludes, names a file that is gone, names no file, or
carries no reason/issue/date is a finding, and a group a recipe asks for that
the roster does not record is fatal — a target cannot silently run nothing.
`make check-wiring` attributes only the group's files to that target, so
`make test` never claims to run the whole ~20-minute suite.

- `make install` — build gguf venv, pull/build every engine image for this host,
  write `~/bin/llgenie`, `~/bin/llgenie-engine-<id>` start scripts and the
  `~/bin/llama-server` container shim, then `make test-built-engine` (each start
  script prints its engine version through its image).
- `make test-built-engine` — run every installed `llgenie-engine-*` start script with
  `--version` (docker run of its image); fails unless each prints a version.
- `make ci-wait-engine-images ARCH=<backend>` — CI gate (issue #169): wait until every
  image `make install` pulls for that backend is published; names and fails on a tag that
  never appears (no build, no pull, no fallback).
- `make generate-engine-params` — skills -> frozen params + Dockerfiles (the ONLY
  step that reads skills). `make check-engine-params` fails when they are stale.
- `make build-engine ENGINE=<id> ARCH=<arch>` / `make build-engine-<id>-<arch>` /
  `make build-engines ARCH=<arch>` — build engine images from the generated files.
- `make test-engine` / `make test-engine-image` — post-build image tests (endpoint /
  version). `make push-engine` — publish a built + tested image (CI, every push run).
- `make uninstall` — remove launcher + symlinks (keeps venv).
- `make venv-install` / `make -C tools venv-install` — build the gguf venv.
- `make download-test-model` — fetch the lightweight health-check model
  (`Qwen/Qwen2.5-0.5B-Instruct-GGUF` q4_0, ~340MB) into `~/models/Qwen/8GB` (idempotent).
- `make lint` — linefeed lint: fail closed if any tracked text file lacks a trailing newline.
- `make lint-fix` — append the missing trailing newline to tracked text files.
- `make test-unit` — hermetic unit tests only (no `~/bin`/`~/models` needed).
- `make test-install` — host install tests (verify installed launcher runs a model).
- `make test-health` — **end-to-end**: launch the tiny model from `~/bin`, answer
  `"hi"` on `/v1/chat/completions`, assert a healthy reply.
- `make ci-engines BACKEND=<b>` — the ONE engine stage (issue #120, `scripts/ci_engines.py`):
  `cpu|cuda|rocm|vulkan` -> `make test-install-published`; `metal` -> `make test-native-engines`
  (each native-Metal engine: install at the pin, version, tiny model on Metal + "hi") + the
  TensorFold targets. CI calls it on Linux only (`published.yml`); `metal` runs on an Apple-Silicon host.
- `make test-native-engine` — Apple Silicon only (else prints why, exits 0): REAL
  TensorFold install / update / reuse through the llgenie pick + start script version.
  `make test-native-engine-serve` adds the real Qwen3.8-27B download + Metal serve (context
  65536) + "hi". `make test-native-engine-light` serves the lightest TensorFold model
  (Qwen3.5-9B MLX 4-bit) through the start script on Metal, or proves TensorFold's budget
  refusal on a host too small for it (the 7 GB macos-15 runner).
- `make test-interactive-tensorfold` — Apple Silicon only: plain interactive `llgenie`
  in a pty, picks Qwen3.8-27B then TensorFold from the printed lists, real install,
  Metal serve, "hi" (`TEST_LAUNCHER=~/bin/llgenie` tests the installed launcher).
  `make test-interactive-tensorfold-ci` — the macOS CI runner variant (`--dry`, 48 GB
  emulated, real install, no serve).
- `make test` — fast suite (unit + install; health excluded from `test` — run
  `test-health` in the chain).
- `make loop` / `make loop-harness` — run the chained `scripts/loop_harness.py`.
- `make chained` — run each verification step explicitly in sequence, fail-fast.
- `make generate-requirements` — recompile `tools/requirements.in` →
  `tools/requirements.txt` (container or venv pip-compile).
- `make openspec-image|new|validate|status|shell` — Dockerized OpenSpec CLI.
- `make test-image` / `make openspec-image` — pull the CI image published for the current
  Dockerfile + lockfile hash (`ghcr.io/<owner>/llgenie/{test,openspec}:<hash>`); build it
  locally only when that hash is not published yet (issue #117).
- `make test-image-pull` / `make openspec-image-pull` — CI: pull that hash, never build
  (fails when missing). `make publish-ci-images` — CI job `ci-images`: build + push
  (amd64 + arm64) only the hashes not on GHCR. `make ci-image-refs` prints the content-hash
  refs, including the agent's.
- `make agent-image` / `make agent-image-pull` — pull `ghcr.io/<registry>/llgenie/agent:latest`
  (issue #989). `publish agent` points that tag at the current content hash, and moves it
  again when the hash is already published. `make agent-image-ref` prints the `:latest` ref
  the bots pass to `docker run`.
- `make ci-<job>` — one target per CI pipeline job (`ci-lint`, `ci-unit`,
  `ci-agents-read`, `ci-openspec`, `ci-cpu-health`,
  `ci-top-tier`, `ci-install`). Linux and macOS both call `pipeline.yml`: one job each,
  the same on both OSes, no combined jobs (issue #120). `make ci-free-disk` and `make test-engine-stage
  TEST=serve|detect` keep OS / matrix decisions in make, so no CI job or step is skipped.

## Dependencies & lockfiles

- `tools/requirements.in` (numpy, gguf==0.19.0) and `tools/requirements-dev.in`
  (pytest) are the single sources of truth. **Never hand-edit** the compiled
  `requirements[-dev].txt`; regenerate via `make -C tools generate-requirements`
  / `generate-requirements-dev`. `make -C tools venv-dev-install` installs
  runtime + dev deps into the venv.
- `.venv`, `*.gguf`, `.run.log`, `*.progress.log`, `__pycache__` are gitignored.

## Model downloads & secrets

- `hf_dl.py` reads `HF_TOKEN` from `~/.zshrc` at runtime — never store a token in
  the repo or commit one. Prefer documented example shapes in docs/tests.

## A bot's behaviour lives in its project skill, not in a Makefile recipe (MANDATORY, durable)

Every Hermes leg — the issue-bot's triage and implement steps, the refiner, the dedup, the
architecture bot, the masked fetch, the rebase agent and the fix bot — runs under ONE **Hermes
project skill**: `.hermes/skills/<name>/SKILL.md`, the layout Hermes discovers from a trusted
checkout, preloaded with `hermes -s <name>` (issue #577). Measured before this rule: the same
`UNATTENDED: …` paragraph inlined seven times, prompts of 1005-1629 characters, and every leg
starting with "Load AGENTS.md" to learn what its own bot may do.

- **A leg's inline prompt is a pointer plus the run's parameters** — the input file, the output
  file, the values only that run knows. It never restates the contract: `make check-agent-skills`
  fails a prompt over 400 characters, a leg with no `-s`, a name with no skill, a frontmatter name
  that disagrees with its directory, a skill missing `## Inputs` / `## Output` / `## Rules`, and an
  inlined unattended contract.
- **`## Output` names the ONE file the leg may write.** The deterministic step after the agent does
  every GitHub write (comment, label, issue, PR); an agent that writes elsewhere hands its edits to
  the job as if a human had made them.
- **`bot-unattended` carries the shared unattended contract once**, and every leg preloads it beside
  its own skill. Never paste that paragraph into a recipe again.
- **The agent image registers the checkout's skill dir** (`scripts/hermes_skills_register.py` from
  `scripts/install_hermes_ci.sh`, `skills.external_dirs` → `/repo/.hermes/skills`): Hermes reads
  skills only from its own home and from `external_dirs`, so an unregistered checkout makes
  `-s <name>` resolve to nothing and the leg runs with NO contract while reporting success. The
  build reads the value back, and `tests/test_agent_skills_live.py` proves the load through
  Hermes's own preload path.
- **A new bot leg means a new skill**, and its own `make` target names both. `skills/engines/` is a
  different thing: those describe inference servers, are read by `generate-engine-params`, and are
  never loaded by an agent.

## A bot's credential must reach the AGENT's shell, never a log (MANDATORY, durable)

A bot leg that forwards a key the agent's own shell cannot read gives you a run that
**does nothing and reports green**: the container has the key, the step log shows the
name (GitHub masks a registered value to `***`), and the agent's shell reads it EMPTY.
Measured on this host against the real Hermes (issue #358) — plain names read
`agent-shell=EMPTY` (exit 1), the forced twin reads `agent-shell=set` (exit 0).

- **Hermes strips provider credentials from its terminal tool on purpose**
  (`tools/environments/local_env_policy.py::_STATIC_PROVIDER_ENV_BLOCKLIST`: `NOUS_API_KEY`,
  `GH_TOKEN`, `FIRECRAWL_API_KEY`, `HF_TOKEN` …), and `env_passthrough` can never re-allow a
  blocklisted name. The one sanctioned way through is `_HERMES_FORCE_<NAME>`, which its
  terminal env builder unwraps back to `<NAME>`.
- **ONE list, one seam, in the Makefile.** `AGENT_SHELL_KEYS` names every credential a
  container receives; on the host `make` exports `_HERMES_FORCE_<NAME>` from `<NAME>` by
  reference (the value is never on a command line, in a recipe or in a log — `ps` cannot see
  it) and only when `<NAME>` is set; every agent leg carries `$(AGENT_SHELL_FORWARD)`. A leg
  that spells out `-e <NAME>` without the forced twin is the defect, not a shortcut.
- **Prove it, do not assume it.** `make agent-shell-keys-check` drives Hermes's REAL terminal
  environment (`LocalEnvironment`) inside the agent image and fails — naming the variable, never
  printing a value — when a container credential reads empty in the agent's shell. Every bot job
  that starts the agent image runs it, with `AGENT_SHELL_CHECK_KEYS=` narrowed to the keys that
  job actually sets (a key the job legitimately lacks must not fail the check).
- **A web reach is one leg, keyed by name.** `make agent-fetch` is the ONLY place a bot fetches a
  URL: `FIRECRAWL_API_KEY` is in `AGENT_SHELL_KEYS` (so the agent's shell is proven to see it), the
  prompt reads the value from the environment and never prints, echoes or writes it, and the fetched
  text — nothing else — lands in `OUT`. A second hand-rolled fetch is a defect; `make search-smoke`
  is the loud proof that the key works (401/402/403 and an empty 200 both fail).
- **Before the image, not inside it.** Every leg runs `python3 scripts/require_env.py <KEYS>` as its
  first recipe line, ahead of `scripts/ci_images.py ensure agent`, with the keys that leg forwards —
  so a missing secret costs seconds instead of a 120-180 minute run. The suite derives the roster
  from the Makefile; a leg added without the guard reds `make test-unit`.
- **A missing credential is LOUD, never a skip.** An unset key, or a Hermes that cannot be found
  where the check runs, exits 2; `--allow-unconfigured` is the only opt-out, it says so, and no
  workflow may use it.

## A bot's transcript is redacted before it prints (MANDATORY, durable)

A bot's agent stream IS the job's console output, and GitHub's masking is a filter over the stream,
not a property of the content: a transformed value (URL-encoded, base64, a slice) sails past it, and
nothing is masked in a log a job uploads itself. So no leg prints its stream raw.

- **Every public agent leg runs through ONE seam**, `$(call scrubbed_run,…)`: the command's stream is
  captured to `$(HERMES_LOG)` (gitignored — never printed, never uploaded), the console gets only the
  redactor's bounded tail (`$(HERMES_LOG_TAIL)`), and `$(HERMES_LOG_SCRUBBED)` is what a workflow
  uploads. The command runs in a subshell and its own exit status survives, so a red leg stays red.
- **`scripts/scrub_log.py` is the only thing that prints.** It reads the secret VALUES **by name**
  from its environment (the list lives once, in `scripts/check_secret_output.py::SECRET_VARS`), masks
  every raw / URL-encoded / base64 spelling, plus credential SHAPES (`ghp_…`, `hf_…`, `sk-…`,
  `Bearer …`) that never entered its environment, and prints a COUNT — never a value, never a prefix.
  A missing input is exit 2: a stream that cannot be read must never look like a clean run.
- **That one list carries every credential the agent RECEIVES.** A name in the Makefile's
  `AGENT_SHELL_KEYS` must be in `SECRET_VARS`; `tests/test_secret_output.py` compares the two (and the
  workflow `secrets.<NAME>` roster) and reds `make test-unit` when one is missing, because a forwarded
  key that is absent there is neither scanned when printed nor masked in the transcript (#379).
- **A leg that calls `hermes` outside the macro is a defect**, and so is a workflow that uploads the
  raw `$(HERMES_LOG)` — the raw file holds the unredacted stream by construction.

## The agent's GitHub identity and required access (MANDATORY, durable)

Agent lanes act as ONE named identity: **`asimov-agent`** — the repo-owner bot account, `admin` on
`asimov-agent/llgenie`. A worker/collaborator credential (repo permissions `pull/push/triage`,
`admin:false`, no packages-delete scope) is a pairing identity: it implements and reviews, but an
acceptance item that needs an admin scope closes under the bot identity, not through a human
round-trip (measured on #2914: the GC sweep tooling sat merged for weeks because no acting identity
carried `delete:packages`).

The acting identity's token carries exactly this scope roster, and every scope exists because a
named step needs it — the roster is a map (scope → the step it unblocks), never a bare list:

- `repo` — branches, pushes, PRs and issue writes: every lane's ordinary work (branch off `main`,
  push to `origin`, mirror issue/PR bodies).
- `workflow` — writing `.github/workflows` files: every pipeline change goes through a PR this
  roster authorizes and the workflow-validation gate re-proves.
- `read:org` — membership checks when a guard job asks who triggered a lane.
- `gist` — scratch notes a session pins; no repo consequence.
- `write:packages` — publishing engine/agent images to GHCR through the post-merge producer lanes,
  and pulling them for local verification.
- `delete:packages` — garbage-collect superseded GHCR refs and nothing else: the
  `make registry-cache-gc` sweep issue #2914 requests.

An elevated run is an audited run:

- An elevated or destructive step (registry delete, ruleset write, image publish) runs **only when
  an open issue already requested it** — the issue body names the operation before a hand touches
  the registry, a ruleset, or an engine start. Engine starts keep their own explicit
  human-permission gate; this section changes nothing about that.
- Every elevated run is **stamped** on the issue that requested it: what ran, which identity ran
  it, and the replayable commands that re-measure the outcome. An un-audited sweep is a workflow
  defect even when it deleted the right things.
- `gh auth status` is read BEFORE the elevated step (it prints only masked tokens); an identity
  mismatch stops the lane.
- No credential text in any artifact — issue, comment, PR body, commit message, log, or this
  section. `make check-agent-access` reddens token-shaped strings (`gh[pousr]_…`, `github_pat_…`)
  inside this section and the host agent's access skill
  (`agents/llgenie-issse-implementer/skills/agent-github-access/SKILL.md`); runtime streams are
  covered by the transcript-redaction rule above. `make agent-access-report` prints what it reads.

## Host cron: a blanket ban plus exactly one named exception (MANDATORY, durable)

Owner decision (2026-11-14; amended 2026-11-22 by issue #3013): Hermes profile cron machinery must
not fan out on this host. The host is where the agent works interactively, one issue/PR at a time;
a cron-dispatched agent run races the interactive one, fans out into parallel sub-agent lanes, and
feeds the kanban board the very parallelism this repo forbids (one task at a time). Measured on
2026-11-14: three active planner cron legs plus gateway-spawned kanban/cron workers were
dispatching on the host while the interactive session worked the same board. The 2026-11-14 sweep
removed the watchdog cron WITHOUT a replacement, which left red pipelines unnoticed until a human
spotted them; issue #3013 restores monitoring as exactly ONE owner-sanctioned job under the
contract below — every other cron stays banned.

- **No Hermes cron job may dispatch on this host except the single CI monitor job** —
  `llgenie-ci-monitor` on the `llgenie-ci-pipelines-maintainer` profile (issue #3013, contract in
  the next section). Every other cron store stays empty or paused: `~/.hermes/cron/` and
  `~/.hermes/profiles/*/cron/` carry no `[active]` job beyond it. When sweeping, check
  `hermes -p <profile> cron list` for every profile; an unsanctioned live job is stopped (`cron
  pause`) before any other work proceeds, and its kanban cards are cancelled, never left queued
  for a worker. No scheduled planner, no auto-rebase cron, no auto-approve cron — none of them —
  regardless of how a job was created.
- **Scheduled bot legs still live in CI** (`.github/workflows` `schedule:` lanes, the `scrubbed_run`
  container legs) or are dispatched by the interactive agent itself one at a time. The monitor
  exception schedules only the triage loop defined below; it is not a bot leg and it never runs a
  pipeline.
- **No lane may be launched through the host kanban worker pool** (the gateway's
  `kanban_worker_client` / `agent.managed_worker` spawn loop): an empty, non-claimable board is
  the steady state between tasks. The monitor exception dispatches at most ONE agent run per tick
  and never touches the worker pool.
- Hermes profile cron machinery is exercised ONLY in CI/test fixtures (e.g. the planner-cron ACs
  run as bounded `cron run` proofs or containerised tests); the one live host scheduler entry is
  `llgenie-ci-monitor`.

### The CI monitor job's contract (issue #3013)

The single sanctioned host cron job watches the pipelines through the repo and wakes the agent only
when something actually needs attention:

- Its `--monitor-script` wraps `make ci-monitor` (`scripts/ci_monitor.py`): a read-only,
  byte-stable incident snapshot — completed `main` runs that `failure`/`cancelled`/`timed_out`,
  open non-draft PRs with failing check buckets, `DIRTY`/`BEHIND` merge states,
  `CHANGES_REQUESTED` review decisions, and `MONITOR-OK` when nothing needs attention. In-flight
  states are not incidents; the snapshot carries no timestamps.
- An unchanged snapshot suppresses the agent run entirely; a changed snapshot dispatches exactly
  ONE agent run — never fan-out, worker pools, or sub-agent lanes.
- That run acts per this file: triage each incident (read failed job logs, find root causes, file
  six-section issues for new defects, OpenSpec change first, own worktree, `make` gates locally,
  arm the PR green + `CLEAN`); it never hand-merges and never pumps queues (no reruns, no
  dispatches, no re-triggers); it leaves draft PRs alone.
- When the snapshot is `MONITOR-OK` and an open board issue has no PR yet, the same single run
  picks up the next open board issue end-to-end (issue → OpenSpec change → worktree → code → PR) —
  still one lane at a time, the monitor exception never becomes a second concurrent lane.

## CI pipeline discipline: weekly engine/registry lane only, tests-only main pipeline, Hermes in agent-image lanes only (mandatory, durable)

The owner set this on 2026-11-15 (issue #2701). It is a MEASURE, not a style note:
`make check-ci-discipline` fails the PR that violates it (and
`make ci-discipline-report` prints what it reads).

- **Only allow-listed workflows may carry an `on.schedule:` clock.** The
  allow-list lives in `scripts/check_ci_discipline.py::SCHEDULE_ALLOW` with a
  rationale per lane: the weekly engine lane (`engine-bump.yml` — bumping the
  engines and building the engine images), the weekly latest-models /
  latest-inference-servers fetch (`registry-sync.yml`), the weekly tests-only
  battery (`all-pipelines.yml`), the deterministic security and liveness
  monitors, and the auto-merge/auto-approve landing plumbing the owner's
  mandate depends on. Every other scheduled lane was deactivated on 2026-11-15
  (architecture-bot, ci-requeue, issue-bot, issue-dedupe, issue-refiner,
  registry-sync-review, search-smoke, rebase-bot): they keep their triggers
  (label / `workflow_run` / `workflow_dispatch`) but no clock. An allow-listed
  lane that loses its schedule is equally a finding — the list must describe
  reality in both directions. Adding a lane to the allow-list is a review act,
  done in the PR that adds the rationale.
- **The CI main pipeline runs tests only — no LLM, no agent leg.** `ci.yml`
  and `pipeline.yml` (the PR/push lanes) and `all-pipelines.yml` carry no
  `./.github/actions/agent-leg` use and no agent-image job. Hermes work in CI
  lives ONLY in the agent-image lanes whose purpose is fetching the latest
  engine servers, syncing the registry, updating the engine list with new
  engines, and updating existing engines' Dockerfiles — plus the allow-listed
  bot lanes (`AGENT_LANES`), which run dispatch-only after 2026-11-15.
- **The agent verifies locally with `make`; a CI pipeline is started by humans, cron
  lanes, or GitHub events.** The agent proves its work by running the Makefile gates on
  its own tree (locally, on the host) — `make <target>`, `make lane-preflight`,
  `make test-unit`. It never starts a GitHub CI pipeline for its own work and never
  pumps the queue: no `gh workflow run` / `workflow_dispatch` of its own accord, no
  `gh run rerun`, no requeue or re-trigger loops — not even to unblock a wedge. A
  pipeline is started by a human (the owner or a collaborator), by a scheduled (cron)
  lane, and by GitHub itself reacting to GitHub events (push, PR creation, PR merge,
  `workflow_run`, label). The permitted principals for `workflow_dispatch` are the
  **owner, a collaborator, and GitHub itself (the Actions bot)**. The one exception: an
  agent may start a dispatch to **test a workflow that is failing** — debugging the
  pipeline itself — and only for that. A wedge is fixed by pushing a commit (rebase,
  body fix, gate fix), never by pumping the queue. The retired ci-requeue healer
  (#2702) is the shape this rule forbids; do not resurrect it in any form.
- **Host-side agent work is one lane at a time.** The interactive agent (this
  agent, on the host) owns triage, refinement, dedupe, architecture scan, and
  rebases as its own one-at-a-time work — the deactivation left those
  behaviours needing a home, which is the host agent or a dispatch-only
  trigger, not a new schedule (#2703).

## Post-merge live verification (MANDATORY, durable)

Every landing onto `main` ends with a live read, not with the merged PR: run
`make post-merge-live-check` (scripts/post_merge_live_check.py) right after the merge and
before recording the landing. It prints one verdict line per live battery — the newest `main`
run id, event and conclusion of `registry-liveness.yml` and `ci-hf-live.yml` — plus the
`check-trend-list-matrix` fingerprint line, and exits non-zero when a battery is not `success`
on `main` or the committed trend matrix no longer matches the vendored trending data. A
battery with no completed `main` run is itself red: a battery that never ran verifies nothing.

- A red `ci-hf-live` whose failure is fixture-vs-live trend drift (the committed matrix pins a
  number the live trending build no longer reports) opens or links a trend-refresh issue in the
  same breath as the landing record, naming the disagreeing cells, and lands the re-pin through
  the fixed render order: `make -s sync-registry` → `make -s sync-quant-catalog` →
  `make -s render-trend-list-matrix` → `make -s render-engine-skill-gap` →
  `make -s skills-validate` → gates → unit battery. This is exactly how a failure sat unread
  across five runs (44212692903, 44206920194, 44195647662, 44176093280, 44142734842): fixtures
  pinned `LFM2.5-24B-A2B` at 13 GB while the live build reported 9 GB (issue #2900). A sync
  that carries an unskilled engine files its tracking issues (`make -s spawn-engine-skill-issues`,
  #2902–#2905 the first run) and records dated decisions in `data/unsupported-engines.json` —
  the same breath, never a later follow-up.
- A red battery is never re-run away, never closed as noise, and never overridden by landing
  more changes onto `main` while it stays red. The fix is a data refresh (or the mid-window
  staleness alarm home #2901), and its proof is the battery's next green `main` run.
- The read is a landing record, not a queue tool: it reads conclusions and never reruns a
  pipeline (see the CI pipeline discipline section).

## Record of work

Track progress in `agent-wiki/` as dated `YYYY-MM-DD-<name>.md` entries (what was
verified against the spec, key decisions, current status). Keep entries concise;
don't over-engineer. Every entry **references the issue and the PR it implements**
(`#<issue>`, `#<PR>`) — `make check-docs` fails an entry that names neither — and it is
updated in the SAME commit as the change it records, never in a later follow-up
("Documentation is part of the change", above).

The wiki is a **compiled corpus with a contract** (issue #6193): `agent-wiki/SCHEMA.md` defines the
three page types (record, entity under `entities/`, superseded record under `_archive/` with
`status: superseded`), and `make check-wiki-schema` fails RED on any page that breaks it — the debt
that predates the contract is grandfathered in `data/wiki-schema-baseline.json`, so the number only
falls. Never hand-maintain the corpus: `make wiki-maintain` runs the stages (schema, index
coherence, link density, duplicate stems, archive, staleness) and prints one verdict per stage;
`make wiki-schema-report` prints the census. The documentation-maintainer profile owns that lane,
and its SOUL and skill name those targets (issue #797's wiring rule applies to wiki maintenance too).
