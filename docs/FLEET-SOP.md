# The llgenie fleet: standard operating procedure

Measured 2026-12-10 against `origin/main` `b30dd302e02e2305ec3409ce18e590c09208ffd8`.
<!-- fleet-measure: profiles=13 workflows=39 docs=11 entity-pages=13 make-targets=527 -->

`make check-fleet-sop` re-reads this document against the tree: a lane in `agents/manifest.json` with no row here, a
`make <target>` the Makefile does not define, a link to a file that is not there, or a reference
document that stops pointing at this page is a finding that fails the gate. Issue
https://github.com/asimov-agent/llgenie/issues/6212 (umbrella
https://github.com/asimov-agent/llgenie/issues/6218) is what created it.

`docs/ARCHITECTURE.md` is the map of the code. `docs/BOTS.md` is the automation inventory — every
bot, its trigger class, its credentials. `docs/BOT-FLEET.md` is the running record of the host fleet.
**This page is the procedure**: what happens to a work item, in order, and who is allowed to do what
at each step.

## The pipeline for one work item

Every piece of work is one object with four parts, and each part is checked by a gate:

1. **The issue is the root.** The goal lives in the issue body in the six-section form —
   `Problem`, `Why it matters`, `How we fix it`, `Benefit`, `Acceptance criteria`, `Technical`
   (Technical last). `make check-issue-bodies` fails a producer that hand-builds a body.
2. **The OpenSpec change comes before the code.** `make openspec-new NAME=<kebab>`, then
   `proposal.md`, `specs/<cap>/spec.md` with Given/When/Then on every scenario, and `tasks.md`.
   `make openspec-validate NAME=<kebab>` must pass before the work is claimed done.
3. **A dedicated worktree and branch.** Each lane works in its own worktree cut from the current
   `origin/main`; never in the owner's checkout, never on `main`.
4. **The implementation, task by task.** Each `tasks.md` item is ticked the moment it is verified.
5. **Local proof.** The lane runs the Makefile gates on its own tree: `make lint`, `make check-docs`,
   `make check-wiring`, the lane's own gate, `make lane-preflight`, and the unit battery where the
   diff touches code. CI is not the place where a lane discovers its own breakage.
6. **Push, then open the PR against `asimov-agent/llgenie:main`.** The body carries `Issue:`,
   `Fix:`, `Benefit:`, `Technical:`, its own `## Acceptance criteria` with each box ticked against a
   proven command and head sha, and `closes #<n>` adjacent to the number when the PR implements the
   whole issue. `make check-pr-hygiene`, `make check-pr-closing` and `make check-pr-acceptance` are
   the gates.
7. **The commit text mirrors the ticks.** The same acceptance list appears ticked in the commit that
   GitHub lands on `main` — `make check-pr-commit-checkboxes` reads the joined commit text.
8. **CI lands it.** `auto-merge.yml` squash-merges a PR that is green, `mergeStateStatus == CLEAN`
   and not labelled `do-not-merge`. No lane runs `gh pr merge`. A lane whose head goes `BEHIND` or
   `DIRTY` rebases and force-pushes with lease.
9. **The landing is verified live.** `make post-merge-live-check` reads the batteries on `main` and
   exits non-zero when one is red or unrun; the trend matrix is re-rendered in the same breath as the
   landing record.
10. **The record is written in the same commit.** A dated note in `agent-wiki/`, one fragment in
    `docs/changes.d/`, and `CHANGES.md` renders from them — the wiki page contract and its
    maintenance lane are issue https://github.com/asimov-agent/llgenie/issues/6193.

Out-of-scope work is never prose in an issue body: each deferred item is its own linked issue.

## The lanes

