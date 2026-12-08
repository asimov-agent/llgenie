#!/usr/bin/env python3
"""A lane may not commit the scratch its own tools write (issue #6563).

Measured 2026-12-08 against `origin/main` `2bd3162c3637c67291b8bf2adf948ea4cd187c67`: `origin/main`
carries 0 `.review-records/` files, 0 `cache/` files and 0 root-level `.py` files. Four open lane
heads (#6555, #6557, #6560, #6562) each carried 16 `.review-records/*.md`, 53 `cache/acceptwave/*`
and two root-level helper scripts — 71 files of one agent's runtime state committed by a sweep, none
of it repo content. `make lint` then fails on the committed JSON caches (no trailing newline), so the
lane is red for a reason that has nothing to do with its change, and the reviewer has to wade through
noise to find the diff.

Two commands, the standing split (issue #475):

  report [--base REF]   print what the branch adds outside its scope, never fail
  check  [--base REF]   the same census, exit 1 on any finding

The rule is a directory convention, not a judgement call: `.review-records/` and `cache/` are agent
scratch, and every script in this repository lives under `scripts/` — a `.py` at the root is a helper
a sweep wrote by hand. Stdlib only, so `ci-unit` can run it on a bare host.
"""
from __future__ import annotations

import argparse
import re
import subprocess
from proc import run_text  # the subprocess policy seam (#797)
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRATCH_DIRS = (".review-records/", "cache/")
#: every gate, bot and helper in this repository lives in scripts/ (measured above), so a .py at the
#: repository root is a scratch script rather than repo content.
ROOT_PY = re.compile(r"^[A-Za-z0-9_]+\.py$")


def _git(args: list[str]) -> str:
    return run_text(["git"] + args, cwd=REPO)  # the proc seam (#797)


def added_paths(base: str) -> list[str]:
    """Every path the branch ADDS relative to <base> (three-dot, like issue #1509's gate). A
    scratch file is only a finding when the branch is the one that brought it in."""
    return [p for p in _git(["diff", "--name-only", "--diff-filter=A", f"{base}...HEAD"]).splitlines() if p]


def findings(paths: list[str]) -> list[str]:
    out = []
    for path in paths:
        if any(path.startswith(d) for d in SCRATCH_DIRS):
            out.append(f"{path}: agent scratch committed by a sweep ({path.split('/')[0]}/ is not repo content)")
        elif ROOT_PY.match(path):
            out.append(f"{path}: a script at the repository root; every script here lives under scripts/ (issue #6563)")
    return out


def report(base: str) -> int:
    paths = added_paths(base)
    found = findings(paths)
    print(f"[lane-scope] {len(paths)} file(s) differ from {base}; {len(found)} outside the lane's scope")
    for finding in found:
        print(f"  {finding}")
    return 0


def check(base: str) -> int:
    found = findings(added_paths(base))
    if not found:
        print(f"[lane-scope] OK - the branch adds nothing outside its scope against {base}")
        return 0
    print(f"[lane-scope] ERROR: {len(found)} finding(s) against {base}")
    for finding in found:
        print(f"  {finding}")
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="gate the scratch a sweep commits into a lane (issue #6563)")
    parser.add_argument("mode", choices=("check", "report"))
    parser.add_argument("--base", default="origin/main", help="the ref the branch is compared against")
    args = parser.parse_args()
    try:
        return report(args.base) if args.mode == "report" else check(args.base)
    except RuntimeError as exc:
        print(f"[lane-scope] ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
