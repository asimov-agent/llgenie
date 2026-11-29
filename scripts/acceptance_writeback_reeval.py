#!/usr/bin/env python3
"""Narrow re-evaluation of one `check-pr-acceptance` verdict after a verdict-gated write-back (#3337).

`scripts/check_pr_acceptance.py` reads the LIVE linked issue, and `.github/workflows/ci.yml` runs it
only on a PR event. A reviewer's write-back lands as an `issues.edited` event on the ISSUE, after
which the PR's red check-run stays red at an unchanged head until somebody manufactures a push.
This module is the missing consumer. It does NOT touch the gate, tick a box, push, rebase, merge or
re-run CI: it re-reads the same gate at the cited head and posts the verdict as ONE check-run through
the same `gh api -X POST repos/<repo>/check-runs` path the manual `ci-verdict` re-judge uses.

Commands:
    probe --issue-body <file> --repo <repo> [--gh gh]
        Emit `issue=`, `head=`, `pr=` (or `eligible=no reason=...`) lines for an
        `issues.edited` body carrying a `(proven: comment=…/head=<40sha> …)` write-back marker
        citing an OPEN PR at that exact head whose body closes the issue. A body without that
        marker is `eligible=no` — incidental issue edits drive nothing (#2293 stays manual-only).

    verdict --issue <n> --pr <n|none> --head <sha> --repo <repo> --pr-body <file>
            --base <ref> --cwd <dir> --out <file> [--make make] [--run-id <id>]
        Run `make check-pr-acceptance` with the LIVE PR body at that exact head and write a
        check-run payload to `--out`. A non-ancestor marker head, an ambiguous/missing PR, or a
        red gate produces `conclusion=failure` naming the item(s); a green gate produces
        `conclusion=success`. The gate's own rc is never rewritten or suppressed.

The workflow posts that payload; no secret is read in this module.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
from pathlib import Path

# A write-back marker, exactly the shape the verdict-gated writer emits. `comment=` is required:
# a free-standing `head=<sha>` in prose is not proof of a write-back.
MARKER = re.compile(
    r"\(proven:[^)]*?comment=(\d+)[^)]*?head=([0-9a-f]{40})[^)]*\)", re.I | re.S)
CLOSES = re.compile(r"\b(?:closes?|fixes?|resolves?)\s+#(\d+)\b", re.I)

CHECK_NAME = "check-pr-acceptance — write-back re-eval"


def run(cmd: list[str], *, cwd: Path | None = None, env: dict | None = None):
    """One command seam, so tests can stub `gh`/`make` without a live repository."""
    return subprocess.run(cmd, capture_output=True, text=True, cwd=cwd, env=env)  # proc-allow: direct subprocess call site, tracked remainder for issue #797


def _gh(args: list[str], gh: str) -> list | dict:
    p = run([gh, *args])
    if p.returncode != 0:
        raise RuntimeError(f"{gh} {' '.join(args)} failed ({p.returncode}): {p.stderr.strip()}")
    return json.loads(p.stdout or "{}")


def parse_writeback(body: str) -> tuple[int, str] | None:
    """The (comment id, head sha) of the first write-back marker, or None."""
    m = MARKER.search(body or "")
    if m is None:
        return None
    return int(m.group(1)), m.group(2)


def probe_for_issue(body_file: str, issue: int, repo: str, gh: str = "gh") -> dict:
    """As `probe`, with the edited issue number from the event."""
    body = Path(body_file).read_text()
    marker = parse_writeback(body)
    if marker is None:
        return {"eligible": False, "issue": issue, "head": "", "pr": None,
                "reason": "no (proven: comment=…/head=<sha>) write-back marker"}
    comment, head = marker
    rows = _gh(["api", f"repos/{repo}/pulls?state=open&per_page=100"], gh)
    if not isinstance(rows, list):
        raise RuntimeError("open-PR listing is not a list; refusing to guess a vehicle")
    candidates = []
    for row in rows:
        # REST `/pulls` nests the sha under `head.sha`; GraphQL's `headRefOid` spelling is
        # accepted too so either caller shape works (#3337: measure the API, don't guess).
        row_head = str(row.get("headRefOid") or (row.get("head") or {}).get("sha") or "")
        if row_head != head:
            continue
        closes = [int(n) for n in CLOSES.findall(str(row.get("body") or ""))]
        if issue in closes:
            candidates.append(int(row["number"]))
    if len(candidates) != 1:
        return {"eligible": True, "issue": issue, "head": head, "pr": None,
                "reason": (f"marker comment={comment} head={head} matches {len(candidates)} OPEN PR(s) "
                           "closing this issue — a non-ancestor/ambiguous head stays RED "
                           "(#2288/#3108)")}
    return {"eligible": True, "issue": issue, "head": head, "pr": candidates[0],
            "reason": f"write-back comment={comment} at PR head {head}"}


def verdict(issue: int, pr: int | None, head: str, repo: str, pr_body: str,
            base: str, cwd: Path, out: str, *, make: str = "make", run_id: str = "") -> dict:
    """Re-run the UNCHANGED gate at the cited head and write one check-run payload."""
    payload: dict
    if pr is None:
        payload = _payload(head, "failure", "no open PR at the write-back head",
                           f"The `(proven: …)` marker cites {head}, which is not the head of any "
                           "OPEN PR closing issue #" + str(issue) +
                           ". Non-ancestor/unmatched heads stay RED (#2288/#3108); no green "
                           "check-run may be published for them.")
    else:
        env = os.environ.copy()
        env.update(PR_NUMBER=str(pr), PR_HEAD=head, PR_BASE=base,
                   PR_REPO=repo, PR_BODY=pr_body)
        command = (f"PR_NUMBER={pr} PR_HEAD={head} PR_BASE={base} PR_REPO={repo} "
                   f"PR_BODY={pr_body} make check-pr-acceptance")
        p = run([make, "-s", "check-pr-acceptance"], cwd=cwd, env=env)
        output = (p.stdout + p.stderr).strip()
        conclusion = "success" if p.returncode == 0 else "failure"
        payload = _payload(head, conclusion,
                           f"check-pr-acceptance at {head[:10]} ({conclusion})",
                           (f"command: {command}\nrc={p.returncode}\n"
                           f"issue=#{issue} pr=#{pr} head={head}\n\n{output}"),
                           run_id=run_id, repo=repo, pr=pr)
        print(f"[acceptance-writeback] rc={p.returncode} conclusion={conclusion}")
    Path(out).write_text(json.dumps(payload, indent=2) + "\n")
    print(f"[acceptance-writeback] wrote {out}")
    return payload


def _payload(head: str, conclusion: str, title: str, text: str, *,
             run_id: str = "", repo: str = "", pr: int | None = None) -> dict:
    details = (f"https://github.com/{repo}/actions/runs/{run_id}" if run_id and repo else
               (f"https://github.com/{repo}/pull/{pr}" if repo and pr else ""))
    payload = {
        "name": CHECK_NAME,
        "head_sha": head,
        "status": "completed",
        "conclusion": conclusion,
        "output": {"title": title, "summary": title, "text": text},
        "external_id": f"acceptance-writeback:{head}",
    }
    if details:
        payload["details_url"] = details
    return payload


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    prb = sub.add_parser("probe", help="decide whether an edited issue is a write-back marker event")
    prb.add_argument("--issue-body", required=True)
    prb.add_argument("--issue", required=True)
    prb.add_argument("--repo", required=True)
    prb.add_argument("--gh", default="gh")
    v = sub.add_parser("verdict", help="re-run the gate at one head and write a check-run payload")
    for flag in ("issue", "pr", "head", "repo", "pr-body", "base", "cwd", "out"):
        v.add_argument(f"--{flag}", required=True)
    v.add_argument("--make", default="make")
    v.add_argument("--run-id", default="")
    a = p.parse_args(argv)
    if a.cmd == "probe":
        d = probe_for_issue(a.issue_body, int(a.issue), a.repo, a.gh)
        for key in ("eligible", "issue", "head", "pr", "reason"):
            print(f"{key}={d.get(key, '')}")
        return 0
    payload = verdict(int(a.issue), None if a.pr in ("none", "") else int(a.pr),
                      a.head, a.repo, a.pr_body, a.base, Path(a.cwd), a.out,
                      make=a.make, run_id=a.run_id)
    print(f"conclusion={payload['conclusion']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