Thirteen Hermes lanes, read from the measured tree copy of `agents/manifest.json` at
`a5cf9d606ba1e11093f1419504363fc6a897cbce` (CI reads only the tree copy, issue
https://github.com/asimov-agent/llgenie/issues/928). `make check-fleet-roster` checks that every
manifest profile still has a row in `docs/ARCHITECTURE.md`; `make check-fleet-sop` checks this table
against the manifest and the Makefile. The **Entry point** column is generated: `make fleet-map-table`
rewrites it from the map `make fleet-map-report` derives (issue
https://github.com/asimov-agent/llgenie/issues/6213), and `make check-fleet-map` fails when the column
no longer matches the lanes' own instructions.

| Lane | Entry point | Artifact it lands | Never does | Reports to |
|---|---|---|---|---|
| `llgenie-planner` | `make auto-merge`, `make auto-merge-recheck`, `make auto-merge-resolve`, `make bot-preflight` (+51 more) | refined issues, routed work, dispatches | implement, approve or merge | the owner's inbox; every lane's result returns here |
| `llgenie-issse-implementer` | `make agent-access-report`, `make changes-index`, `make check-agent-access`, `make check-docs` (+11 more) | one ready-for-review PR closing one issue | merge, arm, or take a second lane at once | `llgenie-planner` |
| `llgenie-architect` | `make check-agent-profiles`, `make check-dispatch-forms`, `make check-docs`, `make ci-unit` (+3 more) | refactor and design issues | implement or merge | `llgenie-planner` |
| `llgenie-security` | `make bot-preflight`, `make check-agent-profiles`, `make check-docs`, `make check-security-scan` (+8 more) | tagged finding issues | implement fixes or weaken a scan gate | `llgenie-planner` |
| `llgenie-documentation-maintainer` | `make agent-profiles-report`, `make agents-budget-report`, `make chain-probe-report`, `make changes-index` (+27 more) | doc edits, index rows, wiki pages | change scripts, tests or workflows | `llgenie-planner` |
| `llgenie-ci-pipelines-maintainer` | `make agent-image-installer-sha`, `make changes-index`, `make check-docs`, `make check-holds` (+12 more) | red-finding comments, pipeline fix PRs | merge, rebase another lane's branch, or weaken a gate | `llgenie-planner` |
| `llgenie-pr-reviever` | `make changes-index`, `make check-docs`, `make check-pr-acceptance`, `make ci-unit` (+2 more) | review comments with evidence | implement, approve or merge | `llgenie-planner` |
| `llgenie-tester` | `make check-docs`, `make check-pr-acceptance`, `make check-report-hygiene`, `make check-test-tiers` (+4 more) | test-evidence comments | take another lane's fix, or merge | `llgenie-planner` |
| `llgenie-engine-improver` | `make build-engine`, `make check-agent-skills`, `make check-engine-capabilities`, `make check-engine-skill-gap` (+12 more) | verification reports, param PRs | merge | `llgenie-planner` |
| `llgenie-pr-merge-conflict` | `make changes-index`, `make check-docs`, `make check-import-roots`, `make check-registry` (+4 more) | rebased PR heads | review product scope, or merge | `llgenie-planner` |
| `llgenie-business-analyst` | `make check-agent-skills`, `make check-fleet-map`, `make check-issue-bodies`, `make issue-bodies-report` | framed requirements issues | implement, prioritize or merge | `llgenie-planner` |
| `llgenie-product-manager` | `make check-issue-bodies` | prioritized issues with acceptance criteria | implement or merge | `llgenie-planner` |
| `llgenie-status-keeper` | `make check-docs`, `make check-wiki-index`, `make lint` | board-status comments | dispatch, or merge | `llgenie-planner` |

`make check-agent-profiles` is the gate on the profiles themselves: a lane whose SOUL does not state
the canonical fleet block from `agents/standing-rules.md` verbatim, or whose live profile has drifted
from the tree copy, is named by it. `make verify-lane-contract` checks each lane's SOUL commits to
the behavioural contract (issue https://github.com/asimov-agent/llgenie/issues/2260).

## Handoffs

A handoff is only real if a gate reads the artifact the giver produced.

| From | To | The artifact | The gate that proves it landed |
|---|---|---|---|
| planner | business analyst / product manager | an issue in the six-section form | `make check-issue-bodies` |
| product manager | implementer | acceptance criteria an implementer can tick | `make check-pr-acceptance` |
| implementer | architect-owned review | an OpenSpec change matching the issue | `make check-pr-openspec-change`, `make openspec-tasks-check` |
| implementer | tester, reviewer | a PR whose head and run id are named | `make ci-verdict`, `make bot-verdict` |
| reviewer | merge lane | a verdict with the run id and sha | `make check-pr-acceptance-body`, `make check-pr-commit-checkboxes` |
| merge lane | main | the squash commit carrying the ticked acceptance mirror | `make check-pr-commit-checkboxes` |
| main | the board | the post-merge live read | `make post-merge-live-check` |

A handoff with no gate is prose. That is the finding
https://github.com/asimov-agent/llgenie/issues/6216 exists to close: the collaboration edges in
`docs/ARCHITECTURE.md` are currently six lines of prose naming twelve lanes, and only three of the
thirty-nine workflow files name a Hermes profile.

## Escalation

- `do-not-merge` is the human hold; `make check-holds` fails a `do-not-merge` label that names no
  resolving issue.
- A red lane is read, not rerun: no lane calls `gh run rerun` or pumps a queue. The fix is a commit —
  a rebase, a body fix, a gate fix — and GitHub's own events re-evaluate the PR.
- A `DIRTY`, `BEHIND`, `BLOCKED` or draft PR is left alone by the merge lane.
- A defect found while working a lane is filed as its own issue, never folded into the current
  change's scope. Analysis ships issues, not code.

## Where each rule is enforced

- Instruction corpus: `make check-agent-profiles`, `make agent-profiles-report`,
  `make check-agent-skills`, `make agent-rule-sync`, `make sync-agent-profile PROFILE=<p> CHECK=1`.
- Docs and the wiki: `make check-docs`, `make docs-report`, `make changes-index`,
  `make check-issue-bodies`. The wiki page contract itself is the lane
  https://github.com/asimov-agent/llgenie/issues/6193.
- Fleet shape: `make check-fleet-roster`, `make check-fleet-sop`, `make verify-lane-contract`,
  `make check-agent-access`, `make check-scanned-roster`.
- CI discipline: `make check-ci-discipline`, `make check-workflows`, `make check-wiring`,
  `make check-pr-hygiene`, `make check-arms`.

## Pacing

One lane per agent at a time. A lane is done for scheduling the moment it is pushed: the next issue
is started immediately, and the CI verdict of the previous lane is watched by the background monitor
(`make ci-monitor`), never by foreground polling. At the end of a session every pushed lane is
re-polled until it is green and `CLEAN`.
