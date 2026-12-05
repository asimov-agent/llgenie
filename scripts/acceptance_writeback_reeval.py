#!/usr/bin/env python3
"""Narrow re-evaluation of one `check-pr-acceptance` verdict after a verdict-gated write-back (#3337).

`scripts/check_pr_acceptance.py` reads the LIVE linked issue, and `.github/workflows/ci.yml` runs it
only on a PR event. A reviewer's write-back lands as an `issues.edited` event on the ISSUE, after
which the PR's red check-run stays red at an unchanged head until somebody manufactures a push.
This module is the missing consumer. It does NOT touch the gate, tick a box, push, rebase, merge or
run the WHOLE fan-out: it re-reads the same gate at the cited head, and when the gate is genuinely
green it re-runs ONLY the failed gate jobs at that unchanged head (`gh run rerun --failed`, so the
real `guard`/`scope` check-run rows are re-judged by GitHub), then dispatches a manual `ci-verdict`
re-judge of that run. A diagnostic payload is posted through the same `gh api -X POST
repos/<repo>/check-runs` path the manual `ci-verdict` re-judge uses; it never masquerades as `guard`
or `scope` — the flip comes from the re-run, not from a relabelled row.

Commands:
    probe --issue-body <file> --repo <repo> [--gh gh]
        Emit `issue=`, `head=`, `pr=` (or `eligible=no reason=...`) lines for an
        `issues.edited` body carrying a `(proven: (comment|review)=…/head=<40sha> …)` write-back marker
        citing an OPEN PR at that exact head whose body closes the issue. A body without that
        marker is `eligible=no` — incidental issue edits drive nothing (#2293 stays manual-only).

    verdict --issue <n> --pr <n|none> --head <sha> --repo <repo> --pr-body <file>
            --base <ref> --cwd <dir> --out <file> [--make make] [--run-id <id>]
        Run `make check-pr-acceptance` with the LIVE PR body at that exact head and write a
        check-run payload to `--out`. The cited head is fetched from the PR ref if the checkout
        lacks it (#3472); the squash half is dropped only if that fetch cannot deliver the commit.
        A non-ancestor marker head, an ambiguous/missing PR, or a red gate produces
        `conclusion=failure` naming the item(s); a green gate produces `conclusion=success`. The
        gate's own rc is never rewritten or suppressed.

    rejudge --head <sha> --repo <repo> [--gh gh] [--max-wait <seconds>]
        Re-run ONLY the failed `guard`/`scope` jobs of the governing red rows at that head, grouped
        by (job name, workflow file) exactly as `head_check_rows` groups them — a newer green
        `guard` from `holds`/`scope.yml` cannot hide the red `guard` from `ci.yml`. Wait bounded for
        their completion, then dispatch the manual `ci-verdict` re-judge. Never called for a red
        gate: an unticked box or a non-ancestor head keeps its red row untouched. Rows whose
        workflow file cannot be resolved are never re-run on a guess; the named reason is written
        to `$GITHUB_STEP_SUMMARY`.

The workflow posts that payload; no secret is read in this module.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import time
from pathlib import Path

import head_check_rows  # noqa: E402 - tests/conftest.py puts scripts/ on the one import root

# A write-back marker, exactly the shape the verdict-gated writer emits. The writer stamps
# `(proven: <verdict-ref>)` where the ref names the proving verdict — `comment=<id>` (a review
# comment) or `review=<id>` (a formal review) — plus the head it measured. Both are real
# verdict-gated write-backs; a free-standing `head=<sha>` in prose is still not proof.
MARKER = re.compile(
    r"\(proven:[^)]*?(?:comment|review)=(\d+)[^)]*?head=([0-9a-f]{40})[^)]*\)", re.I | re.S)
CLOSES = re.compile(r"\b(?:closes?|fixes?|resolves?)\s+#(\d+)\b", re.I)

#: Diagnostic row only. Never named `guard`/`scope`: a new name cannot supersede the stale red
#: rows, so the honest flip is the failed-job re-run below, not a relabelled check-run (#3337).
CHECK_NAME = "check-pr-acceptance — write-back re-eval"
GATE_JOBS = ("guard", "scope")
RED_CONCLUSIONS = frozenset({"failure", "timed_out", "startup_failure", "cancelled"})
_RUN_ONLY = re.compile(r"/actions/runs/(\d+)")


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
                "reason": "no (proven: (comment|review)=…/head=<sha>) write-back marker"}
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
                "reason": (f"marker verdict={comment} head={head} matches {len(candidates)} OPEN PR(s) "
                           "closing this issue — a non-ancestor/ambiguous head stays RED "
                           "(#2288/#3108)")}
    return {"eligible": True, "issue": issue, "head": head, "pr": candidates[0],
            "reason": f"write-back verdict={comment} at PR head {head}"}


def _head_readable(cwd: Path, head: str) -> bool:
    """Is the cited head commit actually in this checkout? (issue #3472)

    `git cat-file -e <sha>^{commit}` is the cheapest truth: the squash range the gate reads starts
    at `git merge-base <base> <rev>`, and that command fails on a rev the checkout never has.
    """
    if not head:
        return False
    return run(["git", "cat-file", "-e", f"{head}^{{commit}}"], cwd=cwd).returncode == 0


def _effective_base(cwd: Path, head: str, base: str, pr: int | None) -> str:
    """Keep the squash half when the head can be read; fetch it when it cannot, and say so.

    The re-eval job checks out `main`, and an OPEN PR's head is by definition not on `main`, so the
    squash range is unreadable and the gate reds on `squash-range` even when every criterion is
    proven at that exact head (issue #3472, measured at PR #3438 head 6bae67889…, check-run
    141768421510). Fetching the PR ref makes the range real; when the fetch cannot deliver the
    commit, dropping the base skips only the squash half — the squash text is what GitHub reads when
    a PR is MERGED, so it has no bearing on an open head. The acceptance boxes and their
    head-anchored proofs still decide the verdict: nothing is greened by the skip.
    """
    if not base or _head_readable(cwd, head):
        return base
    if pr:
        fetched = run(["git", "fetch", "--no-tags", "origin", f"pull/{pr}/head"], cwd=cwd)
        if fetched.returncode == 0 and _head_readable(cwd, head):
            print(f"[acceptance-writeback] fetched PR #{pr} head {head[:10]} into the checkout "
                  f"so the squash range is readable (issue #3472)")
            return base
    print(f"[acceptance-writeback] head {head[:10]} is not in this checkout and the PR ref could "
          f"not be fetched: skipping the squash half, the acceptance boxes decide the verdict "
          f"(issue #3472)")
    return ""


def verdict(issue: int, pr: int | None, head: str, repo: str, pr_body: str,
            base: str, cwd: Path, out: str, *, make: str = "make", run_id: str = "") -> dict:
    """Re-run the UNCHANGED gate at the cited head and write one diagnostic check-run payload."""
    payload: dict
    if pr is None:
        payload = _payload(head, "failure", "no open PR at the write-back head",
                           f"The `(proven: …)` marker cites {head}, which is not the head of any "
                           "OPEN PR closing issue #" + str(issue) +
                           ". Non-ancestor/unmatched heads stay RED (#2288/#3108); no green "
                           "check-run may be published for them.")
    else:
        base = _effective_base(cwd, head, base, pr)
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


def _workflow_file(repo: str, row: dict, cache: dict, gh: str) -> str:
    """The workflow FILE basename that posted a row, ``""`` when the run cannot be read.

    Mirrors `ci_verdict.workflow_of` (the run id in `details_url` names the workflow file, never the
    check-run's own name): nearly every workflow has a job called `guard`, so the name alone is not
    an identity. A failed run read resolves to ``""`` — `head_check_rows` then never supersedes and
    never is superseded, so a red is never cleared on a guess.
    """
    m = _RUN_ONLY.search(str(row.get("details_url") or ""))
    if m is None:
        return ""
    run_id = m.group(1)
    if run_id not in cache:
        try:
            info = _gh(["api", f"repos/{repo}/actions/runs/{run_id}",
                        "--jq", "{name:.name, path:.path}"], gh)
        except (RuntimeError, ValueError, TypeError):
            info = {}
        cache[run_id] = (str(info.get("path") or "").rsplit("/", 1)[-1]
                         if isinstance(info, dict) else "")
    return cache[run_id]


def gate_run_selection(head: str, repo: str, gh: str = "gh") -> dict:
    """The governing red `guard`/`scope` runs at this exact head, grouped like every other reader.

    `head_check_rows.superseded_ids` is the ONE collapse `ci_verdict.unjudged_reds` and
    `auto_merge.failing_checks` use: a group is (job name, workflow FILE), and only the newest
    concluded row of that group governs. Copying that rule here is what stops a newer green
    `guard` from `holds`/`scope.yml` from hiding the red `guard` from `ci.yml` at the same head
    (issue #3423, measured on PR #3414 head `2f4c8b79`). Rows with no resolvable workflow file
    are never re-run on a guess and are returned as named reasons for the job summary.
    """
    rows = _gh(["api", f"repos/{repo}/commits/{head}/check-runs?per_page=100",
                "--jq", "[.check_runs[] | {name:.name, conclusion:.conclusion, "
                        "details_url:.details_url, id:.id, started_at:.started_at, "
                        "completed_at:.completed_at}]"], gh)
    if not isinstance(rows, list):
        raise RuntimeError("head check-run listing is not a list; refusing to guess a run")
    cache: dict[str, str] = {}

    def file_of(row: dict) -> str:
        return _workflow_file(repo, row, cache, gh)

    superseded = head_check_rows.superseded_ids(rows, RED_CONCLUSIONS, file_of)
    run_ids: set[str] = set()
    unresolved: list[str] = []
    for row in rows:
        if not isinstance(row, dict) or str(row.get("name") or "") not in GATE_JOBS:
            continue
        conclusion = str(row.get("conclusion") or "").strip().lower()
        if conclusion not in RED_CONCLUSIONS:
            continue
        rid = head_check_rows.row_sort_id(row)
        name = str(row.get("name"))
        label = f"{name} row {rid if rid >= 0 else 'id-less'}"
        if rid >= 0 and rid in superseded:
            print(f"[acceptance-writeback] superseded gate row (not re-run): {label} at "
                  f"{head[:10]} — a newer concluded row of the same name and workflow file owns it")
            continue
        path = file_of(row)
        if not path:
            unresolved.append(f"{label} at {head[:10]}: workflow file unresolvable — "
                              "not re-running on a guess")
            continue
        m = _RUN_ONLY.search(str(row.get("details_url") or ""))
        if m is None:
            unresolved.append(f"{label} at {head[:10]} (workflow {path}): no Actions run id "
                              "in details_url — not re-running on a guess")
            continue
        run_ids.add(m.group(1))
    return {"run_ids": sorted(run_ids), "unresolved": unresolved}


def failed_gate_runs(head: str, repo: str, gh: str = "gh") -> list[str]:
    """Run ids of the governing RED `guard`/`scope` rows at this exact head (never repeats)."""
    return gate_run_selection(head, repo, gh)["run_ids"]


def rejudge(head: str, repo: str, gh: str = "gh", *, max_wait: int = 600,
            poll: int = 15, summary_file: str = "") -> dict:
    """Re-run ONLY the failed gate jobs at `head`, then dispatch a manual ci-verdict re-judge.

    The head is never pushed or rebased: `gh run rerun --failed` re-evaluates the SAME tree.
    A bounded poll lets the verdict wait for the re-run instead of judging stale job rows; after
    the bound the auto `workflow_run` verdict still judges the completed re-run. A row whose
    workflow file cannot be resolved is NEVER re-run on a guess, and its named reason is written
    to `summary_file` (GitHub's `$GITHUB_STEP_SUMMARY`) as well as the job log.
    """
    selection = gate_run_selection(head, repo, gh)
    runs = selection["run_ids"]
    for reason in selection["unresolved"]:
        print(f"[acceptance-writeback] skipped gate row: {reason}")
    if summary_file and selection["unresolved"]:
        try:
            with open(summary_file, "a", encoding="utf-8") as handle:
                handle.write("\n### acceptance-writeback: gate rows NOT re-run\n\n")
                for reason in selection["unresolved"]:
                    handle.write(f"- {reason}\n")
        except OSError as exc:
            print(f"[acceptance-writeback] could not write job summary {summary_file}: {exc}")
    if not runs:
        print("[acceptance-writeback] no failed gate row at the cited head — nothing to re-judge")
        return {"reruns": [], "verdict": "none"}
    for rid in runs:
        p = run([gh, "run", "rerun", rid, "--failed", "--repo", repo])
        if p.returncode != 0:
            raise RuntimeError(f"{gh} run rerun {rid} --failed failed ({p.returncode}): "
                               f"{p.stderr.strip()}")
        print(f"[acceptance-writeback] re-judged run {rid} at unchanged head {head[:10]} "
              "(failed jobs only)")
    deadline = time.monotonic() + max_wait
    done = False
    while time.monotonic() < deadline:
        state = _gh(["api", f"repos/{repo}/actions/runs/{runs[-1]}",
                     "--jq", "{status:.status, conclusion:.conclusion}"], gh)
        if isinstance(state, dict) and str(state.get("status") or "").lower() == "completed":
            done = True
            break
        time.sleep(poll)
    if not done:
        print("[acceptance-writeback] re-run still unfinished at the bounded wait; "
              "the automatic ci-verdict will judge it on completion")
        return {"reruns": runs, "verdict": "pending"}
    p = run([gh, "workflow", "run", "ci-verdict.yml", "--repo", repo,
             "-f", f"run_id={runs[-1]}", "-f", f"head_sha={head}"])
    if p.returncode != 0:
        raise RuntimeError(f"{gh} workflow run ci-verdict.yml failed ({p.returncode}): "
                           f"{p.stderr.strip()}")
    print(f"[acceptance-writeback] dispatched ci-verdict re-judge for run {runs[-1]} "
          f"at {head[:10]}")
    return {"reruns": runs, "verdict": "dispatched"}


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
    rj = sub.add_parser("rejudge", help="re-run only the failed gate jobs at the cited head")
    rj.add_argument("--head", required=True)
    rj.add_argument("--repo", required=True)
    rj.add_argument("--gh", default="gh")
    rj.add_argument("--max-wait", type=int, default=600)
    a = p.parse_args(argv)
    if a.cmd == "probe":
        d = probe_for_issue(a.issue_body, int(a.issue), a.repo, a.gh)
        for key in ("eligible", "issue", "head", "pr", "reason"):
            print(f"{key}={d.get(key, '')}")
        return 0
    if a.cmd == "rejudge":
        result = rejudge(a.head, a.repo, a.gh, max_wait=a.max_wait,
                         summary_file=os.environ.get("GITHUB_STEP_SUMMARY", ""))
        for rid in result["reruns"]:
            print(f"rerun={rid}")
        print(f"verdict={result['verdict']}")
        return 0
    payload = verdict(int(a.issue), None if a.pr in ("none", "") else int(a.pr),
                      a.head, a.repo, a.pr_body, a.base, Path(a.cwd), a.out,
                      make=a.make, run_id=a.run_id)
    print(f"conclusion={payload['conclusion']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
