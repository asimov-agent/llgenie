#!/usr/bin/env python3
"""Prove a merged PR closed what it claimed (issue #482).

`gh pr merge` succeeds whether or not the body's `closes #n` bound: GitHub parses the keyword, and a
body that names an issue in prose without the keyword (or with a typo) leaves the issue open after the
merge. That is silent — the run is green, the PR is "done", and the issue stays on the board.

This reads the merged PR's own `closingIssuesReferences` and fails, naming the issue, when a claimed
reference is still open. `make auto-merge` calls it right after the merge, so an unbound keyword is a
red run instead of an issue nobody notices (the shape `trending-local-llms` uses as `make verify-closure`).

GitHub applies that close asynchronously (issue #5023), so the single read taken the instant the merge
returns can still see the issue open. Measured on run 46992887298 (job `merge`, 2026-12-02T23:15:41Z):
PR #5021 merged at 23:15:36Z, the gate printed `[verify-closure] #5015: OPEN` and reddened the landing
lane, while `gh api repos/asimov-agent/llgenie/issues/5015` reports `closed_at: 2026-12-02T23:15:41Z`.
Every read is therefore repeated inside a settle window before a verdict is reported, and each re-read
is printed so a settle is visible in the log: a keyword that truly never bound still fails, naming the
issue, once the window is spent.

Exit codes are the closure half only, and the contract is stated so the two halves cannot be conflated
(issue #5024): `0` every claimed reference is closed, `1` one is still open, `2` the PR is not merged.
`scripts/auto_merge.py::landing_verdict` is what turns them into a landing verdict — `0` landed and
verified, `3` landed with an unbound keyword, `2` never merged — and in the CI lane the merge step and this
read are separate steps, so a `1` here reddens the closure step and never the merge step.

Commands (stdlib only, the GitHub API only through a `gh` on PATH):
  verify --repo R --pr N [--gh gh] [--window 6] [--delay 3]
      print every closing reference and its state; exit 1 if one is still open after the settle window.
      Defaults: VERIFY_CLOSURE_WINDOW=6 reads, VERIFY_CLOSURE_DELAY=3 seconds.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time

#: Reads in a settle window and the seconds between them. The merge lands first and the close follows
#: within a second or two, so six reads three seconds apart covers the propagation without idling.
DEFAULT_WINDOW = 6
DEFAULT_DELAY = 3.0


def _gh(gh: str, args: list[str]) -> str:
    r = subprocess.run([gh, *args], capture_output=True, text=True)  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
    if r.returncode != 0:
        raise SystemExit(f"[verify-closure] {gh} {' '.join(args)} failed ({r.returncode}): "
                         f"{r.stderr.strip()}")
    return r.stdout


def pr_view(gh: str, repo: str, pr: int) -> dict:
    """The merged PR: its state and the issues its body claims to close."""
    out = _gh(gh, ["pr", "view", str(pr), "--repo", repo,
                   "--json", "state,closingIssuesReferences,mergeCommit"])
    return json.loads(out or "{}")


def issue_state(gh: str, repo: str, num: int) -> str:
    return json.loads(_gh(gh, ["issue", "view", str(num), "--repo", repo, "--json", "state"])
                      or "{}").get("state", "UNKNOWN")


def _settle(read, settled, label: str, window: int, delay: float, sleep, show=None):
    """Read until `settled(state)` is true or the window is spent, printing every re-read."""
    state = read()
    for attempt in range(2, window + 1):
        if settled(state):
            return state
        print(f"[verify-closure] {label}: {state if show is None else show(state)}, "
              f"re-reading ({attempt}/{window})")
        sleep(delay)
        state = read()
    return state


def verify(gh: str, repo: str, pr: int, *, window: int | None = None,
           delay: float | None = None, sleep=time.sleep) -> int:
    """0 when every claimed closing reference is closed; 1 (naming it) when one is still open."""
    window = int(os.environ.get("VERIFY_CLOSURE_WINDOW", DEFAULT_WINDOW)) if window is None else int(window)
    delay = float(os.environ.get("VERIFY_CLOSURE_DELAY", DEFAULT_DELAY)) if delay is None else float(delay)
    window = max(1, window)

    # A squash-merge can read as OPEN microseconds after it landed, so settle the PR itself before the
    # references: "not merged" is only a verdict once the window has been spent.
    view = _settle(lambda: pr_view(gh, repo, pr),
                   lambda v: (v.get("state") or "").upper() == "MERGED",
                   f"PR #{pr} state", window, delay, sleep,
                   show=lambda v: (v.get("state") or "UNKNOWN").upper())
    state = (view.get("state") or "UNKNOWN").upper()
    if state != "MERGED":
        print(f"[verify-closure] PR #{pr} is {state}, not MERGED: nothing to verify", file=sys.stderr)
        return 2
    refs = [r.get("number") for r in (view.get("closingIssuesReferences") or []) if r.get("number")]
    if not refs:
        # A pure chore legitimately closes nothing (AGENTS.md: say so in `Issue:`); say it, do not fail.
        print(f"[verify-closure] PR #{pr} claims no closing issue — nothing to verify")
        return 0
    open_refs = []
    for num in refs:
        st = _settle(lambda n=num: issue_state(gh, repo, n),
                     lambda s: (s or "").upper() == "CLOSED", f"#{num}", window, delay, sleep)
        print(f"[verify-closure] #{num}: {st}")
        if (st or "").upper() != "CLOSED":
            open_refs.append(num)
    if open_refs:
        print(f"[verify-closure] FAIL: PR #{pr} was merged but "
              + ", ".join(f"#{n}" for n in open_refs)
              + " is still open — the closing keyword did not bind", file=sys.stderr)
        return 1
    print(f"[verify-closure] OK: PR #{pr} closed " + ", ".join(f"#{n}" for n in refs))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="verify_closure", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("verify", help="verify the closing references of a merged PR")
    v.add_argument("--repo", required=True)
    v.add_argument("--pr", type=int, required=True)
    v.add_argument("--gh", default="gh")
    v.add_argument("--window", type=int, default=None, help="reads per settle (default 6)")
    v.add_argument("--delay", type=float, default=None, help="seconds between reads (default 3)")
    args = p.parse_args(argv)
    return verify(args.gh, args.repo, args.pr, window=args.window, delay=args.delay)


if __name__ == "__main__":
    raise SystemExit(main())
