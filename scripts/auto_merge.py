#!/usr/bin/env python3
"""Merge a PR only when this run is green and the PR is conflict-free (issues #482, #488, #491).

The policy: a non-draft pull request whose pipeline is green AND whose merge state is CLEAN is
squash-merged by CI, without waiting for a human. A head may be this repository or the owner's fork
(`andyholst/llgenie`) — every agent PR is pushed there. Everything else is DEFERRED, never failed:

  * `state != OPEN`            — already merged or closed
  * `isDraft`              — the author is still working
  * `baseRefName != "main"`     — a stacked PR (issue #963): never armed or merged by the merger
  * `mergeable != MERGEABLE`      — GitHub has not computed it yet, or there are conflicts
  * `mergeStateStatus != CLEAN`   — DIRTY (conflicts), BEHIND (needs an update), BLOCKED
  * the head moved since this run started (`headRefOid != the run's sha`) — the newer run decides
  * the `do-not-merge` label      — the human hold

TWO things make a deferral honest rather than silent (issue #491):

  * a review-blocked GREEN PR may be approved by the OTHER allowed identity and then merged — the state is
    `mergeable: MERGEABLE` + `mergeStateStatus: BLOCKED` + `reviewDecision: REVIEW_REQUIRED`, the workflow's
    own `needs:` gate already proved every needed job succeeded, the author is a different account from the
    merge token's (GitHub refuses a self-approval), and the author is one of this repo's two identities
    (`andyholst`, `asimov-agent`). Any other review-blocked PR waits for a person;
  * a bot's REVIEW VERDICT is a comment marker, never an approval (issue #852). Every bot pushes with the
    owner's token, so `gh pr review --approve` on its own PR is refused and `reviewDecision` can never leave
    `REVIEW_REQUIRED`; a complete verdict written only in prose was therefore invisible to this decision and
    the PR sat `BLOCKED` forever. `scripts/bot_verdict.py` owns the marker
    (`<!-- bot-verdict: head=<sha> run=<run id> verdict=<approve|changes> reviewer=<login> -->`), and this decision
    accepts it ONLY when the head it names equals the PR's CURRENT `headRefOid`: a verdict on an older
    commit describes a tree that is not merging, so a stale one is refused. The merge then uses `--admin`
    (the review block cannot be moved by an approval a bot is allowed to post), and a refusal is a
    deferral with the reason on the PR, never a red run — and BOTH the CI-triggered path and the scheduled
    recheck require a *concluded green* run at the head: absence-of-red (zero check-runs, an unfinished
    run) is not green (#1551), exactly as `cancelled`/`neutral` already are (#1250 Finding B);
  * every deferral posts ONE comment per head SHA (`<!-- auto-merge: deferred <sha> -->`) carrying the reason
    and what would unblock it, so "why is this not merged?" is answerable from the PR, not from a run log;
  * a red check-run on the head is not merged, whatever `mergeStateStatus` says (issue #1386). `BLOCKED` on
    #1401 was the required review, while `scope` had already failed; the recheck approved that and
    `gh pr merge --admin` bypassed protection. A conclusion of `failure`, `timed_out`,
    `startup_failure`, `cancelled` or `neutral` defers (a cancelled run is a killed CI, and the
    `neutral` is `ci_verdict`'s superseded-head verdict — neither is a green pipeline; #1250 Finding B).
    `skipped` alone is not red: a docs-only head has no `linux` job (#843).

The merge itself is `gh pr merge --squash [--delete-branch] --match-head-commit <sha>` with the OWNER PAT by
the caller (a merge with the job's own token starts no workflows), and `--delete-branch` is omitted for a fork
head (the base token cannot delete a branch in the fork). Afterwards `scripts/verify_closure.py` proves the
body's `closes #n` bound. The landing has two halves and each carries its own exit code (issue #5024):
`0` landed and verified, `3` landed but closure unverified, `2` the PR never merged. With `--closure-step`
the merge step exits on the merge decision alone and the closure read becomes the next workflow step.

The ORDER a review block takes is the point (issue #524): approve as the identity that is NOT the author, then
merge normally — the path `trending-local-llms` gets for free because its `master` carries no review rule.
`--admin` is only the last resort, for a PR whose author IS the merge token's account: GitHub refuses both the
self-approval and the bypass wherever the rule is enforced for admins (measured on PR #523, run 39816912388).
An optional `APPROVER_TOKEN` supplies the other identity for those bot-authored PRs; without it the run defers
with the reason ON the PR instead of dying red.

Commands (stdlib only, the GitHub API only through a `gh` on PATH):
  auto-merge --repo R --pr N --head-sha S [--dry] [--approve-when-review-required] [--gh gh]
  explain    --repo R --pr N [--head-sha S] [--gh gh]      print the verdict, write nothing
  red-check  --repo R --pr N [--gh gh]                     exit 1 when the head has a red check
  alert-merged-red --repo R [--limit N] [--dry] [--gh gh]  comment once on a merged red head
  stacked-merged --repo R [--limit N] [--dry] [--gh gh]     report PRs merged into a non-main base
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time

import verify_closure
import issue_body  # noqa: E402  (the one issue renderer, for a freshly filed rolling-record tracker)

#: A bot's review verdict is a comment marker owned by `scripts/bot_verdict.py` — never an approval
#: (issue #852). `decide()` reads it, and accepts it only at the PR's CURRENT head.
import bot_verdict
import head_check_rows  # noqa: E402  (#2885: the head's superseded check-run rows, one collapse
#                                          implementation shared with `ci_verdict.unjudged_reds`)

REQUIRED_STATE = "OPEN"
REQUIRED_MERGEABLE = "MERGEABLE"
REQUIRED_MERGE_STATE = "CLEAN"
HOLD_LABEL = "do-not-merge"
#: The ONLY base branch this merger will ever act on (issue #963). A PR whose base is another open PR
#: — a stacked PR — has no CI verdict at all (#945/#950) and must never be armed or merged by the
#: merger; it arms only on retarget, when its base lands on this branch.
DEFAULT_BASE = "main"
#: The two identities this repository allows on a PR (AGENTS.md: `Andy Holst`, `Asimov Agent`), as logins.
ALLOWED_AUTHORS = ("andyholst", "asimov-agent")
#: Owners whose fork may supply a head. Every agent PR is pushed to `andyholst/llgenie`; a third-party fork
#: is somebody else's code and is never merged by this job, however green its run looks.
TRUSTED_HEAD_OWNERS = ("andyholst",)
#: Who may OPEN a PR this job merges: the repo owner, a collaborator with write (or more), or the bot.
#: This is the same gate `ci.yml`'s `guard` job applies to a run (issue #122). A green PR from anyone else
#: stays manual, even when its head happens to live in a trusted fork.
WRITE_PERMISSIONS = ("admin", "maintain", "write")
BOT_LOGINS = ("github-actions[bot]", "app/github-actions")
#: One deferral comment per head SHA — re-posted only when the head moves.
DEFERRAL_MARKER = "<!-- auto-merge: deferred {} -->"
#: One comment per head on a PR that already merged while that head's pipeline was red (issue #1386).
MERGED_RED_MARKER = "<!-- merged-over-red: {} -->"
#: One MERGE announcement per head SHA (fleet rule 14, issue #873): the merger must publish what it acted on.
#: A merger that merges silently is the same defect as two lanes on one branch — the next reader cannot tell
#: work from coincidence, and "approval is not the blocker, scheduling is" stays an assertion instead of a record.
MERGE_MARKER = "<!-- auto-merge: merged {} -->"
#: Every `gh pr view --json` field name this module requests, in ONE place (issue #513).
#: `authorAssociation` is deliberately absent: `gh pr view` has no such field, and asking for it made
#: every run die with `Unknown JSON field: "authorAssociation"` before `decide()` was ever reached.
#: `tests/test_auto_merge.py` asserts every name here is in the shared allowlist seam
#: `tests/fixtures/gh-json-fields.json` (issue #2975; it absorbs the older
#: `tests/fixtures/gh-pr-view-fields.json`), which is captured from gh's own
#: `gh … --json __probe__` allowlists.
PR_VIEW_STATE_FIELDS = ("state", "isDraft", "mergeable", "mergeStateStatus", "headRefOid", "labels",
                        "headRepository", "author", "reviewDecision", "baseRefName")
#: Requested separately, only for the one-comment-per-head deferral dedupe.
PR_VIEW_COMMENT_FIELDS = ("comments",)
PR_VIEW_FIELDS = PR_VIEW_STATE_FIELDS + PR_VIEW_COMMENT_FIELDS


def _gh(gh: str, args: list[str], token: str = "") -> str:
    """Run `gh`. A `token` is passed through the ENVIRONMENT only — never on the command line, where
    `ps` and a run log would carry it (the credential rule in AGENTS.md)."""
    env = None
    if token:
        env = {**os.environ, "GH_TOKEN": token}
    r = subprocess.run([gh, *args], capture_output=True, text=True, env=env)  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
    if r.returncode != 0:
        raise SystemExit(f"[auto-merge] {gh} {' '.join(args)} failed ({r.returncode}): {r.stderr.strip()}")
    return r.stdout


def pr_state(gh: str, repo: str, pr: int) -> dict:
    """What GitHub says about this PR right now: the merge decision is read from here, in one call.

    The `comments` are part of the read because a bot's review verdict IS a comment marker (issue
    #852): the decision needs the thread and the head in the SAME snapshot, or a verdict could be
    matched against a head it was not written for.
    """
    out = _gh(gh, ["pr", "view", str(pr), "--repo", repo, "--json",
                   ",".join(PR_VIEW_FIELDS)])
    return json.loads(out or "{}")


def author_login(state: dict) -> str:
    return ((state.get("author") or {}).get("login") or "").strip()


def _is_bot(login: str) -> bool:
    """True for a bot opener: an App login (`app/github-actions`) or any `…[bot]` login.

    The login is the whole test because `gh pr view` has no `authorAssociation` field (issue #513):
    the old read of that invented field is what killed every run before this decision was reached.
    """
    who = (login or "").strip().lower()
    return who in BOT_LOGINS or who.endswith("[bot]")


def author_may_merge(gh: str, repo: str, state: dict, actor: str = "") -> "str | None":
    """None when the opener is the owner, a write collaborator, or the bot; else the reason.

    A bot PR is opened by `app/github-actions` (or a `…[bot]` login), whose permission endpoint
    answers nothing useful. The CI run's actor is the person or bot that pushed the branch, so that is
    what this checks for a bot author — the same two names `ci.yml`'s guard already checked before the
    run was allowed to finish green.
    """
    login = author_login(state)
    owner = repo.split("/")[0]
    if _is_bot(login):
        who = (actor or "").strip()
        if not who:
            return (f"PR author `{login}` is a bot, and this run did not say who triggered it "
                    f"(ACTOR is empty) — a bot PR is merged only for the owner, a write collaborator, "
                    f"or the bot itself")
        return _permission_allows(gh, repo, who, owner, kind="actor")
    who = login or (actor or "").strip()
    if not who:
        return "PR has no author and this run named no actor — nothing to authorise a merge against"
    return _permission_allows(gh, repo, who, owner, kind="author")


def _permission_allows(gh: str, repo: str, login: str, owner: str, kind: str) -> "str | None":
    if login.lower() == owner.lower() or _is_bot(login):
        return None
    perm = _permission(gh, repo, login)
    if perm in WRITE_PERMISSIONS:
        return None
    return (f"the {kind} `{login}` is not the owner, a write collaborator, or the bot "
            f"(permission: {perm or 'none'}) — this job merges only those")


def _permission(gh: str, repo: str, login: str) -> str:
    """The collaborator permission, or empty when GitHub has none (a bot, a stranger)."""
    r = subprocess.run(  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
        [gh, "api", f"repos/{repo}/collaborators/{login}/permission", "--jq", ".permission"],
        capture_output=True, text=True)
    if r.returncode != 0:
        return ""
    return (r.stdout or "").strip().lower()


def decide(state: dict, head_sha: str, hold_label: str = HOLD_LABEL,
           repo_owner: str = "") -> "str | None":
    """None when the PR may be merged; otherwise the reason it is deferred to a human.

    A review block is cleared by a BOT VERDICT at the PR's current head (issue #852), never by a
    GitHub approval: a bot pushes with the owner's token, so `gh pr review --approve` on its own PR is
    refused and `reviewDecision` can never leave `REVIEW_REQUIRED`. The verdict's marker names the sha
    it reviewed, and it counts only when that sha equals `headRefOid` right now — a verdict on an older
    commit describes a tree that is not merging, so a stale one is refused by the same rule the run's
    own head check applies.
    """
    labels = {str(l.get("name")) for l in (state.get("labels") or [])}
    if hold_label in labels:
        return f"the `{hold_label}` label is set (the human hold)"
    if (state.get("state") or "").upper() != REQUIRED_STATE:
        return f"PR is {state.get('state')}"
    if state.get("isDraft"):
        return "PR is a draft"
    base = (state.get("baseRefName") or "").strip()
    if base and base != DEFAULT_BASE:
        return (f"the PR's base is `{base}`, not `{DEFAULT_BASE}` — a stacked PR is never armed or "
                f"merged by the merger (issue #963); it is merged only when its base lands on `{DEFAULT_BASE}` "
                f"and it is retargeted")
    if (state.get("mergeable") or "").upper() != REQUIRED_MERGEABLE:
        return (f"mergeable is {state.get('mergeable')} (conflicts, or GitHub has not finished "
                f"computing it)")
    current_head = (state.get("headRefOid") or "").strip().lower()
    verdict = bot_verdict.verdict_for_head(state.get("comments") or [], current_head)
    if verdict and verdict["verdict"] in bot_verdict.BLOCKING:
        return (f"a bot verdict at {(current_head or '?')[:8]} requests changes "
                f"(reviewer `{verdict['reviewer']}`)")
    status = (state.get("mergeStateStatus") or "").upper()
    if status != REQUIRED_MERGE_STATE:
        cleared = (status == "BLOCKED" and review_blocked(state) and verdict
                   and verdict["verdict"] in bot_verdict.ACCEPTING)
        if not cleared:
            why = {"DIRTY": "conflicts with main", "BEHIND": "behind main (needs an update)",
                   "BLOCKED": "blocked by a required check or review"}.get(status, "not mergeable yet")
            return f"mergeStateStatus is {status or 'UNKNOWN'} ({why})"
    head_repo = ((state.get("headRepository") or {}).get("nameWithOwner") or "")
    if head_repo and repo_owner:
        owner, _, _ = head_repo.partition("/")
        if owner.lower() != (repo_owner or "").lower() and owner.lower() not in TRUSTED_HEAD_OWNERS:
            return (f"head is `{head_repo}`, a third-party fork this job does not merge "
                    f"(only this repo or {', '.join(TRUSTED_HEAD_OWNERS)})")
    if head_sha and (state.get("headRefOid") or "") != head_sha:
        return (f"the head moved since this run started "
                f"({(state.get('headRefOid') or '')[:8]} != {head_sha[:8]}); the newer run decides")
    return None


def review_blocked(state: dict) -> bool:
    """True only for the one procedural block a bot may clear: a required review, everything else green."""
    return ((state.get("mergeable") or "").upper() == REQUIRED_MERGEABLE
            and (state.get("mergeStateStatus") or "").upper() == "BLOCKED"
            and (state.get("reviewDecision") or "").upper() == "REVIEW_REQUIRED")


# A check-run conclusion that is a red pipeline. `cancelled` and `neutral` ARE red (issue #1250
# Finding B): a cancelled run is a CI run killed mid-flight — not a docs-only head — and a `neutral`
# check-run is what `ci_verdict` posts for a superseded head (never `success`); neither may walk the
# merge gate as if it were green. `skipped` stays non-red: a docs-only pull request has no `linux`
# job, and `linux` on #1385 was skipped beside real failures — that is the one legitimate "no verdict".
RED_CONCLUSIONS = frozenset({"failure", "timed_out", "startup_failure", "cancelled", "neutral"})

#: The workflow FILE that posts the head's verdict artifact row (issue #2991): the check-run the
#: verdict lane POSTS for the head it judged. Mirrors `ci_verdict.OUR_WORKFLOW_FILE` (#2221) — the
#: same row both lanes read, so a sweep triggered by a GREEN completion clears exactly the row that
#: completion replaces, and nothing else.
VERDICT_ARTIFACT_FILE = "ci-verdict.yml"

#: How long a deferral waits for its OWN unfinished run to conclude before giving up (#2101).
#: The scheduled recheck that used to cover this fires ~4-5x/day rather than 48x/day (measured
#: 2026-11-08: median gap 5.01h, zero gaps under 1h, and the same under-fire on every scheduled
#: workflow in the repo including the hourly `fix-bot`), so a deferral cannot rely on it. Six
#: attempts at 30 s is a three-minute bound: long enough for a concluding row to report, far
#: shorter than the job's `timeout-minutes: 10`.
SETTLE_ATTEMPTS = 6
SETTLE_DELAY_S = 30.0

#: How many open PRs one recheck sweep may evaluate. The old default of 5 starved 7 of 12 open PRs
#: every sweep (#2101), and `pr list` is already read with `--limit 100`. The sweep is idempotent —
#: it re-reads every PR's live state and each merge is one atomic `gh pr merge` — so a higher bound
#: costs reads, never extra merges.
MAX_RECHECK_PRS = 50
_RUN_JOB = re.compile(r"/actions/runs/(\d+)/job/(\d+)")
_RUN_ONLY = re.compile(r"/runs/(\d+)")


def _check_runs(gh: str, repo: str, sha: str) -> "list | None":
    """The head's check-runs, or None when the payload is not a list. Raises SystemExit when `gh` fails.

    `id` and `started_at` ride along (issue #2885): `head_check_rows.superseded_ids` orders a
    (job name, workflow file) group by them to tell a superseded red row from the row that replaced it.
    """
    out = _gh(gh, ["api", f"repos/{repo}/commits/{sha}/check-runs?per_page=100",
                   "--jq", "[.check_runs[] | {name: .name, conclusion: .conclusion, "
                           "details_url: .details_url, id: .id, started_at: .started_at}]"])
    try:
        runs = json.loads(out or "[]")
    except json.JSONDecodeError:
        return None
    return runs if isinstance(runs, list) else None


def _failed_step(gh: str, repo: str, job_id: str) -> str:
    """The first failing step of an Actions job, or "" when the job payload cannot be read."""
    try:
        out = _gh(gh, ["api", f"repos/{repo}/actions/jobs/{job_id}",
                       "--jq", '[.steps[] | select(.conclusion=="failure") | .name][0] // ""'])
    except SystemExit:
        return ""
    return (out or "").strip().strip('"')


def _workflow_file(gh: str, repo: str, row: dict, cache: dict) -> str:
    """The workflow FILE (basename) that posted a check-run row, "" when the row resolves to none.

    A check-run's `details_url` names the Actions run it belongs to; the run read names the workflow
    FILE. That file is the group identity `head_check_rows` needs for the supersede collapse (issue
    #2885), mirroring `ci_verdict.workflow_of`. An unreadable run resolves to "": a row whose group
    identity is unknown is never superseded, so a red is never cleared on a failed read.
    """
    m = _RUN_ONLY.search(str(row.get("details_url") or ""))
    if m is None:
        return ""
    run_id = m.group(1)
    if run_id not in cache:
        try:
            out = _gh(gh, ["api", f"repos/{repo}/actions/runs/{run_id}",
                           "--jq", "{name: .name, path: .path}"])
            info = json.loads(out or "{}")
        except SystemExit:
            info = {}
        if not isinstance(info, dict):
            info = {}
        cache[run_id] = str(info.get("path") or "").rsplit("/", 1)[-1]
    return cache[run_id]


def deciding_run(gh: str, repo: str, head_sha: str, run_id: str = "") -> str:
    """The id of a concluded-green run that measured `head_sha`, or "" when none can be cited.

    Issue #3174: `.github/workflows/auto-merge.yml` is a `workflow_run` job on `main`, so its
    `GITHUB_RUN_ID` names the APPROVING job's own run at the base commit — never the CI run that
    judged the PR head. Only an id forwarded from the triggering CI completion (`DECIDING_RUN_ID`)
    or a concluded-success run resolved at this head may be called the deciding run. An id that
    fails verification is not cited at all: no run claim is better than a false one.
    """
    head = (head_sha or "").strip().lower()
    if not head:
        return ""
    given = (run_id or os.environ.get("DECIDING_RUN_ID") or "").strip()
    if given:
        try:
            out = _gh(gh, ["api", f"repos/{repo}/actions/runs/{given}",
                           "--jq", "{head_sha: .head_sha, status: .status, "
                                   "conclusion: .conclusion, event: .event}"])
            info = json.loads(out or "{}")
        except (SystemExit, json.JSONDecodeError) as exc:
            print(f"[auto-merge] cannot verify deciding run {given} at {head[:8]}: {exc}",
                  file=sys.stderr)
            return ""
        if not isinstance(info, dict):
            return ""
        why = ""
        if str(info.get("head_sha") or "").strip().lower() != head:
            why = f"it measured {str(info.get('head_sha') or 'none')[:12]}, not {head[:8]}"
        elif str(info.get("status") or "").lower() != "completed":
            why = f"its status is {info.get('status') or 'none'}"
        elif str(info.get("conclusion") or "").lower() != "success":
            why = f"it concluded {info.get('conclusion') or 'none'}"
        if why:
            print(f"[auto-merge] refusing to cite run {given} as the deciding run: {why} (#3174)",
                  file=sys.stderr)
            return ""
        return given
    # No forwarded id (scheduled recheck / local invocation): resolve the newest concluded-success
    # pull_request run at this head, as #2035 does for a bot verdict's run= slot. Never invent one.
    try:
        out = _gh(gh, ["api",
                       f"repos/{repo}/actions/runs?head_sha={head}&event=pull_request&per_page=100",
                       "--jq", "[.workflow_runs[] | {id: .id, head_sha: .head_sha, "
                               "status: .status, conclusion: .conclusion}]"])
        runs = json.loads(out or "[]")
    except (SystemExit, json.JSONDecodeError) as exc:
        print(f"[auto-merge] cannot resolve a deciding run at {head[:8]}: {exc}", file=sys.stderr)
        return ""
    if not isinstance(runs, list):
        return ""
    for row in runs:
        row = row if isinstance(row, dict) else {}
        ident = str(row.get("id") or "").strip()
        if (ident.isdigit()
                and str(row.get("head_sha") or "").strip().lower() == head
                and str(row.get("status") or "").lower() == "completed"
                and str(row.get("conclusion") or "").lower() == "success"):
            return ident
    return ""


def _run_actor(ident: str) -> str:
    """How a citable record names a verified deciding run — or says honestly that there is none."""
    return (f"run `{ident}`" if ident else
            "a local invocation or scheduled recheck with no single deciding CI run (issue #3174)")


def no_concluded_green(gh: str, repo: str, sha: str) -> "str | None":
    """A reason when the head has NO concluded green Actions run at it, else None.

    `failing_checks` is absence-of-red, and absence-of-red is not green: a head with zero check-runs,
    or a run that never concluded, passes `failing_checks` yet has nothing that ever proved the tree
    green. The CI-triggered `merge` job carries the positive fact (`workflow_run.conclusion ==
    'success'` in auto-merge.yml), but the recheck path that decides the SAME heads has no such gate —
    the #1551 class: a PR whose head CI never finished (or never started) can be merged on a verdict
    marker alone. So both paths ask the one shared question — the same `actions/runs?head_sha=…` read
    the merge job's conclusion gate implies: is this head VERIFIED by a completed, successful run?

    Three facts make a head green, and a head is green only when all three hold:

      * a run EXISTS at the head (zero runs = nothing ever measured this tree);
      * at least one run CONCLUDED SUCCESS (a head with only in-progress / failed / cancelled /
        neutral runs has no green verdict, exactly like `cancelled`/`neutral` — #1250 Finding B);
      * NO run is still UNFINISHED (an in-progress CI alongside a green scope run is a mid-flight
        pull request — the code jobs have not finished, so the head is not verified).
    """
    if not sha:
        return "no head sha to verify"
    try:
        out = _gh(gh, ["api",
                       f"repos/{repo}/actions/runs?head_sha={sha}&per_page=100&event=pull_request",
                       "--jq", "[.workflow_runs[] | {\"status\": .status, \"conclusion\": .conclusion}]"])
    except SystemExit as exc:
        return f"head {sha[:8]} runs could not be read ({exc})"
    try:
        runs = json.loads(out or "[]")
    except json.JSONDecodeError:
        return f"head {sha[:8]} run list could not be read — a head that cannot be verified is not merged"
    if not isinstance(runs, list) or not runs:
        return (f"head {sha[:8]} has no Actions run at all — absence-of-red is not green, so a head "
                f"whose CI never started is not merged (issue #1551)")
    concluded = [r for r in runs if str((r or {}).get("status") or "").lower() == "completed"]
    if len(concluded) != len(runs):
        pending = [str((r or {}).get("status") or "?") for r in runs
                   if str((r or {}).get("status") or "").lower() != "completed"]
        return (f"head {sha[:8]} still has an unfinished run ({', '.join(sorted(set(pending)))}) — "
                f"a mid-flight head is not verified, so it is not merged (issue #1551)")
    if not any(str((r or {}).get("conclusion") or "").lower() == "success" for r in concluded):
        why = "".join(f" {r.get('conclusion') or 'none'}" for r in concluded[:2]) or "none"
        return (f"head {sha[:8]} has no concluded green run (the run concluded: {why}) — "
                f"absence-of-red is not green, so a head whose CI never finished green is not merged "
                f"(issue #1551)")
    return None


def settle_unfinished_head(gh: str, repo: str, sha: str, attempts: int = SETTLE_ATTEMPTS,
                           delay: float = SETTLE_DELAY_S) -> "str | None":
    """Wait, bounded, for an `in_progress` run at this head to conclude — then re-ask the question.

    The #2101 casualty: `#2069` at `cc72588c` had all 16 check-runs `success`, but one *workflow run*
    row was still `in_progress`, so `no_concluded_green` deferred it under #1551. That row then
    finished green — and produced no completion this workflow watches, so nothing re-decided the
    head; the next scheduled sweep was hours away (the cron fires ~4-5x/day, measured), and a rebase
    force-pushed the green head away before it ran.

    So the deferral must schedule its OWN re-decision instead of hoping for another event. This
    waits a bounded time for the unfinished row to conclude and returns the fresh verdict: `None`
    when the head is now verified (the caller proceeds to merge, in this same run), or the deferral
    reason when it is still mid-flight after the bound.

    This does NOT weaken #1551: the head is still never merged while a run is genuinely unfinished.
    It only stops a *finite* wait from being replaced by an event that may never arrive.
    """
    reason = no_concluded_green(gh, repo, sha)
    for attempt in range(1, attempts + 1):
        if not reason or "unfinished run" not in reason:
            return reason
        time.sleep(delay)
        reason = no_concluded_green(gh, repo, sha)
        print(f"[auto-merge] head {sha[:8]}: waited {attempt}/{attempts} for the unfinished run — "
              f"{'now verified' if not reason else 'still not verified'}")
    return reason


def failing_checks(gh: str, repo: str, sha: str, trigger_green: bool = False) -> "str | None":
    """The first red check on this commit, or None when every concluded check passed.

    `mergeStateStatus` is not this. A failed `scope` job left #1401 `BLOCKED` on the review, and the
    recheck then called the pull request green and merged it with `--admin` (issue #1386). The check
    runs are the head pipeline. A conclusion that is not in `RED_CONCLUSIONS` is not a red: `skipped`
    stays mergeable (a docs-only head has no `linux` job), but `cancelled` and `neutral` are red
    (#1250 Finding B) — a killed run or a superseded-head neutral is not a green verdict, and a check
    that has not concluded yet is not a failure.

    A red row that a NEWER concluded row of the same job name AND workflow file has replaced is not
    a deferral reason (issue #2885): GitHub keeps every run's rows at the head (its `filter=latest`
    collapses only re-run attempts of the same run id, measured at PR #2882 head `585b03dd74`), so a
    head that was red once used to stay refused until the head sha moved. The collapse is
    `head_check_rows.superseded_ids` — the same module `ci_verdict.unjudged_reds` uses, so the merger
    and the verdict clear exactly the same rows and name exactly the same ones. A red whose group's
    newest row has NOT concluded stays red: the absence of red is not a pass.

    `trigger_green` is the sweep that a GREEN workflow-run completion triggered (auto-merge.yml's
    `merge` job only runs under `workflow_run.conclusion == 'success'`). For that sweep — and only
    for it — a concluded-red row posted by the verdict lane's own workflow FILE is a stale artifact
    of a previous attempt, not this head's verdict: the green completion IS the newest verdict
    decision for this head, and the fresh artifact row can land seconds AFTER the sweep read the
    head (measured wedge, issue #2991: PR #2990 deferred at 02:23:28Z on red row `136684722878` while
    its green row landed at 02:23:38Z). The skip is by workflow FILE, never by row name: the
    per-attempt `ci-verdict` JOB row lives in `ci.yml` and still blocks when the attempt judged
    itself red, and every red at a sweep with NO green trigger (recheck, red-check, explain) keeps
    the strict #1386 reading.
    """
    if not sha:
        return None
    try:
        runs = _check_runs(gh, repo, sha)
    except SystemExit as exc:
        return f"head {sha[:8]} check-runs could not be read ({exc})"
    if runs is None:
        return f"head {sha[:8]} check-runs were not readable"
    red = [r for r in runs if str((r or {}).get("conclusion") or "").lower() in RED_CONCLUSIONS]
    if not red:
        return None
    file_cache: dict = {}
    superseded = head_check_rows.superseded_ids(
        [r for r in runs if isinstance(r, dict)], RED_CONCLUSIONS,
        lambda row: _workflow_file(gh, repo, row, file_cache))
    live: list = []
    for r in red:
        rid = head_check_rows.row_sort_id(r if isinstance(r, dict) else {})
        if rid >= 0 and rid in superseded:
            m = _RUN_ONLY.search(str((r or {}).get("details_url") or ""))
            print(f"[auto-merge] superseded red (not a block): head {sha[:8]} "
                  f"name={(r or {}).get('name')} conclusion={(r or {}).get('conclusion')} "
                  f"run={m.group(1) if m else '?'} row={rid} — a newer "
                  "concluded row of the same job name and workflow file owns this head (issue #2885)")
            continue
        if trigger_green and _workflow_file(
                gh, repo, r if isinstance(r, dict) else {}, file_cache) == VERDICT_ARTIFACT_FILE:
            m = _RUN_ONLY.search(str((r or {}).get("details_url") or ""))
            print(f"[auto-merge] stale verdict artifact (not a block): head {sha[:8]} "
                  f"name={(r or {}).get('name')} conclusion={(r or {}).get('conclusion')} "
                  f"run={m.group(1) if m else '?'} row={rid} — this sweep was triggered by a run "
                  "that concluded GREEN at this head, and the verdict lane re-posts this row every "
                  "attempt; the red is a previous attempt's artifact, not this head's verdict "
                  "(issue #2991)")
            continue
        live.append(r)
    if not live:
        return None
    first = live[0] or {}
    url = str(first.get("details_url") or "")
    where = ""
    job = _RUN_JOB.search(url)
    if job:
        step = _failed_step(gh, repo, job.group(2))
        where = f", run {job.group(1)}, job {job.group(2)}"
        if step:
            where += f", step `{step}`"
    else:
        only = _RUN_ONLY.search(url)
        if only:
            where = f", run {only.group(1)}"
        elif url:
            where = f", {url}"
    return (f"head {sha[:8]} has a red check `{first.get('name')}` "
            f"({first.get('conclusion')}{where}) — a red pipeline is not merged (issue #1386)")


#: The account a workflow's own `GITHUB_TOKEN` acts as. `GET /user` cannot be read with an installation
#: token (403 "Resource not accessible by integration"), so the identity is not askable — and it does not
#: have to be, because it is deterministic. Naming it explicitly is what lets the guard below refuse a PR
#: this bot opened itself, instead of guessing and approving it (issue #874).
WORKFLOW_BOT = "github-actions[bot]"


def token_login(gh: str, token: str = "") -> str:
    """The account a token belongs to; "" when it cannot be asked (an installation token cannot)."""
    try:
        return _gh(gh, ["api", "user", "--jq", ".login"], token=token).strip()
    except SystemExit:
        return ""


def other_allowed_login(login: str) -> str:
    """The other of andyholst and asimov-agent. Empty when `login` is not one of those two."""
    me = (login or "").strip().lower()
    others = [name for name in ALLOWED_AUTHORS if name.lower() != me]
    allowed = {name.lower() for name in ALLOWED_AUTHORS}
    if me not in allowed or len(others) != 1:
        return ""
    return others[0]


def fill_cross_approver(gh: str) -> str:
    """Point APPROVER_TOKEN at the identity that did not open the pull request.

    A pull request opened by andyholst is approved as asimov-agent. A pull request opened
    by asimov-agent is approved as andyholst. GitHub refuses a self-approval. An
    APPROVER_TOKEN that is already set (the CI job's github.token) is left alone. The token
    value is never printed. Returns "" when the variable is set, otherwise the reason it
    stayed unset.
    """
    if (os.environ.get("APPROVER_TOKEN") or "").strip():
        print("[auto-merge] cross-approve: APPROVER_TOKEN is already set; leaving it")
        return ""
    me = token_login(gh)
    other = other_allowed_login(me)
    if not other:
        reason = (f"the active login `{me or 'unknown'}` is not one of "
                  f"{', '.join(ALLOWED_AUTHORS)}, so no other identity was selected")
        print(f"[auto-merge] cross-approve: {reason}")
        return reason
    got = subprocess.run(  # proc-allow: gh auth token is the host keyring read; stdout is the secret and is never printed
        [gh, "auth", "token", "--user", other], capture_output=True, text=True)
    token = (got.stdout or "").strip()
    if got.returncode != 0 or not token:
        reason = (f"`gh auth token --user {other}` failed ({got.returncode}); "
                  f"APPROVER_TOKEN stays unset")
        print(f"[auto-merge] cross-approve: {reason}")
        return reason
    who = token_login(gh, token=token)
    if who.lower() != other.lower() or who.lower() == (me or "").lower():
        reason = (f"the token asked for `{other}` answered as `{who or 'unknown'}`; "
                  f"refusing it so this run cannot self-approve")
        print(f"[auto-merge] cross-approve: {reason}")
        return reason
    os.environ["APPROVER_TOKEN"] = token
    print(f"[auto-merge] cross-approve: the merge token is `{me}`; "
          f"a pull request opened by `{me}` is approved as `{other}`")
    return ""


def approve(gh: str, repo: str, pr: int, head_sha: str, token: str = "") -> str:
    """Approve a green review-blocked PR, naming the run id and head sha it judged (#1619, #3174).

    The #1273 standard: a citable verdict names the run id AND the head sha it judged, so a reader or
    auditor can re-fetch the evidence from the review body alone. Before #1619 the approval body was
    generic text; #3174 found the filled-in id was the auto-merge job's OWN run at the BASE, so the
    id now comes only from `deciding_run()` — a green run verified at the tree being approved.
    """
    if not (head_sha or "").strip():
        print(f"[auto-merge] PR #{pr}: NOT approving — no head sha was supplied, so the review could not "
              f"say which tree was judged (a citable approval needs a head sha, #1619)", file=sys.stderr)
        return ""
    run = deciding_run(gh, repo, head_sha)
    actor = _run_actor(run)
    proof = ("the deciding run concluded green at that tree and the only thing missing was a "
             "required review, so this approval carries a citable verdict (run id + head sha, "
             "#1273/#1619)." if run else
             "no single deciding CI run could be verified at that tree, so this record cites no "
             "run id rather than the approving job's own run (issue #3174).")
    body = (f"Approved by the repo's `auto-merge` job (issue #491): the tree I judged is "
            f"`{(head_sha or '')[:40]}`, decided by {actor} — {proof} It merges immediately if the "
            "state becomes CLEAN; `do-not-merge` holds a PR at any time.")
    return _gh(gh, ["pr", "review", str(pr), "--repo", repo, "--approve", "--body", body], token=token)


def try_approve(gh: str, repo: str, pr: int, state: dict, dry: bool = False,
                approver_token: str = "") -> "str | None":
    """Approve a review-blocked green PR with the OTHER allowed identity; None on success, else the reason.

    GitHub refuses a pull request approving its own author, so the identity that approves must differ from
    the one that opened the PR. That is the normal case here (`andyholst` opens, the `asimov-agent` PAT
    approves); when the PR author IS the merge token's account — every bot PR — an optional second token
    (`APPROVER_TOKEN`) supplies the other identity. Without one, the caller falls back to the admin bypass.
    """
    author = ((state.get("author") or {}).get("login") or "").strip()
    me = token_login(gh)
    token = ""
    if author and author.lower() == me.lower():
        if not approver_token:
            return (f"a required review is missing, and the PR's author (`{author}`) is the merge token's own "
                    f"account — GitHub refuses a self-approval, so a human must approve it "
                    f"(or set APPROVER_TOKEN to the other allowed identity)")
        # The workflow's own token cannot answer `GET /user`; its identity is the runner's bot account.
        me = token_login(gh, token=approver_token) or WORKFLOW_BOT
        token = approver_token
        if author.lower() == me.lower():
            return (f"a required review is missing, and both tokens belong to `{me}` — GitHub refuses a "
                    f"self-approval, so a human must approve it")
    if author.lower() not in ALLOWED_AUTHORS and not _is_bot(author):
        return (f"a required review is missing, and the author `{author or 'unknown'}` is not one of this "
                f"repo's identities ({', '.join(ALLOWED_AUTHORS)}) or its own bot — a bot does not approve "
                f"a stranger's PR")
    if dry:
        print(f"[auto-merge] would approve PR #{pr} as `{me}` (a required review is the only blocker)")
        return None
    print(f"[auto-merge] PR #{pr} is green but blocked by a required review — approving as `{me}` "
          f"(authored by `{author}`)")
    print(approve(gh, repo, pr, str(state.get("headRefOid") or ""), token=token).strip())
    return None


def pr_comments(gh: str, repo: str, pr: int) -> list[str]:
    out = _gh(gh, ["pr", "view", str(pr), "--repo", repo, "--json",
                   ",".join(PR_VIEW_COMMENT_FIELDS)])
    return [str(c.get("body") or "") for c in (json.loads(out or "{}").get("comments") or [])]


def _record(outcome: "dict | None", kind: str, pr: int, reason: str = "") -> None:
    """Tally this sweep's own decision as it happens (issue #2652's record line).

    The record counts WHAT THE SWEEP DID: a merge it landed, an approval it posted, a
    deferral it decided. `outcome` is owned by `recheck`; every other caller passes None,
    so the single-PR decision path is byte-identical to before.
    """
    if outcome is not None:
        outcome.setdefault(kind, []).append((pr, reason))


def defer(gh: str, repo: str, pr: int, head_sha: str, reason: str, dry: bool = False,
          outcome: "dict | None" = None) -> None:
    """Say why on the PR, once per head SHA: a run log is not where a reviewer looks."""
    print(f"[auto-merge] PR #{pr} deferred to a human: {reason}")
    _record(outcome, "deferred", pr, reason)
    marker = DEFERRAL_MARKER.format((head_sha or "")[:40])
    if dry:
        print(f"[auto-merge] would comment the deferral on PR #{pr} ({marker})")
        return
    if any(marker in body for body in pr_comments(gh, repo, pr)):
        print(f"[auto-merge] PR #{pr} already carries this deferral for {(head_sha or '')[:8]}")
        return
    text = (f"{marker}\n\n**Not auto-merged.** The run is done, but GitHub will not take the merge yet:\n\n"
            f"- reason: {reason}\n\n"
            f"Unblock it and the next green run merges it: a conflicting or stale branch needs a rebase "
            f"(the rebase bot does this every six hours), a required review needs an approving review, a "
            f"pending check needs the run to finish, and `do-not-merge` is the human hold — remove it when "
            f"the review is done.\n\n"
            f"`make auto-merge-explain PR={pr} REPO={repo}` prints the same verdict at any time.")
    _gh(gh, ["pr", "comment", str(pr), "--repo", repo, "--body", text])


def merge(gh: str, repo: str, pr: int, head_sha: str, delete_branch: bool = True,
          admin: bool = False) -> str:
    """Squash-merge exactly the validated commit; delete the branch only when it is in THIS repo.

    `admin` is the bypass for a required review. GitHub refuses a self-approval, and the owner PAT is
    the account that opens these PRs, so an approval can never clear that block. The bypass is passed
    only after the author gate has already accepted the opener.
    """
    argv = ["pr", "merge", str(pr), "--repo", repo, "--squash"]
    if delete_branch:
        argv.append("--delete-branch")
    if admin:
        argv.append("--admin")
    argv += ["--match-head-commit", head_sha]
    return _gh(gh, argv)


def _same_repo(state: dict, repo: str) -> bool:
    head_repo = ((state.get("headRepository") or {}).get("nameWithOwner") or "").lower()
    return not head_repo or head_repo == repo.lower()


def announce_merge(gh: str, repo: str, pr: int, head_sha: str, admin: bool = False,
                   dry: bool = False) -> None:
    """Say on the PR what was merged, at which sha, by which run, and why it was allowed (rule 14, #873).

    Idempotent per head sha, like the deferral: a recheck that finds the PR already merged must not post twice.
    """
    marker = MERGE_MARKER.format(head_sha)
    if not (head_sha or "").strip():
        # An empty sha makes the marker `<!-- auto-merge: merged  -->`, which matches every other empty-sha
        # announcement, and "head sha judged: ``" is evidence that identifies nothing. Refuse loudly: rule 14
        # exists so a reader can check WHICH tree was merged, and a comment that cannot answer that is noise
        # wearing the shape of an audit line.
        print(f"[auto-merge] PR #{pr}: NOT announcing the merge — no head sha was supplied, so the comment "
              f"could not say which tree was merged (rule 14, #873)", file=sys.stderr)
        return
    if dry:
        print(f"[auto-merge] would announce the merge on PR #{pr} ({marker})")
        return
    if any(marker in body for body in pr_comments(gh, repo, pr)):
        return
    # #3174: `GITHUB_RUN_ID` in this workflow is the APPROVING job's own run at the BASE, not the
    # green CI run that judged the head. Cite only a run verified at this head (or none at all).
    run = deciding_run(gh, repo, head_sha)
    actor = _run_actor(run)
    how = "green CI run + `mergeStateStatus: CLEAN`"
    if admin:
        how += ", merged with `--admin` because the required review cannot be self-approved"
    text = (f"{marker}\n\n**Merged by `auto-merge`.**\n\n"
            f"- run: {actor}\n"
            f"- head sha judged: `{head_sha}`\n"
            f"- decision: {how}\n\n"
            "Published because a merger that merges silently is the same defect as two lanes on one branch: "
            "the next reader cannot tell work from coincidence (fleet rule 14, issue #873).")
    try:
        _gh(gh, ["pr", "comment", str(pr), "--repo", repo, "--body", text])
    except SystemExit as exc:
        # The merge already happened, so a failure here must not read as "the run failed" without saying
        # what DID: name the merge and the missing record in one line, then re-raise so it stays loud (the
        # run-failure reactor is the consumer). Silence is the defect rule 14 exists to remove; a bare
        # `gh … failed` would charge the merge itself for a comment that never landed.
        print(f"[auto-merge] PR #{pr}: MERGED at {head_sha} but the rule-14 announcement could NOT be posted "
              f"— the PR has no audit line: {exc}", file=sys.stderr)
        raise


def commit_checkbox_hold(gh: str, repo: str, pr: int) -> "str | None":
    """The merge-lane half of checkbox parity (issue #2519).

    PR #2509 merged as squash `49f0cc3be` with `checked=0 unchecked=3` in its commit text: the
    issue/PR-body pair was locked by #2511, but the THIRD artifact — the commit message that
    permanently lands on `main` — was never read. This re-runs `check_pr_hygiene.commit_text_findings`
    (imported, never restated) against the PR's live commit messages and live PR body, immediately
    before `gh pr merge` would fire.

    Returns the deferral reason, or None. A failure defers to a human through the existing
    one-comment-per-head deferral machinery — it never merges, and it never reds the job: the fix is
    on the branch (re-tick the commit messages), not a re-run.
    """
    from check_pr_hygiene import commit_text_findings  # noqa: PLC0415

    # The separator must reach JQ as an escape, never as a real NUL in argv: a Python
    # "\u0000" in the argument string is an embedded null byte and execv refuses it.
    out = _gh(gh, ["api", f"repos/{repo}/pulls/{pr}/commits", "--paginate",
                   "--jq", '.[].commit.message + "\\u001e"'])
    messages = [m for m in out.split("\u001e") if m.strip()]
    body = _gh(gh, ["pr", "view", str(pr), "--repo", repo, "--json", "body", "--jq", '.body // ""'])
    findings = commit_text_findings(messages, body or "")
    if not findings:
        return None
    return " || ".join(f"{f['key']}: {f['detail']}" for f in findings)


#: The two halves of a landing (issue #5024): the merge, and the closure read that proves the merge closed
#: what the PR claimed. Each half gets its own exit code so the lane's status names the half that failed.
LANDING_OK = 0
NOT_MERGED = 2
CLOSURE_UNVERIFIED = 3


def _emit_output(name: str, value: str) -> None:
    """Write `name=value` to `$GITHUB_OUTPUT` when the caller is a workflow step (issue #5024)."""
    path = (os.environ.get("GITHUB_OUTPUT") or "").strip()
    if not path:
        return
    with open(path, "a") as fh:
        fh.write(f"{name}={value}\n")


def landing_verdict(gh: str, repo: str, pr: int, merged: bool) -> int:
    """Report the landing as two halves, each with its own exit code (issue #5024).

    `make auto-merge` used to end with the closure read, so a merge that landed and a closing keyword that
    never bound shared exit code 1 with every other failure: measured on run 46992887298 (job `merge`, head
    `72576418fa6b`) the PR merged, `[verify-closure] #5015: OPEN` printed, and the lane redded as if the
    merge had failed. `0` = landed AND verified; `3` = landed, closure unverified (the merge is not the
    failure); `2` = the PR never merged.
    """
    rc = verify_closure.verify(gh, repo, pr)
    if rc == 0:
        return LANDING_OK
    if rc == 2 or not merged:
        print(f"[auto-merge] PR #{pr}: landing FAILED (the PR is not merged) — the merge half is the "
              f"failure", file=sys.stderr)
        return NOT_MERGED
    print(f"[auto-merge] PR #{pr}: landing OK (the merge landed); closure unverified "
          f"(verify-closure rc={rc}) — the defect is the closing keyword, not the merge", file=sys.stderr)
    return CLOSURE_UNVERIFIED


def _landing(gh: str, repo: str, pr: int, merged: bool, closure_step: bool) -> int:
    """End a merge path either with both halves in one verdict, or with the merge half alone (#5024).

    `--closure-step` is what the CI lane passes: the merge step's exit code is the merge decision only, and
    `landed=` goes to `$GITHUB_OUTPUT` so the closure read runs as the step named for it.
    """
    if not closure_step:
        return landing_verdict(gh, repo, pr, merged)
    _emit_output("landed", "true" if merged else "false")
    print(f"[auto-merge] PR #{pr}: merge half {'landed' if merged else 'did not land'}; the closure read "
          f"is its own step (#5024)")
    return LANDING_OK if merged else NOT_MERGED


def _merge(gh: str, repo: str, pr: int, head_sha: str, state: dict, dry: bool,
           admin: bool = False, outcome: "dict | None" = None, closure_step: bool = False) -> int:
    same = _same_repo(state, repo)
    keeps = " (its branch stays in the fork)" if not same else ""
    bypass = " (admin: the required review cannot be self-approved)" if admin else ""
    if dry:
        print(f"[auto-merge] would squash-merge PR #{pr} at {(head_sha or '')[:8]}{keeps}{bypass}")
        return 0
    print(f"[auto-merge] merging PR #{pr} at {(head_sha or '')[:8]} (green + CLEAN){keeps}{bypass}")
    try:
        print(merge(gh, repo, pr, head_sha, delete_branch=same, admin=admin).strip())
    except SystemExit as exc:
        # A refusal the instant `gh pr merge` runs is the #2236 race: a sibling auto-merge run, or a
        # transient async recompute, can move the PR between this run's own `pr view` (which said
        # CLEAN) and the merge call — GitHub then answers `Pull Request is not mergeable`. The gate's
        # contract, honoured everywhere else, is "a refusal is a deferral with the reason on the PR,
        # never a red run"; the plain-CLEAN and post-approval paths were the two that lacked it (run
        # 42469582901 died red on PR #2102 that a sibling had just merged). Re-read: already MERGED —
        # a sibling landed it, so this run is SUCCESS, not red, and there is nothing to defer; still
        # OPEN — the refusal is real, so say why on the PR.
        again = pr_state(gh, repo, pr)
        if (str(again.get("state") or "")).upper() == "MERGED":
            print(f"[auto-merge] PR #{pr}: merge at {(head_sha or '')[:8]} was refused because a "
                  f"sibling run already merged it — treating the already-done merge as success, "
                  f"never a red run (#2236)")
            return _landing(gh, repo, pr, merged=True, closure_step=closure_step)
        _emit_output("landed", "false")
        defer(gh, repo, pr, head_sha,
              f"GitHub refused the merge at {(head_sha or '')[:8]}: {exc}", dry=dry,
              outcome=outcome)
        return 0
    _record(outcome, "merged", pr)
    announce_merge(gh, repo, pr, head_sha, admin=admin)
    return _landing(gh, repo, pr, merged=True, closure_step=closure_step)


#: GitHub computes `mergeStateStatus` asynchronously after a review, so the read taken the instant the
#: approval lands still says BLOCKED (issue #531). Poll, bounded, before deciding.
RECHECK_ATTEMPTS = 6
RECHECK_DELAY = 5.0


def settle_mergeable(gh: str, repo: str, pr: int, attempts: int = 0,
                     delay: float = -1.0) -> dict:
    """Wait for GitHub to COMPUTE `mergeable`, instead of reading `UNKNOWN` and giving up (issue #558).

    GitHub computes `mergeable` asynchronously: a read immediately after a run finishes can answer
    `UNKNOWN`, which is neither "conflicts" nor "mergeable". Measured on PR #552 (run 39931464102): the run
    read `mergeable: UNKNOWN`, deferred with "GitHub has not finished computing it", and nothing retried it —
    the PR was green, clean and merged by the next run that happened to look.
    """
    n = attempts or RECHECK_ATTEMPTS
    wait = RECHECK_DELAY if delay < 0 else delay
    state = pr_state(gh, repo, pr)
    for attempt in range(1, n + 1):
        if (state.get("mergeable") or "").upper() != "UNKNOWN":
            return state
        if attempt == n:
            break
        print(f"[auto-merge] PR #{pr}: GitHub has not computed `mergeable` yet "
              f"(UNKNOWN, {attempt}/{n}); waiting instead of deferring")
        time.sleep(wait)
        state = pr_state(gh, repo, pr)
    return state


def wait_for_merge_state(gh: str, repo: str, pr: int, attempts: int = 0,
                         delay: float = -1.0) -> dict:
    """Re-read the PR until its merge state reflects the approval, or the attempts run out.

    A single read right after `gh pr review --approve` reports the PRE-approval state: measured on PR #530
    (run 39892494540) the job approved as `asimov-agent`, read `BLOCKED`, and abandoned the legitimate path
    — while the PR was `APPROVED`/`CLEAN` seconds later (issue #531).
    """
    n = attempts or RECHECK_ATTEMPTS
    wait = RECHECK_DELAY if delay < 0 else delay
    state = pr_state(gh, repo, pr)
    for attempt in range(1, n + 1):
        if (state.get("mergeStateStatus") or "").upper() == REQUIRED_MERGE_STATE:
            return state
        if attempt == n:
            break
        print(f"[auto-merge] PR #{pr}: waiting for the approval to take effect "
              f"(mergeStateStatus {state.get('mergeStateStatus') or 'UNKNOWN'}, {attempt}/{n})")
        time.sleep(wait)
        state = pr_state(gh, repo, pr)
    return state


def _clear_review(gh: str, repo: str, pr: int, head_sha: str, state: dict, dry: bool,
                  outcome: "dict | None" = None, trigger_green: bool = False,
                  closure_step: bool = False) -> int:
    """Clear the one procedural block a bot may clear: a required review (issue #524).

    Order matters, and it is the order `trending-local-llms` gets for free: approve as the identity that is
    NOT the author, then merge the validated commit normally. Whichever path merges announces on the PR
    (rule 14, #873). `--admin` is the last resort, because GitHub
    refuses it wherever the review rule is enforced for admins — which is why #491's bypass has never
    merged anything (measured: PR #523, run 39816912388).
    """
    why = try_approve(gh, repo, pr, state, dry=dry,
                      approver_token=(os.environ.get("APPROVER_TOKEN") or "").strip())
    if why is None:
        if dry:
            return 0
        _record(outcome, "approved", pr)      # the approval landed: the sweep's own act (#2652)
        state = wait_for_merge_state(gh, repo, pr)      # bounded: the approval is not instant
        reason = decide(state, head_sha, repo_owner=repo.split("/")[0])
        if reason is None:
            return _merge(gh, repo, pr, head_sha, state, dry, outcome=outcome,
                          closure_step=closure_step)
        # The approval DID land; say so, and name the state it was still stuck in — never `None`.
        why = (f"the approval landed, but the PR did not become mergeable within the wait "
               f"(mergeStateStatus {state.get('mergeStateStatus') or 'UNKNOWN'}: {reason})")
        print(f"[auto-merge] PR #{pr}: {why}")
        # The approval landed and the pull request is still not CLEAN. That is a red or unfinished
        # pipeline (UNSTABLE on #1401 after the scope job failed). `--admin` would skip it. Defer.
        defer(gh, repo, pr, head_sha, why, dry=dry, outcome=outcome)
        return 0
    print(f"[auto-merge] PR #{pr} cannot be approved: {why}")
    red = failing_checks(gh, repo, head_sha, trigger_green=trigger_green)
    if red:
        defer(gh, repo, pr, head_sha, red, dry=dry, outcome=outcome)
        return 0
    if dry:
        print(f"[auto-merge] would fall back to --admin for PR #{pr}")
        return 0
    print(f"[auto-merge] PR #{pr}: falling back to --admin (the review cannot be cleared legitimately)")
    try:
        print(merge(gh, repo, pr, head_sha, delete_branch=_same_repo(state, repo), admin=True).strip())
        # Rule 14 (#873): the admin path is a merge too, so it publishes what it acted on. It is called
        # AFTER the merge returned: a refusal raises SystemExit and reaches the deferral below instead,
        # so a run that could not merge never announces one.
        announce_merge(gh, repo, pr, head_sha, admin=True)
        _record(outcome, "merged", pr)
    except SystemExit as exc:
        # A refusal here is a policy deferral, not a broken gate: say so ON the PR (the #491 rule) and
        # never let a run that could not merge look like one that chose not to (#513).
        defer(gh, repo, pr, head_sha, f"{why}; the admin merge was refused too: {exc}", dry=dry,
              outcome=outcome)
        _emit_output("landed", "false")
        return 0
    return _landing(gh, repo, pr, merged=True, closure_step=closure_step)


def _merge_review_cleared(gh: str, repo: str, pr: int, head_sha: str, state: dict, dry: bool,
                          outcome: "dict | None" = None, trigger_green: bool = False,
                          closure_step: bool = False) -> int:
    """Merge a review-blocked PR whose block was cleared by a BOT VERDICT at this head (issue #852).

    The verdict is the review, but GitHub's `reviewDecision` cannot be moved by it (an approval of a
    bot-authored PR is refused by GitHub itself), so the block is a procedural identity block and the
    merge is the `--admin` path that bypasses it. A refusal is a deferral with the reason ON the PR,
    never a red run: a repository that enforces the review rule for admins simply waits for a human.
    """
    red = failing_checks(gh, repo, head_sha or (state.get("headRefOid") or ""),
                         trigger_green=trigger_green)
    if red:
        defer(gh, repo, pr, head_sha, red, dry=dry, outcome=outcome)
        return 0
    not_green = no_concluded_green(gh, repo, head_sha or (state.get("headRefOid") or ""))
    if not_green:
        defer(gh, repo, pr, head_sha, not_green, dry=dry, outcome=outcome)
        return 0
    verdict = bot_verdict.verdict_for_head(state.get("comments") or [],
                                           (state.get("headRefOid") or ""))
    who = verdict["reviewer"] if verdict else "unknown"
    if dry:
        print(f"[auto-merge] would merge PR #{pr} at {(head_sha or '')[:8]} on the bot verdict at this "
              f"head (reviewer `{who}`); the required review cannot be self-approved, so the merge uses "
              f"--admin")
        return 0
    print(f"[auto-merge] PR #{pr} is green and review-blocked, with a bot verdict at "
          f"{(head_sha or '')[:8]} from `{who}` — merging on the verdict (--admin: the review block "
          f"cannot be cleared by an approval a bot may post)")
    try:
        print(merge(gh, repo, pr, head_sha, delete_branch=_same_repo(state, repo), admin=True).strip())
    except SystemExit as exc:
        defer(gh, repo, pr, head_sha,
              f"a bot verdict at {(head_sha or '')[:8]} from `{who}` cleared the review, but GitHub "
              f"refused the merge: {exc}", dry=dry, outcome=outcome)
        _emit_output("landed", "false")
        return 0
    _record(outcome, "merged", pr)
    return _landing(gh, repo, pr, merged=True, closure_step=closure_step)


def run(gh: str, repo: str, pr: int, head_sha: str, dry: bool = False,
        approve_when_review_required: bool = False, actor: str = "",
        settle: bool = True, outcome: "dict | None" = None,
        trigger_green: bool = False, closure_step: bool = False) -> int:
    state = pr_state(gh, repo, pr)
    if (state.get("mergeable") or "").upper() == "UNKNOWN" and not dry:
        state = settle_mergeable(gh, repo, pr)
    fields = ("state", "isDraft", "mergeable", "mergeStateStatus", "reviewDecision", "headRefOid",
              "baseRefName")
    print(f"[auto-merge] PR #{pr}: " + json.dumps({k: state.get(k) for k in fields}))
    refused = author_may_merge(gh, repo, state, actor=actor)
    if refused:
        defer(gh, repo, pr, head_sha, refused, dry=dry, outcome=outcome)
        return 0
    red = failing_checks(gh, repo, head_sha or (state.get("headRefOid") or ""),
                         trigger_green=trigger_green)
    if red:
        defer(gh, repo, pr, head_sha or (state.get("headRefOid") or ""), red, dry=dry,
              outcome=outcome)
        return 0
    # A SINGLE-PR sweep (`merge`, one head) may wait out its own unfinished row (#2101). A MULTI-PR
    # sweep (`recheck`, up to MAX_RECHECK_PRS heads) must NOT: 50 heads x the 3-minute bound is 150
    # minutes against the recheck job's 10-minute timeout, so the retry would be killed by its own
    # patience. The recheck takes the fast read and lets the next pass (or the merge job's in-run
    # settle) do the waiting.
    not_green = (settle_unfinished_head(gh, repo, head_sha or (state.get("headRefOid") or ""))
                 if settle
                 else no_concluded_green(gh, repo, head_sha or (state.get("headRefOid") or "")))
    if not_green:
        defer(gh, repo, pr, head_sha or (state.get("headRefOid") or ""), not_green, dry=dry,
              outcome=outcome)
        return 0
    reason = decide(state, head_sha, repo_owner=repo.split("/")[0])
    if reason and approve_when_review_required and review_blocked(state):
        return _clear_review(gh, repo, pr, head_sha, state, dry, outcome=outcome,
                             trigger_green=trigger_green, closure_step=closure_step)
    if reason:
        defer(gh, repo, pr, head_sha, reason, dry=dry, outcome=outcome)
        return 0
    checkbox_hold = commit_checkbox_hold(gh, repo, pr)
    if checkbox_hold:
        defer(gh, repo, pr, head_sha, checkbox_hold, dry=dry, outcome=outcome)
        return 0
    if review_blocked(state):
        # decide() cleared the review block: only a bot verdict at this head can do that (#852).
        return _merge_review_cleared(gh, repo, pr, head_sha, state, dry, outcome=outcome,
                                     trigger_green=trigger_green, closure_step=closure_step)
    return _merge(gh, repo, pr, head_sha, state, dry, outcome=outcome,
                  closure_step=closure_step)


#: GitHub refuses further comments on an issue past this many. Measured on the rolling tracker
#: #2652 (2500 comments, main run 47732804135): addComment answers `Commenting is disabled on
#: issues with more than 2500 comments`, and `_gh` turns that into a SystemExit — a full diary
#: reddened a lane whose whole job is landing green PRs.
COMMENT_CAP = 2500
#: Every rolling-record tracker carries this title (issue #2652), so a rotation can find its siblings.
TRACKER_TITLE = "sweepers: rolling record tracker (auto-merge + auto-approve)"
TRACKER_TITLE_RE = re.compile(r"sweepers: rolling record tracker", re.I)
#: The dedupe marker a tracker keeps, so a re-run never files a second one.
RECORD_MARKER = "<!-- rolling-record-tracker -->"


def _issue_json(gh: str, repo: str, args: list[str]) -> list | dict:
    try:
        return json.loads(_gh(gh, args) or "[]")
    except SystemExit:
        return []


def comment_count(value) -> int:
    """The tally behind a `comments` field, whatever shape gh handed back.

    Measured 2026-12-08 with gh 2.106.0: `gh issue view --json comments` answers with the comment
    OBJECTS, not a number (main runs 47952723772, 47951232576, 47948708202 all died here on
    `int()` of a list, exit 2 before the lane looked at a single PR). A count is still accepted
    so a reader who passes a number, or a fixture that reports one, keeps working.
    """
    if isinstance(value, (list, tuple)):
        return len(value)
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def tracker_comment_count(gh: str, repo: str, issue: int) -> int:
    """How many comments GitHub reports on `issue`; the cap if the issue is closed or unreadable."""
    info = _issue_json(gh, repo, ["issue", "view", str(issue), "--repo", repo,
                                  "--json", "number,comments,state"])
    if isinstance(info, list):
        info = info[0] if info else {}
    if str(info.get("state", "OPEN")).upper() != "OPEN":
        return COMMENT_CAP
    return comment_count(info.get("comments"))


def tracker_body(seed: int) -> str:
    """The body of a freshly filed rolling-record tracker, through the one issue renderer (#745)."""
    return issue_body.render(
        marker=RECORD_MARKER,
        problem="The rolling record tracker has reached GitHub's comment cap, so the sweep that "
               "writes its own verdicts onto it can no longer write them.",
        why="Without a written record a sweep's deferrals are invisible between runs: nobody can see "
           "which PRs the merger is holding, or why. The auto-merge lane also dies on the refused "
           "comment, which stops every PR the lane would otherwise land.",
        how=["This issue is the new tracker: every sweep posts one `[sweep <stamp>]` comment here.",
             "The merger rotates to the next open tracker with headroom when one fills up."],
        benefit="Sweep decisions stay on the record, and a full tracker stops reddening the lane.",
        acceptance=["Sweeps post their record on this issue (proven by a green auto-merge run on main)",
                    "The tracker never fills past GitHub's comment cap without a successor filed"],
        technical=[f"Filed by `scripts/auto_merge.py` when every open tracker carrying the title "
                   f"`{TRACKER_TITLE}` is at the {COMMENT_CAP}-comment cap.",
                   f"Seed tracker it replaces: #{seed}."],
    )


def new_tracker(gh: str, repo: str, seed: int) -> "int | None":
    """File a fresh rolling-record tracker; return its number, or None if filing failed."""
    siblings = [int(i["number"]) for i in _issue_json(
        gh, repo, ["issue", "list", "--repo", repo, "--state", "open", "--limit", "200",
                   "--json", "number,title,comments"])
        if TRACKER_TITLE_RE.search(str(i.get("title", "")))]
    try:
        out = _gh(gh, ["issue", "create", "--repo", repo, "--title",
                       f"{TRACKER_TITLE} (record {len(siblings) + 1})",
                       "--body", tracker_body(seed)])
    except SystemExit as exc:
        print(f"[auto-merge] WARN: the tracker could not be filed ({exc})")
        return None
    m = re.search(r"/issues/(\d+)", out or "")
    return int(m.group(1)) if m else None


def record_tracker(gh: str, repo: str, seed: int) -> "int | None":
    """Which issue the sweep record can still be written to (issue #2652, #6355).

    The seed is used while it has headroom. At the cap the sweep looks for an open tracker of the
    same title with headroom, and files one when none exists. `None` means no tracker is reachable,
    which the caller turns into a WARN — never a red lane.
    """
    if tracker_comment_count(gh, repo, seed) < COMMENT_CAP:
        return seed
    cands = [i for i in _issue_json(gh, repo, ["issue", "list", "--repo", repo, "--state", "open",
                                               "--limit", "200", "--json", "number,title,comments"])
             if TRACKER_TITLE_RE.search(str(i.get("title", "")))
             and comment_count(i.get("comments")) < COMMENT_CAP]
    if cands:
        chosen = min(cands, key=lambda i: comment_count(i.get("comments")))
        print(f"[auto-merge] #{seed} is at the {COMMENT_CAP}-comment cap; the record goes to "
              f"#{chosen['number']}")
        return int(chosen["number"])
    fresh = new_tracker(gh, repo, seed)
    if fresh:
        print(f"[auto-merge] every rolling-record tracker is full; filed #{fresh} as the new one")
    return fresh


def deferred_for_head(gh: str, repo: str, pr: int, head_sha: str) -> bool:
    """Whether this PR carries a deferral marker for exactly this head (issue #545)."""
    if not head_sha:
        return False
    marker = DEFERRAL_MARKER.format(head_sha[:40])
    return any(marker in body for body in pr_comments(gh, repo, pr))


def has_any_deferral_marker(gh: str, repo: str, pr: int) -> bool:
    """Whether this PR carries a deferral marker for ANY head (issue #1910).

    `deferred_for_head` alone cannot see a PR the gate deferred at an OLD head whose head
    then moved: the marker names a previous tree, so the current head has no marker and the
    recheck would print "not a retry" and skip a green head forever. Carrying ANY deferral
    marker is the sign this PR is the merger's own backlog — it was already deferred, the
    head moved, and the new head deserves the same decision, not a permanent skip.
    """
    return any("auto-merge: deferred" in body for body in pr_comments(gh, repo, pr))


def recheck(gh: str, repo: str, max_prs: int = MAX_RECHECK_PRS, dry: bool = False,
            record: "int | None" = None) -> int:
    """Re-evaluate open PRs the gate deferred, plus any green head no sweep ever decided (#545, #2101).

    A deferral is exit 0 by design, so nothing retries it: the blocker can clear (a secret added, a review
    posted, `do-not-merge` removed, a pending check finished) and the PR stays green and unmerged until a
    push. This sweep closes that hole by running the SAME decision again — no second merge path.

    Two classes are swept, and the second one is #2101's gap:

      * a PR the gate deferred at the head it still has (#545), and a green head whose marker became
        stale by a head move (#1910);
      * ANY open PR whose CURRENT head has a concluded green run and no red check, whether or not it
        carries a deferral marker. A sweep that was CANCELLED never posted a marker — the concurrency
        group cancels 41% of sweeps — so a marker-only net is blind to exactly the PRs the cancellation
        produces. The negative control is the same read: a red check, or a head with no concluded green
        run, is still refused (so an un-pushed red head is never merged).

    `max_prs` defaults to MAX_RECHECK_PRS rather than 5: with 12 open PRs a cap of 5 starved 7 of them
    every sweep (#2101). The sweep is idempotent, so covering them all costs reads, not merges.

    `CROSS_APPROVE=1` (the host sweeper; `make auto-merge-recheck CROSS=1`) fills APPROVER_TOKEN
    from the other logged-in identity before any decision. CI does not set that variable: it
    already passes APPROVER_TOKEN as `github.token`.
    """
    if (os.environ.get("CROSS_APPROVE") or "").strip() == "1":
        fill_cross_approver(gh)
    out = _gh(gh, ["pr", "list", "--repo", repo, "--state", "open", "--limit", "100",
                   "--json", "number,headRefOid"])
    prs = json.loads(out or "[]")
    # `record` (issue #2652): the sweep tallies its OWN decisions and posts them as one
    # comment on the named issue after the pass. Without it nothing changes.
    sweep: dict = {"merged": [], "approved": [], "deferred": []}
    seen = 0
    for pr in prs:
        num = int(pr["number"])
        head = (pr.get("headRefOid") or "")
        if not deferred_for_head(gh, repo, num, head):
            state = pr_state(gh, repo, num)
            blocked = review_blocked(state)
            red = failing_checks(gh, repo, head)
            red_why = red if red else None
            # A PR the gate deferred at an OLD head whose CURRENT head is green: the marker
            # is stale-by-move, and the head would otherwise be skipped forever (issue #1910).
            stale_by_move = has_any_deferral_marker(gh, repo, num) and not red and not \
                no_concluded_green(gh, repo, head)
            # #2101: a CANCELLED sweep leaves NO marker, so a marker-only net is blind to exactly
            # the PRs the 41%-cancellation rate produces. Any open PR whose current head has a
            # concluded green run and no red check is the merger's own backlog too. The negative
            # control is unchanged: a red check, or a head with no concluded green run, is refused.
            green_unmarked = (not has_any_deferral_marker(gh, repo, num)
                              and not red and not no_concluded_green(gh, repo, head))
            if not blocked and not stale_by_move and not green_unmarked:
                print(f"[recheck] #{num}: no deferral marker for {(head or '?')[:8]} and its head "
                      f"is not concluded green — not a retry")
                continue
            if red_why:
                print(f"[recheck] #{num}: {red_why}")
                defer(gh, repo, num, head, red_why, dry=dry, outcome=sweep)
                continue
            if seen >= max_prs:
                print(f"[recheck] cap reached ({max_prs} PRs this sweep); the rest waits for the next one")
                break
            seen += 1
            why = ("review is the only blocker" if blocked
                   else (f"the head moved since the deferral, and {(head or '?')[:8]} is green "
                         f"(stale-by-move marker, issue #1910)" if stale_by_move
                         else f"{(head or '?')[:8]} is a concluded green head that NO sweep ever "
                              f"decided (no deferral marker — a cancelled sweep leaves none, "
                              f"issue #2101)"))
            print(f"[recheck] #{num}: {why} at {(head or '?')[:8]} — re-evaluating")
            if dry:
                print(f"[recheck] #{num}: --dry, decision not run")
                continue
            run(gh, repo, num, head, dry=False, approve_when_review_required=True,
                actor=token_login(gh), settle=False, outcome=sweep)
            continue
        if seen >= max_prs:
            print(f"[recheck] cap reached ({max_prs} PRs this sweep); the rest waits for the next one")
            break
        seen += 1
        print(f"[recheck] #{num}: retrying the deferral at {head[:8]}")
        if dry:
            print(f"[recheck] #{num}: --dry, decision not run")
            continue
        # The sweep runs as the repository's own scheduled job, so the token's account is its actor: that is
        # what authorises a bot-opened PR (a bot has no permission endpoint to ask).
        run(gh, repo, num, head, dry=False, approve_when_review_required=True,
            actor=token_login(gh), settle=False, outcome=sweep)
    if record:
        # One greppable comment per sweep on the tracker issue (issue #2652). The counts are
        # the decisions THIS sweep took, and every deferral this sweep decided names its reason.
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        first = (f"[sweep {stamp}] merged={len(sweep['merged'])} "
                 f"approved={len(sweep['approved'])} deferred={len(sweep['deferred'])}")
        lines = [f"- PR #{pr}: {why}" for pr, why in sweep["deferred"]]
        if dry:
            print(f"[recheck] --dry: the record for #{record} would read: {first}")
        else:
            # issue #2953: the record is an ISSUE comment, and the owner PAT behind the
            # sweep's ambient GH_TOKEN cannot create issue comments — every such post died
            # with `GraphQL: Resource not accessible by personal access token (addComment)`
            # (auto-merge runs 44658425503…44664497025 on main f71e48e251). `RECORD_TOKEN`
            # names a token whose account IS allowed (the lane sets it to `github.token`,
            # whose workflow permissions carry `issues: write` — #874's two-identity
            # doctrine, now applied to issue comments). Unset (host runs) keeps the ambient
            # token: byte-identical to the pre-#2953 behaviour.
            rec_token = (os.environ.get("RECORD_TOKEN") or "").strip()
            tracker = record_tracker(gh, repo, record)
            body = "\n".join([first, *lines])
            if tracker is None:
                print(f"[recheck] WARN: no tracker with comment headroom is reachable for #{record}; "
                      f"the record is printed here instead")
                print(body)
            else:
                try:
                    _gh(gh, ["issue", "comment", str(tracker), "--repo", repo, "--body", body],
                        token=rec_token)
                    print(f"[recheck] sweep record posted on #{tracker}: {first}")
                except SystemExit as exc:
                    # A record is a record. It is never a gate: the sweep's decisions were already
                    # made and reported above, so a refused post must not redden the lane (#6355).
                    print(f"[recheck] WARN: the record could not be posted on #{tracker} ({exc}); "
                          f"printing it to the log instead")
                    print(body)
    if seen == 0:
        print("[recheck] no deferred PR needs a retry")
    return 0


def alert_merged_red(gh: str, repo: str, limit: int = 20, dry: bool = False) -> int:
    """Comment once on a merged PR whose head check-set was red (issue #1386).

    The merge gate stops the next one. This is the owner-facing record of one that already landed:
    the head sha that was red, the merge commit, and whether that merge commit's own checks are red
    or clear. A later green re-run on the merge commit is not evidence the head was green.
    """
    out = _gh(gh, ["pr", "list", "--repo", repo, "--state", "merged", "--limit", str(limit),
                   "--json", "number,headRefOid,mergeCommit"])
    prs = json.loads(out or "[]")
    posted = 0
    for pr in prs:
        num = int(pr["number"])
        head = (pr.get("headRefOid") or "").strip()
        if not head:
            continue
        red = failing_checks(gh, repo, head)
        if not red:
            continue
        marker = MERGED_RED_MARKER.format(head)
        if any(marker in body for body in pr_comments(gh, repo, num)):
            print(f"[auto-merge] #{num} already carries the merged-over-red alert for {head[:8]}")
            continue
        merge_oid = ((pr.get("mergeCommit") or {}).get("oid") or "").strip()
        if merge_oid:
            merge_red = failing_checks(gh, repo, merge_oid)
            if merge_red:
                counter = (f"The merge commit `{merge_oid}` is red too: {merge_red}")
            else:
                counter = (f"The merge commit `{merge_oid}` has no red check. A later re-run can look "
                           f"green while the head that was merged (`{head}`) was not.")
        else:
            counter = "GitHub did not report a merge commit for this pull request."
        text = (f"{marker}\n\n**Merged over a red head** (issue #1386). {red}\n\n{counter}")
        print(f"[auto-merge] #{num}: {red}")
        if dry:
            print(f"[auto-merge] would comment the merged-over-red alert on #{num}")
            posted += 1
            continue
        _gh(gh, ["pr", "comment", str(num), "--repo", repo, "--body", text])
        posted += 1
    print(f"[auto-merge] merged-over-red: {posted} alert(s)")
    return 0


def stacked_merged(gh: str, repo: str, limit: int = 20, dry: bool = False) -> int:
    """Report the PRs merged into a non-`main` base (issue #963), expected to be zero.

    A hand merge into a stacked base is visually indistinguishable from an ordinary merge afterwards
    (only the run history shows zero checks), so this scheduled report makes it detectable: it lists the
    merged PRs whose `baseRefName != "main"` and, for each, names the author, the head sha and the count
    of check-runs that ran at that head. After the merger refuses non-`main` bases, any row here is a
    hand merge that landed anyway — the number a reviewer wants to see stay at 0.
    """
    out = _gh(gh, ["pr", "list", "--repo", repo, "--state", "merged", "--limit", str(limit),
                   "--json", "number,baseRefName,author,headRefOid"])
    prs = json.loads(out or "[]")
    stacked = [p for p in prs if (p.get("baseRefName") or "").strip() != DEFAULT_BASE]
    for pr in stacked:
        number = int(pr["number"])
        base = (pr.get("baseRefName") or "").strip() or "?"
        who = ((pr.get("author") or {}).get("login") or "unknown")
        head = (pr.get("headRefOid") or "").strip()
        checks = _check_runs(gh, repo, head) if head else []
        count = len(checks) if isinstance(checks, list) else -1
        print(f"[auto-merge] PR #{number}: merged into `{base}` (not `{DEFAULT_BASE}`) by `{who}`, "
              f"head {head[:12]}, {count} check-run(s) at that head — issue #963")
    print(f"[auto-merge] stacked-merged: {len(stacked)} PR(s) merged into a non-`{DEFAULT_BASE}` base "
          f"in the last {limit} (expected 0)")
    return 0


def explain(gh: str, repo: str, pr: int, head_sha: str = "") -> int:
    """The same decision, printed for a human. Writes nothing."""
    state = pr_state(gh, repo, pr)
    fields = ("state", "isDraft", "mergeable", "mergeStateStatus", "reviewDecision", "headRefOid",
              "headRepository", "baseRefName")
    print(f"[auto-merge] PR #{pr}: " + json.dumps({k: state.get(k) for k in fields}))
    print(f"[auto-merge] author: {((state.get('author') or {}).get('login') or 'unknown')}")
    current_head = (state.get("headRefOid") or "").strip().lower()
    verdict = bot_verdict.verdict_for_head(state.get("comments") or [], current_head)
    print(f"[auto-merge] bot verdict at this head: "
          f"{json.dumps(verdict) if verdict else 'none'}")
    judged = head_sha or (state.get("headRefOid") or "")
    red = failing_checks(gh, repo, judged)
    if red:
        print(f"[auto-merge] verdict: defers to a human — {red}")
        return 0
    not_green = no_concluded_green(gh, repo, judged)
    if not_green:
        print(f"[auto-merge] verdict: defers to a human — {not_green}")
        return 0
    reason = decide(state, head_sha, repo_owner=repo.split("/")[0])
    if reason is None:
        via = " on the bot verdict at this head (--admin: the review cannot be self-approved)" \
            if review_blocked(state) else ""
        print(f"[auto-merge] verdict: would merge PR #{pr}{via}"
              f"{' (fork head: branch kept)' if not _same_repo(state, repo) else ''}")
        return 0
    if review_blocked(state):
        print(f"[auto-merge] verdict: would approve with the owner PAT, then merge — IF the approving "
              f"account differs from the author and the author is one of {', '.join(ALLOWED_AUTHORS)} "
              f"(the job checks both at run time)")
        print(f"[auto-merge] note: {reason}")
        return 0
    print(f"[auto-merge] verdict: defers to a human — {reason}")
    return 0


def _require_token() -> None:
    """A run that cannot merge must never look like one that chose not to (issue #493).

    A `pull_request` run from a fork receives no repository secrets: `secrets.BUMP_TOKEN` was the empty
    string, so this job reported `success` while merging nothing (#481). Fail loudly instead.
    """
    import os

    token = (os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or "").strip()
    if not token:
        print("[auto-merge] no token: GH_TOKEN and GITHUB_TOKEN are both empty — this run cannot merge, and "
              "must not report that it decided not to (issue #493)", file=sys.stderr)
        raise SystemExit(2)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="auto_merge", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("auto-merge", help="merge the PR when this run is green and the PR is CLEAN")
    m.add_argument("--repo", required=True)
    m.add_argument("--pr", type=int, required=True)
    m.add_argument("--head-sha", default="", help="the head commit this run validated")
    m.add_argument("--gh", default="gh")
    m.add_argument("--dry", action="store_true", help="print the decision, merge nothing")
    m.add_argument("--approve-when-review-required", action="store_true",
                   help="approve a green, review-blocked PR with the other allowed identity, then merge")
    m.add_argument("--actor", default="",
                   help="who triggered the CI run; authorises a bot-authored PR (owner, write collaborator, or the bot)")
    m.add_argument("--closure-step", action="store_true",
                   help="the CI lane: exit on the merge decision alone and write `landed=` to "
                        "$GITHUB_OUTPUT so the closure read runs as its own step (issue #5024)")
    m.add_argument("--trigger-green", action="store_true",
                   help="this sweep was triggered by a run that CONCLUDED GREEN at this head "
                        "(auto-merge.yml's merge job gate); a red row posted by the verdict lane's "
                        "own workflow file is then a stale artifact, not a block (issue #2991)")
    e = sub.add_parser("explain", help="print the merge verdict for a PR; writes nothing")
    e.add_argument("--repo", required=True)
    e.add_argument("--pr", type=int, required=True)
    e.add_argument("--head-sha", default="")
    e.add_argument("--gh", default="gh")
    c = sub.add_parser("red-check", help="exit 1 when the PR head has a red check; merges nothing")
    c.add_argument("--repo", required=True)
    c.add_argument("--pr", type=int, required=True)
    c.add_argument("--gh", default="gh")
    a = sub.add_parser("alert-merged-red",
                       help="comment once on a merged PR whose head pipeline was red; merges nothing")
    a.add_argument("--repo", required=True)
    a.add_argument("--limit", type=int, default=20)
    a.add_argument("--gh", default="gh")
    a.add_argument("--dry", action="store_true")
    s = sub.add_parser("stacked-merged",
                       help="report the PRs merged into a non-main base (author, head sha, check count)")
    s.add_argument("--repo", required=True)
    s.add_argument("--limit", type=int, default=20)
    s.add_argument("--gh", default="gh")
    s.add_argument("--dry", action="store_true")
    r = sub.add_parser("recheck", help="re-evaluate deferred PRs and any concluded-green head no sweep decided")
    r.add_argument("--repo", required=True)
    r.add_argument("--max-prs", type=int, default=MAX_RECHECK_PRS)
    r.add_argument("--gh", default="gh")
    r.add_argument("--dry", action="store_true")
    r.add_argument("--record", type=int, default=None,
                   help="post the sweep's own record comment on this issue (issue #2652)")

    args = p.parse_args(argv)
    _require_token()
    if args.cmd == "red-check":
        state = pr_state(args.gh, args.repo, args.pr)
        sha = (state.get("headRefOid") or "").strip()
        red = failing_checks(args.gh, args.repo, sha)
        if red:
            print(f"[auto-merge] PR #{args.pr}: {red}", file=sys.stderr)
            return 1
        print(f"[auto-merge] PR #{args.pr}: no red check on {sha[:8]}")
        return 0
    if args.cmd == "alert-merged-red":
        return alert_merged_red(args.gh, args.repo, args.limit, args.dry)
    if args.cmd == "stacked-merged":
        return stacked_merged(args.gh, args.repo, args.limit, args.dry)
    if args.cmd == "recheck":
        return recheck(args.gh, args.repo, args.max_prs, args.dry, args.record)
    if args.cmd == "explain":
        return explain(args.gh, args.repo, args.pr, args.head_sha)
    return run(args.gh, args.repo, args.pr, args.head_sha, args.dry,
               args.approve_when_review_required, args.actor, trigger_green=args.trigger_green,
               closure_step=args.closure_step)


if __name__ == "__main__":
    raise SystemExit(main())
