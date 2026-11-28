#!/usr/bin/env python3
"""Refuse a push onto a branch whose PR is already MERGED or CLOSED (issue #3146).

PR #3145 merged at 2026-11-28T20:51:02Z (`b9e757144`). Two minutes later the implementer lane
pushed `ba8b795d` onto the deleted head branch `agent/issue-3087-verification-only`. The push
recreated the branch and red'd main's post-hoc `check-orphan-commits` guard (run 46188533150,
guard job 141114656824). `--force-with-lease` guards a remote TIP, not a PR's state: after a
squash merge the tip check cannot tell a dead vehicle from a live one.

This guard is the missing push-time decision: it re-reads the LIVE PR list whose head is the branch
about to be pushed and refuses a merged/closed head BEFORE the ref is sent. A failed or malformed
API read refuses too — silence must never look like "no PR, safe to push".

Run by hand via `make check-push-target BRANCH=<branch>`, and by `.githooks/pre-push` on every
`refs/heads/*` ref. The stub `--gh` seam exists so the hermetic tests drive this real code with a
fake API (no mock of the decision itself).
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Sequence

from proc import run_ok  # host-lane seam: every subprocess in scripts/ goes through proc.py


def classify(rows: Sequence[dict[str, Any]], branch: str) -> dict[str, Any]:
    """Pick the newest PR whose head branch is `branch`; return its push verdict.

    A list that never contains the branch is an ordinary new branch. A CLOSED PR is a dead
    vehicle whether or not it was merged: neither may be pushed to again.
    """
    candidates = [row for row in rows
                  if isinstance(row, dict) and (row.get("head") or {}).get("ref") == branch]
    if not candidates:
        return {"verdict": "allow", "reason": f"branch {branch!r} has no PR"}
    newest = max(candidates, key=lambda row: int(row.get("number") or 0))
    head = (newest.get("head") or {}).get("sha") or ""
    state = str(newest.get("state") or "").upper()
    merged = bool(newest.get("merged_at"))
    if state in ("CLOSED", "MERGED") and (merged or state == "MERGED"):
        verdict = "merged"
    elif state == "CLOSED":
        verdict = "closed"
    else:
        verdict = "open"
    return {
        "verdict": verdict,
        "reason": f"newest PR #{newest.get('number')} is {verdict}",
        "number": newest.get("number"),
        "state": state,
        "head": head,
        "when": newest.get("merged_at") or newest.get("closed_at") or "unknown",
        "branch": newest.get("head", {}).get("ref", branch),
    }


def refusal(decision: dict[str, Any]) -> str:
    """One line naming the dead vehicle, its head and the remedy (no invented verdict)."""
    if decision.get("verdict") == "merged":
        what = (f"merged PR #{decision['number']} (head {decision['head']}, "
                f"merged {decision['when']})")
    else:
        what = (f"closed PR #{decision['number']} (head {decision['head']}, "
                f"closed {decision['when']})")
    return (f"[push-guard] REFUSED: branch {decision['branch']!r} is the head of {what}; "
            f"cut a NEW branch and PR instead — pushing a dead vehicle recreates an orphan "
            f"(issue #3146)")


def read_pulls(repo: str, branch: str, gh: str) -> list[dict[str, Any]]:
    """One live API read; raise on any non-zero exit or malformed answer."""
    owner = repo.split("/", 1)[0] if "/" in repo else repo
    query = f"repos/{repo}/pulls?state=all&head={owner}:{branch}&per_page=100"
    proc = run_ok([gh, "api", query], timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(f"gh api {query} exited {proc.returncode}: "
                           f"{(proc.stderr or proc.stdout or 'no output').strip()}")
    try:
        rows = json.loads(proc.stdout)
    except (ValueError, TypeError) as exc:
        raise RuntimeError(f"gh api {query} did not answer JSON: {exc}") from exc
    if not isinstance(rows, list):
        raise RuntimeError(f"gh api {query} answered {type(rows).__name__}, expected a list")
    return rows


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Refuse a push onto a branch whose PR is already merged or closed")
    parser.add_argument("--branch", required=True, help="the local branch being pushed")
    parser.add_argument("--repo", default="asimov-agent/llgenie")
    parser.add_argument("--gh", default="gh", help="gh binary (a local stub in tests)")
    args = parser.parse_args(argv)
    try:
        rows = read_pulls(args.repo, args.branch, args.gh)
    except (OSError, RuntimeError) as exc:
        print(f"[push-guard] REFUSED: cannot read live PR state for branch {args.branch!r}: "
              f"{exc}; refusing the push (issue #3146)", file=sys.stderr)
        return 1
    decision = classify(rows, args.branch)
    if decision["verdict"] in ("merged", "closed"):
        print(refusal(decision), file=sys.stderr)
        return 2
    print(f"[push-guard] OK: {decision['verdict']} — {decision['reason']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
