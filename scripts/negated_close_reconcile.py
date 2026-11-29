#!/usr/bin/env python3
"""Reopen issues auto-closed by a PR that DENIED closing them (issue #3315).

GitHub's close-on-merge parser ignores negation. PR #3312's body said
`It does not close #3295, #3268 or #3175; those stay OPEN with the implement queue owning their
fixes.` and its merge commit `a708c909` closed #3295 and #3268 while leaving #3175 OPEN. The PR-time
gate (`check_pr_closing.check_negated_closes`) now makes that shape RED; this read is the repair for
issues already closed that way.

For each CLOSED security issue, find a `closed` event whose preceding `referenced` commit belongs to
a MERGED PR whose body has a close keyword under an explicit negation naming that issue. Reopen the
issue with a comment naming the PR, the merge SHA and the close time — UNLESS an independent scan
or a later MERGED PR that affirmatively closes the issue proves closure. Scan-evidence acceptance
issues stay owned by `security_issues.py` / #1693 and are skipped, so the two classes never fight.

This script never edits a PR and never touches an OPEN issue. `--dry` prints the intended actions
without writing to GitHub.

Commands:
    negated_close_reconcile.py reconcile --repo <owner/repo> [--gh gh] [--dry]
                                         [--run-url <url>] [--sha <sha>]
Usage:
    make security-issues-reconcile SLUG=<owner/repo> RUN_URL=<url> SHA=<sha>
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from typing import Callable

from check_pr_closing import closing_references, negated_close_references
from proc import run_ok

#: The #1693 class: a scan-evidence issue is reopened/cleared by `security_issues.py reconcile`
#: with the run that cleared it. This script must never double-act on that class (issue #3315).
SCAN_EVIDENCE_MARKER = "the next scan closes this issue with the run that cleared it"
SCAN_CLEAR_COMMENT = "No longer reported by the latest scan"


def _gh_json(gh: str, path: str, api: Callable[[str], object] | None = None) -> object:
    """One `gh api` read as JSON; an unreadable read is an error, never a clean sweep."""
    if api is not None:
        return api(path)
    r = run_ok([gh, "api", path])
    if r.returncode != 0:
        raise RuntimeError(f"cannot read {path}: gh rc={r.returncode} {(r.stderr or '').strip()[:200]}")
    try:
        return json.loads(r.stdout or "null")
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"cannot read {path}: response is not JSON ({exc})") from exc


def _gh_write(gh: str, args: list[str], api: Callable[[str], object] | None = None) -> bool:
    """One `gh` write; returns False on a non-zero exit so the caller reports it."""
    if api is not None:
        api(" ".join(args))
        return True
    return run_ok([gh, *args]).returncode == 0


def _stamp(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _merge_prs(gh: str, repo: str, sha: str,
               api: Callable[[str], object] | None = None) -> list[dict]:
    """MERGED pull requests associated with one commit (the #3312 probe measured this endpoint)."""
    rows = _gh_json(gh, f"repos/{repo}/commits/{sha}/pulls", api)
    if not isinstance(rows, list):
        return []
    return [p for p in rows if isinstance(p, dict) and p.get("merged_at")]


def denied_close_merge(gh: str, repo: str, num: int, events: object,
                       api: Callable[[str], object] | None = None) -> dict | None:
    """The PR whose MERGE auto-closed `num` despite a negated close keyword in its body."""
    if not isinstance(events, list):
        return None
    closes = [e for e in events if isinstance(e, dict) and e.get("event") == "closed"]
    if not closes:
        return None
    closed_at = (closes[-1].get("created_at") or "")
    deadline = _stamp(closed_at)
    candidates = []
    for event in events:
        if not isinstance(event, dict) or event.get("event") != "referenced":
            continue
        sha = event.get("commit_id") or ""
        when = _stamp(event.get("created_at"))
        if not sha or (deadline and when and when > deadline):
            continue
        candidates.append(sha)
    for sha in candidates:
        for pull in _merge_prs(gh, repo, sha, api):
            body = f"{pull.get('title') or ''}\n{pull.get('body') or ''}"
            if str(num) in negated_close_references(body):
                return {
                    "issue": num,
                    "pr": pull.get("number"),
                    "pr_title": pull.get("title") or "",
                    "sha": sha,
                    "merged_at": pull.get("merged_at") or "",
                    "closed_at": closed_at,
                }
    return None


def independent_proof(gh: str, repo: str, num: int, bad: dict, events: object,
                      api: Callable[[str], object] | None = None) -> dict | None:
    """A later scan clear or a later MERGED PR that affirmatively closes `num`."""
    if not isinstance(events, list):
        return None
    deadline = _stamp(bad.get("closed_at"))
    comments = _gh_json(gh, f"repos/{repo}/issues/{num}/comments", api)
    if isinstance(comments, list):
        for comment in comments:
            if not isinstance(comment, dict) or SCAN_CLEAR_COMMENT not in (comment.get("body") or ""):
                continue
            when = _stamp(comment.get("created_at"))
            if deadline is None or when is None or when > deadline:
                return {"kind": "scan", "detail": SCAN_CLEAR_COMMENT}
    for event in events:
        if not isinstance(event, dict) or event.get("event") != "referenced":
            continue
        sha = event.get("commit_id") or ""
        when = _stamp(event.get("created_at"))
        if not sha or (deadline and when and when <= deadline):
            continue
        for pull in _merge_prs(gh, repo, sha, api):
            if pull.get("number") == bad.get("pr"):
                continue
            body = f"{pull.get('title') or ''}\n{pull.get('body') or ''}"
            refs = set(closing_references(body)) - negated_close_references(body)
            if str(num) in refs:
                return {"kind": "fix", "detail": f"PR #{pull.get('number')} at {sha}"}
    return None


def provenance_comment(bad: dict, proof: dict | None, run_url: str, sha: str) -> str:
    num = bad["issue"]
    lines = [
        f"Reopen check for #{num} (issue #3315):",
        "",
        f"- PR #{bad['pr']} (`{bad['sha']}`) was merged at {bad['merged_at']} with a close keyword "
        f"naming #{num} under an explicit negation; GitHub ignored the denial and closed #{num} "
        f"at {bad['closed_at']}.",
    ]
    if proof is not None:
        lines += ["", f"Independent proof of closure: {proof['detail']}. Left closed."]
    else:
        lines += [
            "",
            "No independent scan clear or later merged fix could be proven, so the auto-close was "
            "not justified. Reopening for the owning lane.",
        ]
    if run_url:
        lines += ["", f"Reconcile run: {run_url}"]
    if sha:
        lines += [f"Reconcile sha: {sha}"]
    return "\n".join(lines)


def reconcile(gh: str, repo: str, *, dry: bool = False, run_url: str = "", sha: str = "",
              max_issues: int = 100, api: Callable[[str], object] | None = None) -> dict:
    """Reopen every CLOSED security issue whose only close was a PR that denied closing it."""
    raw = _gh_json(gh, f"repos/{repo}/issues?state=closed&labels=security&per_page={max_issues}", api)
    issues = [i for i in raw if isinstance(i, dict)] if isinstance(raw, list) else []
    result: dict = {"scanned": 0, "reopened": [], "proven": [], "errors": []}
    for issue in issues:
        if "pull_request" in issue:
            continue
        num = issue.get("number")
        if not isinstance(num, int):
            continue
        body = issue.get("body") or ""
        if SCAN_EVIDENCE_MARKER in body:
            continue  # #1693 class, owned by security_issues.py reconcile
        result["scanned"] += 1
        try:
            events = _gh_json(gh, f"repos/{repo}/issues/{num}/events", api)
            bad = denied_close_merge(gh, repo, num, events, api)
            if bad is None:
                continue
            proof = independent_proof(gh, repo, num, bad, events, api)
            comment = provenance_comment(bad, proof, run_url, sha)
            if proof is not None:
                if not dry:
                    _gh_write(gh, ["issue", "comment", str(num), "--body", comment], api)
                result["proven"].append({"issue": num, "pr": bad["pr"], "proof": proof["kind"]})
                print(f"[negated-close-reconcile] #{num}: independently closed by "
                      f"{proof['detail']}; left closed (PR #{bad['pr']} denied the close).")
                continue
            if not dry:
                if not _gh_write(gh, ["issue", "reopen", str(num)], api):
                    result["errors"].append({"issue": num, "error": "gh issue reopen failed"})
                    continue
                if not _gh_write(gh, ["issue", "comment", str(num), "--body", comment], api):
                    result["errors"].append({"issue": num, "error": "provenance comment failed"})
            result["reopened"].append({"issue": num, "pr": bad["pr"], "sha": bad["sha"],
                                       "closed_at": bad["closed_at"]})
            print(f"[negated-close-reconcile] #{num}: REOPENED — auto-closed by PR #{bad['pr']} "
                  f"({bad['sha']}) at {bad['closed_at']} despite its denial.")
        except (RuntimeError, OSError) as exc:
            result["errors"].append({"issue": num, "error": str(exc)})
    return result


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("reconcile", help="reopen issues closed by a PR that denied closing them")
    c.add_argument("--repo", required=True, help="owner/repo")
    c.add_argument("--gh", default="gh", help="gh binary (a stub in tests)")
    c.add_argument("--dry", action="store_true", help="report only; write nothing")
    c.add_argument("--run-url", default="", help="reconcile run URL for the provenance comment")
    c.add_argument("--sha", default="", help="reconcile commit SHA for the provenance comment")
    c.add_argument("--max-issues", type=int, default=100)
    args = p.parse_args(argv)
    try:
        result = reconcile(args.gh, args.repo, dry=args.dry, run_url=args.run_url,
                           sha=args.sha, max_issues=args.max_issues)
    except (RuntimeError, OSError) as exc:
        print(f"[negated-close-reconcile] FAILED: {exc}", file=sys.stderr)
        return 2
    print(f"[negated-close-reconcile] scanned {result['scanned']} closed security issue(s): "
          f"{len(result['reopened'])} reopened, {len(result['proven'])} proven, "
          f"{len(result['errors'])} error(s).")
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
