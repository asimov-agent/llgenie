"""The issue-implementer's deterministic dispatcher (issue #248).

Scope: there is no bot that **implements an issue** — a red PR gets repaired
(#222), open PRs get kept rebased (#246), the container is specified (#238) —
but the first PR is still written by hand. This is the unit-testable core: pick
exactly ONE issue, at most 3 per UTC day, one at a time, each left as a
draft-free reviewable PR that is **never merged**. The LLM step (Hermes reading
`issue.md` + AGENTS.md and implementing) is `make implement-issue` in the
workflow; this dispatcher only decides *what* to implement and opens the PR.

The bot reads the issue **and its whole comment thread** before deciding, because the
thread is where an issue is usually specified: a body that says "add --foo" with a fifth
comment that says "only for CPU builds" is a different issue. It then decides ONE of:

  implement   actionable as written       -> branch, gates, reviewable PR (never merged)
  refine      real ambiguity left         -> ONE comment with an implementable restatement,
                                             the `agent:refined` label, no PR that run
  close       no longer makes sense       -> comment the reason WITH cited evidence, close it
  hold        an OPEN PR implements it    -> the issue STAYS open: one comment naming the PR, the
                                             run's claim released, queue labels off; the PR's own
                                             closing reference closes the issue `completed` at merge

Closing requires evidence: a close whose verdict carries no `EVIDENCE:` block is refused
loudly, because "hard" or "vague" is `refine`, and superseded / duplicate / merged-and-done /
not-a-code-change is what closing is for — a lane close ends `state_reason: not planned`, while
an issue closed by its merged PR's closing reference ends `completed`. A close whose evidence
cites an OPEN pull request that claims the issue is converted to `hold`: the #2048 defect was a
close verdict filing implemented work `not planned` while PR #2863 was mid-flight. An issue
labelled `agent:closed` or
`agent:closed` is never picked again, so neither verdict can loop.

A close QUEUES what it cites (issue #521). The picker only lists `agent:implement` /
`agent:ready`, and the canonical issue a duplicate points at is usually filed without either —
so retiring the copy used to leave the real work queued nowhere: #400 was closed as a duplicate
of the unlabelled #254, and two days later #440 was closed as a duplicate of the unlabelled
#399, with the defect never once implemented. Every open, agent-label-free issue a close verdict
cites now gets `agent:implement`, so the next run implements the canonical issue instead of
closing the next copy.

Commands (stdlib only, no LLM):
  count                  PRs the bot already opened today (the cap numerator)
  dispatch [--dry]       cap -> pick one issue -> claim -> write issue.md (body + thread) + branch
  apply-verdict FILE     act on the agent's TRIAGE verdict (implement|refine|close|hold)
  changed                did the implement step change the tree? (run inputs excluded; tree, not rc)
  open-pr                open a draft-free PR linking the issue (never merges)

The GitHub API is reached ONLY through a `gh` on PATH (or `--gh`): every test
asserts the exact argv the product builds by pointing this at a fake `gh`, the
same shape `tests/test_engine_skill_gap.py` uses for its spawn.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import bot_claims  # the shared claim protocol (scripts/bot_claims.py)
import bot_preflight  # the ONE AGENTS:/BASE: stamp authority (issues #792/#845/#2050)
import check_pr_closing  # the ONE closing-reference grammar (issue #2869: the hold guard reads an OPEN PR's claims through the same seam the closing gate reds)
import git_identity  # the ONE source of the commit identity + the PR body's Author line (issue #840)
from proc import bounded_env  # the ONE subprocess seam (#797); bounds inherited env (#3166)

# How the cap recognises the bot's OWN PRs (issue #409). The author alone is not it:
# `make issue-bot-open-pr` runs `gh` with the owner PAT, so the PR is authored by the PAT's
# account (`asimov-agent`), never `github-actions[bot]` — counting by that login read 0 on a
# day the bot opened 7 PRs, so the 3-per-day cap never tripped. The dispatcher's branch shape
# (`agent/issue-<n>-<slug>`) is what it actually creates, so that is the primary signal; the
# author is still counted when it happens to be the bot's.
BOT_AUTHOR = "github-actions[bot]"
BOT_BRANCH_PREFIX = "agent/issue-"

#: How many PRs `gh pr list` may return before the count can be wrong (a day never reaches this).
PR_LIST_LIMIT = 200
MAX_PER_DAY = 3
SLUG_LEN = 40


#: The files the bot itself writes into the working tree it inspects. They are run inputs, never a
#: change: an earlier revision shipped `triage.md` (`TRIAGE: implement`) as the "implementation" of an
#: issue because `git add -A` staged it (issue #427), and reading the tree must not repeat that
#: (issue #428).
RUN_INPUTS = ("issue.md", "triage.md", "refine-in.md", "refine.md", "comment.md")


def changed(root: str = ".", git: str = "git") -> bool:
    """Whether the working tree carries a change that is not one of the bot's own run inputs.

    The TREE is the evidence, not the process: Hermes exits 0 even when what it reports was written
    outside this checkout (a deleted container worktree did exactly that, run 39513850754). A `git`
    that cannot read the tree is a loud SystemExit — an unreadable tree must never look like a run
    that changed something, or like a green one.
    """
    r = subprocess.run([git, "-C", root, "status", "--porcelain", "--untracked-files=all"],  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
                       capture_output=True, text=True, env=bounded_env())
    if r.returncode != 0:
        # Exit 2, the same contract `scripts/require_env.py` uses: an unreadable tree is a plumbing
        # failure, not a verdict about the implementation.
        print(f"[issue-implementer] {git} status failed ({r.returncode}) in {root}: {r.stderr.strip()}",
              file=sys.stderr)
        raise SystemExit(2)
    for line in r.stdout.splitlines():
        if not line.strip():
            continue
        path = line[3:].strip()
        if " -> " in path:  # a rename lists both sides; the destination is what changed
            path = path.split(" -> ", 1)[1]
        if path.strip('"') in RUN_INPUTS:
            continue
        return True
    return False




def _gh(gh: str, args: list[str], token: "str | None" = None) -> str:
    """Run `gh` with the token that can perform THIS write (issue #430).

    One token for both writes is the defect: `secrets.BUMP_TOKEN` opens a PR but carries no Issues
    write, so the claim comment failed AFTER the PR already existed (run 39513850754). The caller
    passes `GH_TOKEN` for a comment and `PR_TOKEN` for `pr create`; `None` inherits the leg's own env.
    """
    r = subprocess.run([gh, *args], capture_output=True, text=True, env=bounded_env(token))  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
    if r.returncode != 0:
        raise SystemExit(f"[issue-implementer] {gh} {' '.join(args)} failed ({r.returncode}): {r.stderr.strip()}")
    return r.stdout


#: The token that opens the PR. The PAT when the leg supplies one (so CI runs on the PR), else the
#: job's own token — never the other way round, which is what shipped a PR no bot had claimed.
def pr_token() -> "str | None":
    return os.environ.get("PR_TOKEN") or None


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def count(gh: str, repo: str, bot: str, today: str | None = None) -> int:
    """PRs the bot already opened in the current UTC day — the cap numerator, from GitHub.

    A PR counts when it was created today AND it is the bot's: its head branch carries the
    dispatcher's `agent/issue-` prefix, or its author is `bot`. The prefix is the signal that
    works — the bot's PRs are opened with the owner PAT, so their author is the PAT's account
    (`asimov-agent`), and counting by `github-actions[bot]` returned 0 every day (issue #409).
    A human's PR is never counted, whatever its author.
    """
    d = today or _today()
    out = _gh(gh, ["pr", "list", "--repo", repo, "--state", "all", "--limit", str(PR_LIST_LIMIT),
                   "--json", "headRefName,author,createdAt"])
    n = 0
    for pr in json.loads(out or "[]") or []:
        if str(pr.get("createdAt") or "")[:10] != d:
            continue
        branch = str(pr.get("headRefName") or "")
        author = str((pr.get("author") or {}).get("login") or "")
        if branch.startswith(BOT_BRANCH_PREFIX) or author == bot:
            n += 1
    return n


def _slug(title: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return s[:SLUG_LEN].rstrip("-") or "issue"


#: The verdicts. `hold` (issue #2869) is for an issue an OPEN pull request already implements:
#: the PR's own closing reference closes the issue `completed` at merge, so the lane must not
#: close it — a close verdict filing implemented work `not planned` over an open implementing PR
#: is the #2048 defect.
VERDICTS = ("implement", "refine", "close", "hold")
#: An issue carrying either label has already been decided this way and is never picked again.
#: Only a CLOSE is a decision (issue #522). `agent:refined` is a marker that a restatement exists: a
#: refined issue is *more* implementable than before, so it must stay in the picker's queue. While it was
#: in this tuple, every issue the hourly refiner touched became permanently invisible to the implementer.
DECIDED_LABELS = ("agent:closed",)
#: The label that records "a restatement exists" — never a decision, never a block.
REFINED_LABEL = "agent:refined"
#: The labels that put an issue in front of the picker (`dispatch()`), in priority order.
QUEUE_LABELS = ("agent:implement", "agent:ready")
#: An issue reference in a verdict's prose: `#399`. The lookup decides whether it is an issue at all
#: (a PR number, a typo or a deleted issue answers nothing and is skipped with a line).
ISSUE_REF = re.compile(r"(?<![\w/])#(\d+)\b")

#: The instruction block inside issue.md. The verdict format is machine-read by
#: `apply-verdict`, so the agent is told the exact lines to emit rather than asked for prose.
DECISION_BLOCK = """## Decide first, then act

Read the issue text AND every comment above (oldest first). The thread is the issue's real
specification: a comment that narrows, reverses or answers the body wins over the body. Then
choose exactly ONE verdict and put it in `triage.md` at the repo root, in this shape:

    TRIAGE: implement

    TRIAGE: refine
    REFINED:
    <a restatement that is implementable: acceptance criteria explicit, the open question named>
    REASON: <one line: what is still undecided>

    TRIAGE: close
    EVIDENCE: <what you checked — a MERGED PR/commit that already does it, the issue that
              supersedes or duplicates it, or why this is not a change this repo can make>
    REASON: <one line>

    TRIAGE: hold
    EVIDENCE: <the OPEN pull request that already implements this issue: its number and where its
              title/body names this issue (its closing reference, `Issue: #<n>`, or `(#<n>)` in
              the title)>
    REASON: <one line>

Rules for the verdict:

- `implement` — the body plus thread are actionable now. Then implement exactly the acceptance
  criteria they agree on; do not widen the scope.
- `refine` — a real decision is still open or the acceptance criteria are missing, so any
  implementation would be a guess. Post nothing yourself: write the `REFINED:` block and stop.
  Do NOT open a PR on a refine.
- `close` — the issue no longer makes sense: superseded, a duplicate, implemented by MERGED work
  whose PR already closed it, or not a code change this repo can make. `EVIDENCE:` is REQUIRED and
  must name what you checked; a close without it is refused. Never close because an issue is hard,
  large or vague — that is `refine`, or a human's call.
- `hold` — an OPEN pull request already implements this issue and names it (its closing reference,
  `Issue: #<n>`, or `(#<n>)` in its title). That PR — not this verdict — closes the issue
  `completed` when it merges; closing the issue before then buries implemented work under
  `not planned` (issue #2869). Name the open PR in `EVIDENCE:` and stop: the host leaves the issue
  open and abandons this run's claim.
"""


def render_issue_md(detail: dict, comments: list[dict]) -> str:
    """The agent's input: the issue, its thread in order, and the decision instruction."""
    lines = [f"# {detail.get('title') or ''}", ""]
    meta = [f"state: {detail.get('state') or '?'}"]
    author = (detail.get("author") or {}).get("login")
    if author:
        meta.append(f"opened by: {author}")
    labels = [l.get("name") for l in (detail.get("labels") or []) if l.get("name")]
    if labels:
        meta.append("labels: " + ", ".join(labels))
    lines += [" · ".join(meta), "", "## Issue body", "", (detail.get("body") or "").rstrip(), ""]
    lines += [f"## Comments (oldest first, {len(comments)})", ""]
    if not comments:
        lines += ["_No comments: the body is the whole specification._", ""]
    for c in comments:
        who = (c.get("author") or {}).get("login") or "?"
        when = c.get("createdAt") or ""
        lines += [f"### {who} · {when}", "", (c.get("body") or "").rstrip(), ""]
    lines += [DECISION_BLOCK]
    return "\n".join(lines)


def _issue_list(gh: str, repo: str, label: str) -> list[dict]:
    out = _gh(gh, ["issue", "list", "--repo", repo, "--state", "open", "--label", label,
                   "--limit", "100", "--json", "number,title,createdAt,labels"])
    return json.loads(out or "[]")


def _thread(gh: str, repo: str, num: int) -> dict:
    """The issue WITH its comments: the thread is the specification, not just the body.

    `--json ...comments` already returns the thread; `gh` rejects `--comments` together with
    `--json` ("specify only one of --comments or --json"), which is what broke every dispatch
    until this was fixed. Ask for the comments through `--json` only.
    """
    out = _gh(gh, ["issue", "view", str(num), "--repo", repo,
                   "--json", "number,title,body,state,author,labels,comments"])
    return json.loads(out or "{}")


def _remote_lane_branches(gh: str, repo: str, num: int) -> list[str]:
    """Remote branches carrying this issue's branch shape `agent/issue-<n>` / `agent/issue-<n>-…`.

    Issue #2671: lanes push `agent/issue-<number>-<slug>` branches (AGENTS.md's own shape), and a
    bot pick that collides with one burns a ~40-minute implement leg dying at
    `git push ... [rejected] (fetch first)` — measured on #744, 3 known-bad dispatches in 48h.

    `gh api repos/<repo>/git/refs/heads/<prefix>` answers an exact ref, an ARRAY of refs under a
    prefix, or 404. Absence is a legitimate answer here, so the probe swallows `_gh`'s
    SystemExit: a probe that cannot answer must never abort a pick (fail-open).
    """
    try:
        out = _gh(gh, ["api", f"repos/{repo}/git/refs/heads/{BOT_BRANCH_PREFIX}{num}"])
    except SystemExit:
        return []
    try:
        data = json.loads(out or "[]")
    except json.JSONDecodeError:
        return []
    items = data if isinstance(data, list) else [data]
    exact, prefixed = f"{BOT_BRANCH_PREFIX}{num}", f"{BOT_BRANCH_PREFIX}{num}-"
    return [name for name in (str(i.get("ref") or "").removeprefix("refs/heads/")
                              for i in items if isinstance(i, dict))
            if name == exact or name.startswith(prefixed)]


#: #3303: the fleet announces work in a comment shaped
#: `BOT <lane> · working on #<n> · branch <ref>`. That IS a vehicle even before the branch is
#: pushed — measured on #3302 at run 46259434168: llgenie-security claimed
#: `branch agent/issue-3302-scanner-pin-test` at 11:55Z while no remote ref existed yet.
# The #1615 report-header guard scans emitted literals: a single regex literal carrying the
# `BOT … · working on #… · branch …` signal must state all six fields or it reds ci-unit. We are
# READING a claim, not emitting one, so assemble the grammar from field fragments (the same
# interpolated-constant shape check_report_header.py::CONTRACT uses for a rule statement).
_BOT_MARK = "BOT"
_HEADER_SEP = "·"
_WORKING_FIELD = "working on #"
_BRANCH_FIELD = "branch "
FLEET_CLAIM_RE = re.compile(
    rf"{_BOT_MARK}\s+\S+\s+{_HEADER_SEP}\s+{_WORKING_FIELD}(?P<issue>\d+)\s+"
    rf"{_HEADER_SEP}\s+{_BRANCH_FIELD}(?P<branch>[^\s·|]+)")
NO_VEHICLE_REFS = ("none", "no-branch", "-", "")


def cap_state(n: int, today: str) -> dict:
    """The cap as an inspectable, BOUNDED record (issue #3303).

    `matched` is the raw number of PRs whose branch/author matched the UTC day (22 in run
    46259434168); `reported` is clamped to the limit, so a cap of 3 is never printed as 22/3.
    The cap VALUE is unchanged — only the reporting is made explicit and bounded.
    """
    return {"limit": MAX_PER_DAY, "matched": n, "reported": min(n, MAX_PER_DAY),
            "window": "utc-day", "date": today}


def cap_line(state: dict) -> str:
    """One machine-readable line naming every term of the cap measurement."""
    return ("cap-state=limit={limit} matched={matched} reported={reported} "
            "window={window} date={date}").format(**state)


def _fresh_fleet_claim(comments: list[dict] | None, num: int) -> str | None:
    """The branch a live fleet claim on THIS issue announced, or None.

    A stale claim is not a vehicle: one whose `createdAt` is older than the shared claim TTL
    (#292) is ignored, so a run that died days ago cannot park an issue forever. A comment with
    no date is accepted — that is the shape of the test fake and of older hand-written claims.
    """
    now = datetime.now(timezone.utc)
    for comment in comments or []:
        if not isinstance(comment, dict):
            continue
        match = FLEET_CLAIM_RE.search(str(comment.get("body") or ""))
        if not match or int(match.group("issue")) != num:
            continue
        branch = match.group("branch").strip()
        if branch.lower() in NO_VEHICLE_REFS:
            continue
        at = str(comment.get("createdAt") or "")
        if at:
            try:
                stamp = datetime.fromisoformat(at.replace("Z", "+00:00"))
                if stamp.tzinfo is None:
                    stamp = stamp.replace(tzinfo=timezone.utc)
                if (now - stamp) > bot_claims.CLAIM_TTL:
                    continue
            except ValueError:
                pass
        return branch
    return None


def live_vehicle(gh: str, repo: str, num: int,
                 comments: list[dict] | None = None) -> str:
    """One-line reason a forced issue ALREADY has a vehicle, or '' when it has none.

    Three signals, all read before the cap can refuse the dispatch (#3303): a pushed lane
    branch (#2671), a live `bot-claim:` implementer marker (#292), or a recent fleet claim.
    """
    hits = _remote_lane_branches(gh, repo, num)
    if hits:
        return f"branch={hits[0]}"
    claim = _fresh_fleet_claim(comments, num)
    if claim:
        return f"claim-branch={claim}"
    why = bot_claims.occupied(
        comments, bot_claims.IMPLEMENTER,
        is_live=lambda rid: bot_claims.run_is_live(rid, lambda args: _gh(gh, args)))
    return f"claim={why}" if why else ""


def _pick(cands: list[dict]) -> dict | None:
    """The oldest candidate that has not already been decided (closed) — a refined one is still open work."""
    for issue in sorted(cands, key=lambda i: i.get("createdAt") or ""):
        names = [l.get("name") for l in (issue.get("labels") or []) if l.get("name")]
        if any(n in DECIDED_LABELS for n in names):
            continue
        return issue
    return None


def _pick_free(gh: str, repo: str, cands: list[dict],
               skips: "list[int] | None" = None) -> dict | None:
    """The oldest candidate nobody else is on.

    A bot that is going to refine or implement an issue says so ON THE ISSUE, and any recent
    comment that has not been concluded by a `done` comment means someone is on it - so this run
    skips THAT issue and takes the next one in the list (scripts/bot_claims.py). The implementer's
    own `pr-open` marker counts too, so an implemented issue is never implemented twice.

    Issue #2671 adds the branch half of the same rule: an open issue whose `agent/issue-<n>…`
    branch already exists on the remote belongs to the lane that pushed it. The skip is NAMED
    (`branch-exists`, with the branch), and the skipped number lands in `skips` so the caller can
    say why a pick came back empty.
    """
    for issue in sorted(cands, key=lambda i: i.get("createdAt") or ""):
        names = [l.get("name") for l in (issue.get("labels") or []) if l.get("name")]
        if any(n in DECIDED_LABELS for n in names):
            continue
        num = issue["number"]
        comments = (_thread(gh, repo, num) or {}).get("comments")
        why = bot_claims.occupied(comments, bot_claims.IMPLEMENTER,
                                  is_live=lambda rid: bot_claims.run_is_live(rid, lambda args: _gh(gh, args)))
        if why:
            print(f"[issue-implementer] #{num} is {why}: skipping it and taking the next one")
            continue
        gone = bot_claims.released(comments, bot_claims.IMPLEMENTER,
                                   is_live=lambda rid: bot_claims.run_is_live(rid, lambda args: _gh(gh, args)))
        if gone:
            print(f"[issue-implementer] #{num}: {gone}")
        hits = _remote_lane_branches(gh, repo, num)
        if hits:
            print(f"[issue-implementer] #{num} already carries the lane branch {hits[0]} on the "
                  f"remote (branch-exists): skipping it and taking the next one")
            if skips is not None:
                skips.append(num)
            continue
        return issue
    return None


#: The title `engine_skill_gap.issue_title()` gives a tracking issue for a registry engine llgenie
#: does not ship (#229). The engine name is captured, because picking that issue means WRITING the
#: skill — and the image is generated from it, so a blank page is the one thing the run cannot afford.
ENGINE_ISSUE_RE = re.compile(
    r"^engine: (?P<engine>.+) has no llgenie skill \(unskilled registry engine from the weekly sync\)$")


def engine_scaffold_line(title: str, out_dir: Path | None = None) -> str:
    """For an engine-skill tracking issue: write the skill file, return the line issue.md carries.

    A plain implementation issue gets `""` back and nothing is written. This is deterministic on
    purpose — the agent is told the file exists and what is still empty, instead of being asked to
    remember the required front-matter key set (`engine_skills.REQUIRED_KEYS`) from source.
    """
    m = ENGINE_ISSUE_RE.match((title or "").strip())
    if not m:
        return ""
    engine = m.group("engine")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import engine_skill_scaffold as scaf
    try:
        r = scaf.scaffold(engine, out=out_dir or Path(os.environ.get("LLGENIE_SCAFFOLD_DIR")
                                                      or scaf.SKILLS_DIR))
    except SystemExit as e:
        return (f"SCAFFOLD: `{engine}` could not be scaffolded — {e}\n\n"
                f"Run `make engine-skill-scaffold ENGINE=\"{engine}\"` once `data/models.json` names it, "
                "or record the dated decision in `data/unsupported-engines.json`.")
    if r["written"]:
        return (f"SCAFFOLD: `make engine-skill-scaffold ENGINE=\"{engine}\"` wrote `{r['path']}` "
                f"(backends {', '.join(r['backends'])}). Every key it could not prove is EMPTY — fill "
                "them from the pinned upstream repo, never from memory, then run "
                f"`make generate-engine-params ENGINE={r['id']}`.")
    return (f"SCAFFOLD: `{r['path']}` already exists ({r['reason']}) — keep it and fill what is empty "
            f"rather than rewriting it; `make generate-engine-params ENGINE={r['id']}` is the next step.")


def dispatch(gh: str, repo: str, bot: str, dry: bool = False, today: str | None = None,
             out_path: Path = Path("issue.md"), force_issue: int | None = None) -> dict:
    """Pick ONE issue, claim it, and emit the branch + issue.md.

    The 3/day cap applies to automatic picking and is reported as a BOUNDED, inspectable
    `cap-state=` line (issue #3303). A forced issue with a LIVE vehicle is skipped — one
    `skip-reason=live-vehicle` line, `action=skipped-forced`, exit 0 — even at the cap. A
    forced issue whose vehicle is GENUINELY ABSENT still exits nonzero with a machine-readable
    `refusal-reason=cap` line, so #3116's loud-fail rule survives.
    """
    d = today or _today()
    n = count(gh, repo, bot, d)
    state = cap_state(n, d)
    print(cap_line(state))
    detail: dict = _thread(gh, repo, force_issue) if force_issue is not None else {}
    if force_issue is not None:
        # #3303: read the live vehicle BEFORE the cap. #3302 had a live security-lane claim
        # (branch agent/issue-3302-scanner-pin-test) and no pushed ref at run 46259434168;
        # treating that as "no vehicle" red main and hid the real state.
        vehicle = live_vehicle(gh, repo, force_issue, (detail or {}).get("comments"))
        if vehicle:
            print(f"skip-reason=live-vehicle issue={force_issue} vehicle={vehicle} "
                  f"cap={state['reported']}/{MAX_PER_DAY} matched={n}")
            return {"action": "skipped-forced", "count": n, "issue": None,
                    "reason": "live-vehicle", "vehicle": vehicle,
                    "skipped": [force_issue], "cap": state}
        if n >= MAX_PER_DAY:
            bounded = state["reported"]
            msg = (f"forced issue #{force_issue} was NOT dispatched: the daily cap is reached "
                   f"({bounded}/{MAX_PER_DAY}); an explicit owner dispatch must not be silently dropped "
                   f"| refusal-reason=cap issue={force_issue} cap={bounded}/{MAX_PER_DAY} "
                   f"matched={n} window={state['window']}")
            print(f"::error::{msg}")
            raise SystemExit(msg)
    elif n >= MAX_PER_DAY:
        print(f"[issue-implementer] cap reached: {state['reported']}/{MAX_PER_DAY} today, "
              f"next issue tomorrow (matched={n} in {state['window']}; see cap-state above)")
        return {"action": "cap", "count": n, "issue": None, "cap": state}

    if force_issue is not None:
        # A workflow_dispatch pins dispatch to the explicit issue (owner-only path).
        # The thread was read above, before the cap, so the live-vehicle decision could see it.
        # `gh issue view --json state` returns the CLI's own enum: "OPEN" / "CLOSED", uppercase.
        # Comparing against a lowercase literal refused every real issue ("is 'OPEN', not open"),
        # so the check is case-insensitive — and the fixtures below use the REAL values.
        if (detail.get("state") or "").strip().lower() != "open":
            print(f"[issue-implementer] forced issue #{force_issue} is '{detail.get('state')}', not open")
            return {"action": "none", "count": n, "issue": None}
        # Issue #3121: a `blocked` issue is not dispatchable even by an owner force. Refuse it
        # BEFORE the claim/branch is written, and name the signal in the workflow's `action=` line
        # so the run reports `action=blocked` instead of spending a cap slot on a no-op.
        labels = detail.get("labels") or []
        names = {(lab.get("name") or "").strip().lower() for lab in labels if isinstance(lab, dict)}
        if "blocked" in names:
            msg = (f"forced issue #{force_issue} carries the `blocked` label: refusing dispatch "
                   "before claiming it (issue #3121)")
            print(f"[issue-implementer] {msg}")
            return {"action": "blocked", "count": n, "issue": None, "reason": "blocked-label"}
        # Issue #2671/#3303: an already-pushed lane branch is a live vehicle. `live_vehicle()`
        # checks this first, so reaching here means only that the ref appeared between the two
        # reads — still refuse the duplicate, with the SAME machine-readable skip verdict.
        hits = _remote_lane_branches(gh, repo, force_issue)
        if hits:
            print(f"skip-reason=live-vehicle issue={force_issue} vehicle=branch={hits[0]} "
                  f"cap={state['reported']}/{MAX_PER_DAY} matched={n}")
            return {"action": "skipped-forced", "count": n, "issue": None,
                    "reason": "live-vehicle", "vehicle": f"branch={hits[0]}",
                    "skipped": [force_issue], "cap": state}
        title = detail["title"]
        num = detail["number"]
    else:
        # Labeled `agent:implement` first (oldest label first); else the oldest `agent:ready`.
        # Issue #2671: the skips list carries issues excluded because their lane branch exists,
        # so an empty pick can name the reason instead of pretending the queue was empty.
        skips: list[int] = []
        issue = _pick_free(gh, repo, _issue_list(gh, repo, "agent:implement"), skips)
        if issue is None:
            issue = _pick_free(gh, repo, _issue_list(gh, repo, "agent:ready"), skips)
        if issue is None:
            if skips:
                print(f"[issue-implementer] every remaining candidate already carries an "
                      f"agent/issue-<n> lane branch on the remote (branch-exists): "
                      f"{', '.join('#' + str(s) for s in skips)} — nothing to dispatch")
                return {"action": "none", "count": n, "issue": None,
                        "reason": "branch-exists", "skipped": skips}
            print("[issue-implementer] no issue labelled agent:implement or agent:ready left "
                  "(closed issues carry agent:closed and are skipped; a refined one is still queued)")
            return {"action": "none", "count": n, "issue": None}
        num = issue["number"]
        title = issue["title"]
        detail = _thread(gh, repo, num)

    branch = f"agent/issue-{num}-{_slug(title)}"
    comments = list(detail.get("comments") or [])
    # An engine-skill tracking issue is a WRITE-this-file issue: the scaffold runs HERE (deterministic,
    # before the agent starts) and issue.md names the file it wrote and what is still empty. A dry run
    # writes nothing, the same as the claim comment below.
    scaffold = "" if dry else engine_scaffold_line(detail.get("title") or title)
    text = render_issue_md(detail | {"title": detail.get("title") or title}, comments)
    out_path.write_text(text + (f"\n\n## Scaffold\n\n{scaffold}\n" if scaffold else ""))
    print(f"[issue-implementer] issue.md: body + {len(comments)} comment(s) + the decision block")
    if scaffold:
        print(f"[issue-implementer] {scaffold.splitlines()[0]}")

    if not dry:
        _gh(gh, ["issue", "comment", str(num), "--repo", repo, "--body",
                 bot_claims.claim_comment(bot_claims.IMPLEMENTER, "implement",
                                          datetime.now(timezone.utc),
                                          run_id=os.environ.get("GITHUB_RUN_ID"))
                 + f"\n\nbranch `{branch}`; one issue per run, at most {MAX_PER_DAY}/day, "
                   "PR left for review (never merged)."])

    print(f"[issue-implementer] picked #{num}: {title} -> {branch} (daily count {n}/{MAX_PER_DAY})")
    return {"action": "dispatch", "count": n, "issue": num, "title": title, "branch": branch}


#: The four labelled parts every bot PR body carries (AGENTS.md: the issue, the fix, the benefit, the
#: technical extension). The bot builds the body from the run's OWN material — the agent writes
#: `pr-body.md` as part of the implementation — because a fixed string is exactly what made the empty
#: PR #424 look like a description (issue #429).
PR_BODY_FILE = "pr-body.md"
PR_PARTS = ("Issue:", "Fix:", "Benefit:", "Technical:")


def pr_title(title: str, num: int) -> str:
    """The PR subject: the issue's own typed Conventional Commit, else a typed prefix. Never a fixed
    string like `issue-bot implementation` (issue #429)."""
    subject = (title or "").strip() or f"implement #{num}"
    if not re.match(r"^[a-z]+(\([\w./-]+\))?!?: ", subject):
        subject = f"feat: {subject}"
    return f"{subject} (#{num})"


def body_problems(text: str) -> list[str]:
    """What a PR body is missing, as lines a bot can print (empty when the body is usable).

    The four parts are the contract the PR body and the issue body share (issue #745), and an empty
    part is exactly as useless as a missing one — measured on the #759 leg, whose `Technical:` line
    carried nothing and killed the run at the LAST step, after the whole gate suite had passed
    (issue #770). Naming the part is what lets the implement leg fix it where it can still act.
    """
    problems = []
    for part in PR_PARTS:
        m = re.search(rf"(?m)^{re.escape(part)}[ \t]*(.*)$", text or "")
        if not m:
            problems.append(f"`{part}` is missing")
        elif not m.group(1).strip():
            problems.append(f"`{part}` states nothing")
    return problems


def render_pr_body(text: str, num: int, diffstat: str, record: dict) -> str:
    """Validate the agent's PR body and compose it with the commit's own file list, stamped.

    Refuses — loudly, naming what is missing — rather than opening a PR whose description says nothing.

    `record` is the rulebook measurement (`bot_preflight.rulebook`) the `AGENTS:`/`BASE:` pair is written
    from, and it is REQUIRED: a bot PR opened without that pair is redded by `make check-pr-agents-line`
    before any substantive CI runs, which is the defect #2050 names. The body's stamp is therefore
    written by the seam that opens the PR — never by the agent remembering `make bot-preflight`.
    """
    problems = body_problems(text)
    if problems:
        raise SystemExit(f"[issue-implementer] {PR_BODY_FILE} cannot become a PR body: "
                         + "; ".join(problems))
    if f"#{num}" not in text:
        raise SystemExit(f"[issue-implementer] {PR_BODY_FILE} must name the issue it implements "
                         f"(`#{num}`) in its `Issue:` part")
    stat = diffstat.strip() or "(the pushed commit's file list is unavailable)"
    # The author a reviewer sees, before the diff (issue #840): the identity the bot commits as, from
    # the ONE seam that sets it — so a mismatch is visible without `gh api`.
    body = (f"{git_identity.pr_author_line()}\n\n{text.strip()}\n\nFiles changed:\n\n"
            f"```\n{stat}\n```\n\ncloses #{num}\n")
    # The stamp LAST, flush-left, through the gate's own authority (issue #2050).
    return bot_preflight.stamp_body(body, record)


def diffstat(git: str = "git") -> str:
    """The files the pushed commit touched — read from git, never from the agent's prose."""
    r = subprocess.run([git, "show", "--stat", "--format=", "HEAD"], capture_output=True, text=True, env=bounded_env())  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
    return r.stdout if r.returncode == 0 else ""


def open_pr(gh: str, repo: str, num: int, branch: str, title: str, body_file: str = PR_BODY_FILE,
            dry: bool = False, git: str = "git", record: dict | None = None) -> str:
    """Open a draft-free PR linking the issue, built from the run's material. Never merges.

    The body is stamped here, at OPEN (issue #2050): `record` is the rulebook measurement, resolved
    from `origin/main` (then the checkout's own `main`) when the caller does not supply one. A
    checkout where neither resolves is REFUSED — opening an unstamped bot PR is what redded five of
    them at once, so "cannot measure" fails the leg instead of shipping a body no gate accepts.
    """
    if not title:
        title = str(_thread(gh, repo, num).get("title") or "")
    pr_title_text = pr_title(title, num)
    path = Path(body_file)
    if not path.exists():
        raise SystemExit(f"[issue-implementer] {path} is missing: the implement step must write the "
                         f"PR body ({', '.join(PR_PARTS)}) at the repo root; refusing to open a PR "
                         f"whose description says nothing (issue #429)")
    if record is None:
        try:
            record = bot_preflight.resolve_record(Path.cwd(), bot_preflight.BASE,
                                                  ("origin/HEAD", "main"))
        except bot_preflight.PreflightError as exc:
            raise SystemExit(f"[issue-implementer] refusing to open a PR without its "
                             f"`AGENTS:`/`BASE:` stamp (issue #2050): {exc}")
    body = render_pr_body(path.read_text(), num, diffstat(git), record)
    if dry:
        print(f"[issue-implementer] would open {pr_title_text} from {branch} -> main")
        print(body)
        return ""
    # The comment runs BEFORE the PR, with the issues-scoped token: a denied write then costs a
    # comment attempt, not a PR nobody has claimed, and it is the failure the log names.
    _gh(gh, ["issue", "comment", str(num), "--repo", repo, "--body",
             f"Opening the PR for `{branch}`; this bot never merges."],
        token=os.environ.get("GH_TOKEN"))
    out = _gh(gh, ["pr", "create", "--repo", repo, "--base", "main", "--head", branch,
                   "--title", pr_title_text, "--body", body],
              token=pr_token())
    url = out.strip().splitlines()[-1] if out.strip() else ""
    print(f"[issue-implementer] opened {url}")
    # `done` with the kind `pr-open`: implemented, NOT yet approved. It keeps occupying the issue -
    # nobody should start a second implementation while this PR is in review - and the marker is
    # what tells every other bot that.
    _gh(gh, ["issue", "comment", str(num), "--repo", repo, "--body",
             bot_claims.done_comment(bot_claims.IMPLEMENTER, datetime.now(timezone.utc), "pr-open")
             + f"\n\nImplemented on `{branch}`" + (f": {url}" if url else "") +
               ". Awaiting review; this bot never merges."],
        token=os.environ.get("GH_TOKEN"))
    return url


def parse_verdict(text: str) -> dict:
    """The agent's machine-readable verdict: TRIAGE plus optional REFINED/EVIDENCE/REASON."""
    m = re.search(r"(?m)^\s*TRIAGE:\s*(\w+)\s*$", text or "")
    if not m:
        raise SystemExit("[issue-implementer] no `TRIAGE:` verdict in the agent's output; "
                         "expected `TRIAGE: implement|refine|close|hold`")
    verdict = m.group(1).lower()
    if verdict not in VERDICTS:
        raise SystemExit(f"[issue-implementer] unknown verdict {verdict!r}; expected one of "
                         f"{' | '.join(VERDICTS)}")

    def block(name: str) -> str:
        b = re.search(rf"(?ms)^\s*{name}:\s*(.*?)(?=^\s*[A-Z][A-Z_]+:\s|\Z)", text)
        return b.group(1).strip() if b else ""

    return {"verdict": verdict, "refined": block("REFINED"), "evidence": block("EVIDENCE"),
            "reason": block("REASON").splitlines()[0].strip() if block("REASON") else ""}


def cited_issues(text: str, own: int = 0) -> list[int]:
    """Every distinct `#<n>` a verdict cites, in order, never the issue being decided."""
    seen: list[int] = []
    for raw in ISSUE_REF.findall(text or ""):
        ref = int(raw)
        if ref == own or ref in seen:
            continue
        seen.append(ref)
    return seen


def _issue_meta(gh: str, repo: str, ref: int) -> dict | None:
    """`state` and `labels` for one cited reference, or None when it is not a readable issue.

    A verdict may cite a PR number, a typo, or a deleted issue; `gh issue view` answers non-zero for
    those, and that is "not an issue to queue" — never a crash after the close already happened.
    """
    r = subprocess.run([gh, "issue", "view", str(ref), "--repo", repo, "--json", "state,labels"],  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
                       capture_output=True, text=True, env=bounded_env())
    if r.returncode != 0:
        return None
    return json.loads(r.stdout or "{}")


def _pull_meta(gh: str, repo: str, ref: int) -> dict | None:
    """`state`, `title` and `body` for one cited reference when it IS a pull request, else None.

    `gh api repos/<repo>/pulls/<ref>` answers a number only when it is a PR — an issue, a typo or a
    deleted number answers non-zero, which is "not an implementing PR", never a crash.
    """
    r = subprocess.run([gh, "api", f"repos/{repo}/pulls/{ref}"], capture_output=True, text=True, env=bounded_env())  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout or "{}")
    except json.JSONDecodeError:
        return None


def open_implementing_pr(gh: str, repo: str, num: int, refs: list[int]) -> int | None:
    """The first cited number that is an OPEN pull request claiming THIS issue (issue #2869).

    The claim is `scripts/check_pr_closing.py`'s OWN readings — `closing_references` (keyword
    adjacent to `#<num>`, INCLUDING a negated `does not close #<num>` — GitHub ignores the denial
    and would close on merge; issue #3315), `issue_line_claims` (`Issue: #<num>`) and
    `subject_claims` (a title ending `(#<num>)`) — so the lane and the closing gate cannot
    disagree about what an OPEN PR claims. A verdict that cites such a PR describes work that is
    landing, so `apply_verdict` turns that close into a hold instead of closing the issue. A cited
    number that is not a pull request (an issue, a typo) fails its lookup and is skipped; a closed
    PR does not qualify either — the PR path already covers merged work.
    """
    for ref in refs:
        pull = _pull_meta(gh, repo, ref)
        if pull is None or not isinstance(pull, dict) \
                or (pull.get("state") or "").strip().lower() != "open":
            continue
        title = pull.get("title") or ""
        text = f"{title}\n{pull.get('body') or ''}"
        claimed = {int(n) for n in check_pr_closing.closing_references(text)}
        claimed |= {int(n) for n in check_pr_closing.issue_line_claims(text)}
        claimed |= {int(n) for n in check_pr_closing.subject_claims(title)}
        if num in claimed:
            return ref
    return None


def queue_canonical(gh: str, repo: str, refs: list[int], dry: bool = False) -> list[int]:
    """Put the canonical issue(s) a close verdict cites in front of the picker (issue #521).

    Without this a duplicate close retires the COPY while the canonical issue stays unlabelled, so
    the picker never lists it and the defect is never implemented: #400 pointed at #254, #440 pointed
    at #399, and neither canonical issue carried an agent label. An issue already decided
    (`agent:closed`) or already queued is left exactly as it is.
    """
    queued: list[int] = []
    for ref in refs:
        meta = _issue_meta(gh, repo, ref)
        if meta is None:
            print(f"[issue-implementer] #{ref}: not a readable issue (a PR, a typo, or gone) — not queued")
            continue
        state = (meta.get("state") or "").strip().lower()
        names = [l.get("name") for l in (meta.get("labels") or []) if l.get("name")]
        if state != "open":
            print(f"[issue-implementer] #{ref}: {state or 'unknown'} — not queued")
            continue
        decided = [n for n in names if n in DECIDED_LABELS]
        if decided:
            print(f"[issue-implementer] #{ref}: already decided ({', '.join(decided)}) — not queued")
            continue
        if any(n in QUEUE_LABELS for n in names):
            print(f"[issue-implementer] #{ref}: already queued")
            continue
        if dry:
            print(f"[issue-implementer] would queue #{ref} as the canonical issue")
        else:
            _gh(gh, ["issue", "edit", str(ref), "--repo", repo, "--add-label", "agent:implement"])
            print(f"[issue-implementer] queued #{ref} as the canonical issue (agent:implement)")
        queued.append(ref)
    return queued


def apply_hold(gh: str, repo: str, num: int, v: dict, pr_ref: int, dry: bool) -> dict:
    """Leave the issue OPEN and abandon the run's claim (issue #2869).

    An OPEN pull request already claims this issue with its own closing reference; that PR — not
    this verdict — is what closes the issue, with `completed`, when it merges. The lane closes
    nothing and labels nothing decided: it comments once naming the PR, posts its `bot-done`
    release marker so the claim does not sit until TTL, and takes the queue labels off so the
    picker cannot re-pick work a PR is already landing.
    """
    body = (f"Held open. Pull request #{pr_ref} already implements this issue and is OPEN; its own "
            f"closing reference closes #{num} with `completed` when it merges. Closing it here "
            "would file implemented work under `state_reason: not planned` (issue #2869).\n\n"
            f"**Evidence**\n\n{v['evidence']}\n\n"
            + bot_claims.done_comment(bot_claims.IMPLEMENTER, datetime.now(timezone.utc),
                                      f"held-open-#{pr_ref}")
            + "\n")
    if dry:
        print(f"[issue-implementer] would hold #{num} open naming PR #{pr_ref} (comment + claim "
              "released + queue labels removed); no close, no agent:closed")
        return v
    _gh(gh, ["issue", "comment", str(num), "--repo", repo, "--body", body])
    _gh(gh, ["issue", "edit", str(num), "--repo", repo,
             "--remove-label", "agent:implement", "--remove-label", "agent:ready"])
    print(f"[issue-implementer] held #{num} open: PR #{pr_ref} implements it; claim released, "
          "queue labels removed — the PR's own closing reference closes the issue at merge")
    return v


def apply_verdict(gh: str, repo: str, num: int, text: str, dry: bool = False) -> dict:
    """Act on the verdict: nothing (implement), one comment + label (refine), comment + close +
    label (close), or leave-open + claim release (hold). A close/hold without EVIDENCE is refused:
    that rule is the whole point. A close citing an OPEN implementing PR becomes a hold (#2869)."""
    v = parse_verdict(text)
    if v["verdict"] == "implement":
        print(f"[issue-implementer] verdict: implement #{num} — the existing path runs")
        return v

    if v["verdict"] == "refine":
        if not v["refined"]:
            raise SystemExit("[issue-implementer] verdict refine carries no `REFINED:` block; "
                             "a refine must restate the issue, not just say it is unclear")
        body = ("**Refined specification** (issue-implementer, from the whole thread)\n\n"
                f"{v['refined']}\n")
        if v["reason"]:
            body += f"\n**Still open:** {v['reason']}\n"
        # The restatement must leave the issue QUEUEABLE (issue #522). This is checked BEFORE the comment:
        # a second refine of the same issue would repeat the comment and park nothing, so it is refused.
        meta = json.loads(_gh(gh, ["issue", "view", str(num), "--repo", repo, "--json", "labels"]) or "{}")
        names = [l.get("name") for l in (meta.get("labels") or []) if l.get("name")]
        if REFINED_LABEL in names:
            raise SystemExit(f"[issue-implementer] #{num} already carries {REFINED_LABEL} — a second "
                             "refine would repeat the comment; only a close or a new issue is a next step")
        if dry:
            print(f"[issue-implementer] would refine #{num} (comment + agent:refined" +
                  ("" if any(n in QUEUE_LABELS for n in names) else " + agent:ready") + ", no PR)")
            return v
        _gh(gh, ["issue", "comment", str(num), "--repo", repo, "--body", body])
        # `agent:refined` records that a refine happened; a queue label puts the improved specification
        # in front of the next run, so the restatement is never a one-way door (issue #522).
        _gh(gh, ["issue", "edit", str(num), "--repo", repo, "--add-label", REFINED_LABEL])
        if not any(n in QUEUE_LABELS for n in names):
            _gh(gh, ["issue", "edit", str(num), "--repo", repo, "--add-label", "agent:ready"])
            print(f"[issue-implementer] refined #{num}: comment + {REFINED_LABEL} + agent:ready (queued), no PR")
        else:
            print(f"[issue-implementer] refined #{num}: comment + {REFINED_LABEL}, already queued, no PR")
        return v

    # close / hold: evidence or nothing
    if not v["evidence"]:
        raise SystemExit("[issue-implementer] refusing a close/hold without an `EVIDENCE:` block — "
                         "'hard', 'large' or 'vague' is a refine; superseded / duplicate / "
                         "merged-and-done / not-a-code-change is what closing is for, and an OPEN "
                         "implementing PR is what holding is for (issue #2869)")
    refs = cited_issues(f"{v['reason']}\n{v['evidence']}", own=num)
    open_pr = open_implementing_pr(gh, repo, num, refs)
    if open_pr:
        if v["verdict"] == "close":
            print(f"[issue-implementer] the close verdict for #{num} cites OPEN PR #{open_pr}, "
                  "which claims this issue with its own closing reference — closing here would "
                  "file implemented work as `not planned`; the verdict holds instead (issue #2869)")
        return apply_hold(gh, repo, num, v, open_pr, dry)
    if v["verdict"] == "hold":
        raise SystemExit("[issue-implementer] verdict hold cites no OPEN pull request that claims "
                         "this issue: `EVIDENCE:` must name the open PR (its closing reference, "
                         "`Issue: #<n>`, or `(#<n>)` title)")
    body = f"Closing this issue. {v['reason'] or ''}".rstrip() + f"\n\n**Evidence**\n\n{v['evidence']}\n"
    # What the verdict cites is the canonical work item; queue it so closing the copy cannot orphan it.
    if dry:
        print(f"[issue-implementer] would close #{num} (comment + close + agent:closed)")
        queue_canonical(gh, repo, refs, dry=True)
        return v
    _gh(gh, ["issue", "comment", str(num), "--repo", repo, "--body", body])
    _gh(gh, ["issue", "close", str(num), "--repo", repo, "--reason", "not planned"])
    _gh(gh, ["issue", "edit", str(num), "--repo", repo,
             "--add-label", "agent:closed", "--remove-label", "agent:implement"])
    print(f"[issue-implementer] closed #{num} with cited evidence; labelled agent:closed")
    queue_canonical(gh, repo, refs)
    return v


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="issue_implementer")
    sub = p.add_subparsers(dest="cmd")

    c = sub.add_parser("count")
    c.add_argument("--gh", default="gh")
    c.add_argument("--repo", required=True)
    c.add_argument("--bot", default=BOT_AUTHOR)
    c.add_argument("--today", default=None)

    d = sub.add_parser("dispatch")
    d.add_argument("--gh", default="gh")
    d.add_argument("--repo", required=True)
    d.add_argument("--bot", default=BOT_AUTHOR)
    d.add_argument("--today", default=None)
    d.add_argument("--dry", action="store_true")
    d.add_argument("--out", default="issue.md")
    d.add_argument("--force-issue", type=int, default=None)

    a = sub.add_parser("apply-verdict")
    a.add_argument("verdict_file")
    a.add_argument("--gh", default="gh")
    a.add_argument("--repo", required=True)
    a.add_argument("--issue", type=int, required=True)
    a.add_argument("--dry", action="store_true")

    ch = sub.add_parser("changed")
    ch.add_argument("--root", default=".")
    ch.add_argument("--git", default="git")

    o = sub.add_parser("open-pr")
    o.add_argument("--gh", default="gh")
    o.add_argument("--repo", required=True)
    o.add_argument("--issue", type=int, required=True)
    o.add_argument("--branch", required=True)
    o.add_argument("--title", default="", help="the issue title (fetched when empty)")
    o.add_argument("--body-file", default=PR_BODY_FILE,
                   help="the agent's four-part PR body (default pr-body.md)")
    o.add_argument("--dry", action="store_true")

    cb = sub.add_parser("check-body")
    cb.add_argument("--body-file", default=PR_BODY_FILE,
                    help="the four-part PR body to validate (default pr-body.md)")
    cb.add_argument("--issue", type=int, default=None,
                    help="when given, the body must also name `#<issue>`")

    args = p.parse_args(argv)
    if args.cmd == "count":
        print(count(args.gh, args.repo, args.bot, args.today))
    elif args.cmd == "dispatch":
        res = dispatch(args.gh, args.repo, args.bot, args.dry, args.today,
                       Path(args.out), force_issue=args.force_issue)
        # Machine-readable lines the workflow parses after the human log line.
        print(f"action={res.get('action')}")
        # Issue #2671: a `none` pick that was empty because lane branches cover every candidate
        # says so (`reason=branch-exists`); the workflow maps any `action=none` to dispatch=false.
        if res.get("reason"):
            print(f"reason={res['reason']}")
        if res.get("issue"):
            print(f"issue={res['issue']}")
            print(f"branch={res['branch']}")
    elif args.cmd == "apply-verdict":
        text = Path(args.verdict_file).read_text() if Path(args.verdict_file).exists() else ""
        v = apply_verdict(args.gh, args.repo, args.issue, text, args.dry)
        print(f"verdict={v['verdict']}")
    elif args.cmd == "changed":
        print(f"changed={'true' if changed(args.root, args.git) else 'false'}")
    elif args.cmd == "open-pr":
        url = open_pr(args.gh, args.repo, args.issue, args.branch, args.title,
                      args.body_file, args.dry)
        print(f"pr_url={url}")
    elif args.cmd == "check-body":
        path = Path(args.body_file)
        if not path.exists():
            raise SystemExit(f"[issue-implementer] {path} does not exist: the implementation leg must "
                             f"write it (Issue:/Fix:/Benefit:/Technical:, one line each at minimum)")
        problems = body_problems(path.read_text())
        if args.issue is not None and f"#{args.issue}" not in path.read_text():
            problems.append(f"it must name the issue it implements (`#{args.issue}`) in its `Issue:` part")
        if problems:
            raise SystemExit(f"[issue-implementer] {path} cannot become a PR body: " + "; ".join(problems))
        print(f"[issue-implementer] {path} carries all four parts and names its issue")
    else:
        p.error("need a command: count | dispatch | apply-verdict | changed | open-pr | check-body")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
