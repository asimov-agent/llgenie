#!/usr/bin/env python3
"""A rebase leaves every `(proven: <cmd> rc=<n> <sha>)` clause citing the pre-rebase head (issue #6552).

Check-pr-acceptance (issue #2288) binds a proven clause to the head it was measured on: the sha that
follows `rc=<n>` must be the PR's current head. A lane that rebases therefore reddens its own body — the
proof is real, the citation is stale. There was no target to fix that: lanes re-typed shas by hand, and a
hand-typed sha is a claim nobody measured.

    python3 scripts/reseat_proofs.py report --pr <n>            # print the stale clauses, never fail
    python3 scripts/reseat_proofs.py reseat --pr <n> --worktree <path>

`reseat` does not copy a sha. It runs each clause's command in that lane's own worktree and rewrites the
citation only when the command reproduces the recorded rc — the tick travels with a measurement, never
with a search-and-replace. A clause whose command no longer reproduces its rc is reported as a failed
proof, and the command exits 1 so the lane cannot push a body it cannot back.

Stdlib only, like the other gate scripts.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

REPO_DEFAULT = "asimov-agent/llgenie"
CLAUSE = re.compile(r"\(proven: `([^`]+)` rc=(\d+) ([0-9a-f]{7,40})\)")


def gh(args: list[str]) -> str:
    return subprocess.run(["gh"] + args, capture_output=True, text=True).stdout


def live_head(repo: str, pr: int) -> str:
    """The PR's current head. Some gh builds print a hint instead of the jq output, so the
    `pr view` form is the fallback, and a head that cannot be read is an error, not a void."""
    sha = gh(["api", f"repos/{repo}/pulls/{pr}", "--jq", ".headRefOid"]).strip()
    if not re.fullmatch(r"[0-9a-f]{7,40}", sha):
        out = gh(["pr", "view", str(pr), "--repo", repo, "--json", "headRefOid"])
        match = re.search(r"\"headRefOid\"\s*:\s*\"([0-9a-f]{7,40})\"", out)
        sha = match.group(1) if match else ""
    return sha


def find_clauses(body: str) -> list[tuple[str, int, str]]:
    return [(m.group(1), int(m.group(2)), m.group(3)) for m in CLAUSE.finditer(body)]


def stale(body: str, head: str) -> list[tuple[str, int, str]]:
    return [c for c in find_clauses(body) if c[2] != head]


def reachable(sha: str) -> bool:
    """Is the cited sha still in this branch's history? A rebase rewrites the sha, so a proof
    measured before the rebase is unreachable even though the measurement was real."""
    r = subprocess.run(["git", "rev-list", "--no-merges", "HEAD", "-n", "400"],
                       capture_output=True, text=True)
    return any(line.startswith(sha) for line in r.stdout.splitlines())


def check(body: str, head: str) -> list[str]:
    """Every proven clause must cite either the head the PR carries or a commit still in its history."""
    findings = []
    for cmd, rc, sha in find_clauses(body):
        if sha == head:
            continue
        if not reachable(sha):
            findings.append(f"{cmd[:70]} rc={rc} cites {sha[:9]}, which is no longer in this branch")
    return findings


def run(cmd: str, worktree: Path, timeout: int = 240) -> int:
    try:
        return subprocess.run(cmd, shell=True, cwd=str(worktree), capture_output=True,
                              text=True, timeout=timeout).returncode
    except subprocess.TimeoutExpired:
        return 124
    except OSError:
        return 127


def reseat(body: str, head: str, worktree: Path) -> tuple[str, list[str], list[str]]:
    """Rewrite each clause to `head` after re-measuring it. Returns (body, re-seated, failed)."""
    out, done, failed = body, [], []
    for cmd, rc, sha in find_clauses(body):
        if sha == head:
            continue
        measured = run(cmd, worktree)
        if measured != rc:
            failed.append(f"{cmd[:60]} rc={measured} (claimed {rc})")
            continue
        out = out.replace(f"(proven: `{cmd}` rc={rc} {sha})", f"(proven: `{cmd}` rc={rc} {head})")
        done.append(f"{cmd[:60]} rc={rc}")
    return out, done, failed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("report", "reseat", "check"))
    parser.add_argument("--pr", type=int, required=True)
    parser.add_argument("--repo", default=REPO_DEFAULT)
    parser.add_argument("--worktree", default=None, help="the lane's worktree (required for reseat)")
    parser.add_argument("--body-file", default=None, help="offline body, for tests and dry runs")
    args = parser.parse_args(argv)

    if args.body_file:
        body = Path(args.body_file).read_text(encoding="utf-8")
        head = "0" * 40
    else:
        body = gh(["api", f"repos/{args.repo}/pulls/{args.pr}", "--jq", ".body"])
        head = live_head(args.repo, args.pr)
    if not body:
        print(f"[proof-reseat] PR #{args.pr}: body unreadable")
        return 2
    if not head:
        print(f"[proof-reseat] PR #{args.pr}: live head unreadable - the gate cannot run, never a void")
        return 2

    if args.command == "check":
        findings = check(body, head)
        if not findings:
            print(f"[proof-reseat] PR #{args.pr}: every proven clause cites {head[:9]} or its history")
            return 0
        print(f"[proof-reseat] PR #{args.pr}: {len(findings)} proven clause(s) cite a sha this branch no longer carries")
        for line in findings:
            print(f"  - {line}")
        print("  repair: make pr-proof-reseat PR=<n> WORKTREE=<lane worktree> (issue #6552, #6556)")
        return 1

    if args.command == "report":
        stale_clauses = stale(body, head)
        print(f"[proof-reseat] PR #{args.pr}: {len(stale_clauses)} clause(s) cite a head other than "
              f"{head[:9]}")
        for cmd, rc, sha in stale_clauses:
            print(f"  - {cmd[:70]} rc={rc} -> {sha[:9]}")
        return 0

    if not args.worktree:
        print("[proof-reseat] reseat needs --worktree")
        return 2
    new_body, done, failed = reseat(body, head, Path(args.worktree))
    print(f"[proof-reseat] PR #{args.pr} head {head[:9]}: {len(done)} re-seated, {len(failed)} failed")
    for item in done:
        print(f"  re-seated: {item}")
    for item in failed:
        print(f"  FAILED proof: {item}")
    if done:
        subprocess.run(["gh", "api", "--method", "PATCH", f"repos/{args.repo}/pulls/{args.pr}",
                        "--input", "-"], input=json.dumps({"body": new_body}),
                       capture_output=True, text=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
