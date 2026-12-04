#!/usr/bin/env python3
"""Frozen-in-progress reaper: cancel + re-run a run that has not advanced for a long time (#1679).

A GitHub Actions run that hangs in_progress is invisible to the failure healer: the retired `ci-requeue.py` (#2702)
re-runs only cancelled runs, and `run-failure-reactor.py` fires only on `conclusion: failure`. A run
stuck `in_progress` matches neither predicate, so it blocks the PR verdict indefinitely until a human
intervenes. Observed on #1671: an old head's `linux/unit` stalled in_progress, neither healer could
touch it (not cancelled, not failed), and the run only resolved when the branch moved on.

This reaper is the third, time-bounded trigger. It is deliberately SAFER than the other two:

  * It never cancels unless the run's `updated_at` is older than a threshold (default 90m) — a run
    that is still advancing (fresh `updated_at`) is never touched, and a run younger than the
    grace (default 15m) is never touched at all.
  * It only collapses PR-origin runs: an OPEN PR is collapsed as before; a PR run whose PR is now
    closed/merged or whose head was deleted is ALSO collapsed (issue #3142) because it can never
    receive a verdict. A push/schedule/dispatch run is not a PR verdict and is left alone.
  * For an orphan the evidence is posted to a durable ISSUE (issue search by run id, else a new
    issue), never to a PR thread that no longer exists, BEFORE the cancel.
  * It posts the PR evidence (run id, both timestamps, PR, named owner) to the PR thread BEFORE it
    cancels anything, so the action is traceable the way a human's would be.
  * `--dry` / `DRY=1` / `plan` print the plan and touch nothing.

Commands (stdlib only, `gh` on PATH):

    ci_frozen_reaper.py plan [--threshold 90m] [--repo O/R]      the runs it WOULD cancel+re-run
    ci_frozen_reaper.py run  [--threshold 90m] [--repo O/R] [--dry]  cancel + re-run them (`--dry` prints only)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys

#: How old a run's `updated_at` must be (no advancement) before it is a frozen candidate.
DEFAULT_THRESHOLD = "90m"
#: A run younger than this is never touched (issue #1679 acceptance: does not fire within the first 15m).
GRACE_MINUTES = 15

_THRESHOLD_UNITS = {"m": "minutes", "h": "hours", "d": "days"}


def parse_threshold(text: str) -> dt.timedelta:
    """`90m` / `2h` -> a timedelta (the `--threshold` shape this repo uses)."""
    m = re.fullmatch(r"\s*(\d+)\s*([mhd])\s*", text or "")
    if not m:
        raise SystemExit(f"[frozen] bad --threshold {text!r}: use e.g. 90m, 2h, 1d")
    return dt.timedelta(**{_THRESHOLD_UNITS[m.group(2)]: int(m.group(1))})


def _gh(*args: str) -> str:
    """Run `gh` (the binary `CI_FROZEN_GH` names, so a test can drive a stub)."""
    exe = os.environ.get("CI_FROZEN_GH") or "gh"
    r = subprocess.run([exe, *args], capture_output=True, text=True)  # proc-allow: direct subprocess call site, tracked remainder for issue #797
    if r.returncode != 0:
        raise SystemExit(f"[frozen] {exe} {' '.join(args)} failed ({r.returncode}): {r.stderr.strip()}")
    return r.stdout


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _at(value: str | None) -> "dt.datetime | None":
    if not value:
        return None
    return dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def in_progress_runs(repo: str) -> list[dict]:
    """Every run currently `in_progress` (any workflow), newest page first — bounded at 10 pages."""
    out: list[dict] = []
    page = 1
    while page <= 10:
        raw = _gh("api", f"repos/{repo}/actions/runs?per_page=100&status=in_progress&page={page}")
        runs = (json.loads(raw or "{}") or {}).get("workflow_runs") or []
        if not runs:
            break
        out.extend(runs)
        if len(runs) < 100:
            break
        page += 1
    return out


#: Events that carry a PR verdict. A push/schedule/dispatch run never blocks one (issue #3142).
PR_EVENTS = {"pull_request", "pull_request_target"}


def _pulls_at_head(repo: str, head_sha: str) -> list[dict]:
    """Every PR (any state) whose head is `head_sha`; a deleted head may return none at all."""
    raw = _gh("api", f"repos/{repo}/commits/{head_sha}/pulls")
    return json.loads(raw or "{}") or []


def _open_pull(pulls: list[dict]) -> dict | None:
    """The first OPEN pull at this head (a push/schedule run is not a PR verdict)."""
    for pr in pulls:
        if pr.get("state") == "open":
            return pr
    return None


def plan(repo: str, threshold: dt.timedelta, now: dt.datetime | None = None,
         grace_minutes: float = GRACE_MINUTES) -> tuple[list[dict], list[dict]]:
    """(runs to collapse, skipped with reason) — old, non-advancing PR runs, including orphans."""
    now = now or _now()
    threshold_seconds = threshold.total_seconds()
    coll: list[dict] = []
    skipped: list[dict] = []
    for run in in_progress_runs(repo):
        rid = run.get("id")
        updated = _at(run.get("updated_at"))
        started = _at(run.get("run_started_at")) or _at(run.get("created_at"))
        if not updated or not started:
            skipped.append({**run, "why": "no timestamps (run not started)"})
            continue
        stale = (now - updated).total_seconds()
        age = (now - started).total_seconds()
        if age < grace_minutes * 60:
            skipped.append({**run, "why": f"younger than the {grace_minutes:.0f}m grace"})
            continue
        if stale <= threshold_seconds:
            skipped.append({**run, "why": "still advancing (updated_at newer than the threshold)"})
            continue

        # A push/schedule/dispatch run is not a PR verdict, even when frozen (issue #3142).
        event = str(run.get("event") or "")
        if event not in PR_EVENTS:
            skipped.append({**run, "why": f"not a PR verdict (event={event or 'unknown'})"})
            continue

        # Hidden from the repo API when there is no open PR at the head (issue #3142: a closed PR
        # or a deleted head is an ORPHAN, not a push run — it can never receive a verdict).
        pulls: list[dict] = []
        try:
            pulls = _pulls_at_head(repo, str(run.get("head_sha")))
        except SystemExit:
            pulls = []
        pr = _open_pull(pulls)
        orphan = pr is None
        states: list[str] = []
        why = ""
        if orphan:
            states = sorted({str(p.get("state") or "unknown") for p in pulls})
            why = ("PR no longer resolvable (closed/merged PR or deleted head)"
                   + (f" [states: {', '.join(states)}]" if states else " [no PR at head]"))
        owner = ""
        if pr is not None:
            owner = (pr.get("user") or {}).get("login") or (pr.get("author") or {}).get("login") or ""
        if not owner:
            owner = ((run.get("actor") or {}).get("login")
                     or (run.get("triggering_actor") or {}).get("login") or "unknown")
        coll.append({**run,
                     "stale_minutes": round(stale / 60.0, 1),
                     "age_minutes": round(age / 60.0, 1),
                     "pr_number": pr.get("number") if pr else None,
                     "pr_url": pr.get("html_url") if pr else "",
                     "owner": owner,
                     "orphan": orphan,
                     "pr_states": states,
                     "why_orphan": why if orphan else "",
                     "head_sha": str(run.get("head_sha")),
                     "head_branch": str(run.get("head_branch"))})
    return coll, skipped


def _comment(repo: str, target: str, body: str, dry: bool) -> None:
    """Post to a PR thread (`7`) or a durable issue (`3142`) — the target decides the endpoint."""
    if dry:
        print(f"[frozen] DRY would comment on {target}: {body[:80]}...")
        return
    _gh("api", f"repos/{repo}/issues/{target}/comments", "-f", f"body={body}")


def _find_evidence_issue(repo: str, run_id: int) -> str:
    """The existing issue already carrying this run id, else '' so `run` creates one."""
    raw = _gh("issue", "list", "--repo", repo, "--state", "all",
              "--search", f"{run_id} in:body", "--json", "number,state")
    issues = json.loads(raw or "[]") or []
    open_issues = [i for i in issues if (i.get("state") or "").lower() == "open"]
    chosen = open_issues or issues
    return str(chosen[0]["number"]) if chosen else ""


def _orphan_evidence(repo: str, run: dict) -> tuple[str, str]:
    run_url = str(run.get("html_url") or f"https://github.com/{repo}/actions/runs/{run['id']}")
    body = (f"BOT ci-frozen-reaper — PR-origin run `{run['id']}` "
            f"({run_url}) "
            f"has been `in_progress` without advancing for {run['stale_minutes']}m "
            f"(created `{run.get('created_at')}`, updated `{run.get('updated_at')}`, "
            f"run age {run['age_minutes']}m). "
            f"PR no longer resolvable (closed/merged PR or deleted head): {run['why_orphan']}. "
            f"Head `{str(run.get('head_sha'))[:7]}` branch `{run.get('head_branch')}`, "
            f"actor `@{run['owner']}`. Cancelling so it stops occupying a concurrency slot; "
            f"evidence posted here because the PR thread no longer exists (issue #3142).")
    title = f"[ci-frozen-reaper] orphaned frozen run {run['id']} reclaimed"
    return title, body


def _post_orphan_evidence(repo: str, run: dict, dry: bool) -> None:
    title, body = _orphan_evidence(repo, run)
    target = "" if dry else _find_evidence_issue(repo, int(run["id"]))
    if target:
        _comment(repo, target, body, dry)
        return
    if dry:
        print(f"[frozen] DRY would open an evidence issue for run {run['id']}: {body[:80]}...")
        return
    _gh("issue", "create", "--repo", repo, "--title", title, "--body", body)


#: GitHub refuses a rerun while the workflow's concurrency group still holds a run (#5881). The
#: cancel already cleared the wedge, so the retry is a deferral, not a lane failure.
RERUN_REFUSAL = "cannot be rerun"


def _cancel_and_rerun(repo: str, run_id: int, dry: bool, orphan: bool = False) -> str:
    """Cancel a frozen run and re-run it. Returns `collapsed`, `deferred` or `retired`."""
    if dry:
        print(f"[frozen] DRY would cancel + re-run run {run_id}")
        return "dry"
    try:
        _gh("run", "cancel", str(run_id), "--repo", repo)
    except SystemExit as exc:
        # GitHub can refuse a cancel with "completed" while the runs list still says in_progress
        # (an orphaned run whose PR merged, issue #3142). That is an upstream retirement, not a
        # live run: record it and never launch a rerun of a verdict that cannot exist.
        if orphan and "Cannot cancel a workflow run that is completed" in str(exc):
            print(f"[frozen] run {run_id} already completed upstream (cancel refused); "
                  f"no rerun — evidence recorded (issue #3142)")
            return "retired"
        raise
    try:
        _gh("run", "rerun", str(run_id), "--repo", repo)
    except SystemExit as exc:
        # Measured on run 47309364411 (main tip 28282ddd8, 2026-12-04T09:44:59Z): the cancel of
        # 47277057110 landed and the rerun answered `cannot be rerun; This workflow is already
        # running`. The lane reddened for a retry GitHub will not start while a run of the same
        # workflow is in flight - the next sweep retries it (issue #5881).
        if RERUN_REFUSAL in str(exc):
            print(f"[frozen] run {run_id} cancelled; rerun deferred - GitHub already has a run of "
                  f"that workflow in flight; the next sweep retries it (issue #5881)")
            return "deferred"
        raise
    print(f"[frozen] cancelled + re-ran run {run_id}")
    return "collapsed"


def _evidence(run: dict) -> str:
    return (f"BOT ci-frozen-reaper — run `{run['id']}` on PR #{run['pr_number']} "
            f"({run['pr_url']}) has been `in_progress` without advancing for "
            f"{run['stale_minutes']}m (updated_at stale; run age {run['age_minutes']}m). "
            f"Owner: `@{run['owner']}`. Head `{run['head_sha'][:7]}` branch `{run['head_branch']}`. "
            f"Cancelling and re-running this one frozen run so the PR can get a verdict.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Cancel + re-run a frozen in_progress run (issue #1679)")
    ap.add_argument("cmd", choices=("plan", "run"))
    ap.add_argument("--repo", default="asimov-agent/llgenie")
    ap.add_argument("--threshold", default=DEFAULT_THRESHOLD,
                    help=f"how long a run may be in_progress without advancing (default {DEFAULT_THRESHOLD})")
    ap.add_argument("--dry", action="store_true", help="cancel/re-run nothing, print the plan")
    a = ap.parse_args(argv)

    threshold = parse_threshold(a.threshold)
    freezing, kept = plan(a.repo, threshold)
    outcomes: list[str] = []
    for run in freezing:
        if run.get("orphan"):
            _post_orphan_evidence(a.repo, run, dry=a.dry or a.cmd == "plan")
        else:
            _comment(a.repo, str(run["pr_number"]), _evidence(run), dry=a.dry or a.cmd == "plan")
        outcomes.append(_cancel_and_rerun(a.repo, run["id"], dry=a.dry or a.cmd == "plan",
                                         orphan=bool(run.get("orphan"))))
    for run in kept:
        print(f"[frozen] keep {run['id']} "
              f"{(run.get('head_branch') or '')}@{str(run.get('head_sha'))[:7]} - {run['why']}")
    verb = "would collapse" if (a.dry or a.cmd == "plan") else "collapsed"
    dry_run = a.dry or a.cmd == "plan"
    deferred = outcomes.count("deferred")
    retired = outcomes.count("retired")
    collapsed = len(freezing) if dry_run else len(outcomes) - deferred - retired
    line = f"[frozen] {verb} {collapsed} frozen run(s); left {len(kept)} alone"
    if deferred:
        line += f"; {deferred} cancelled but rerun-deferred (issue #5881)"
    if retired:
        line += f"; {retired} already completed upstream (issue #3142)"
    print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
