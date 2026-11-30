#!/usr/bin/env python3
"""Re-tick a stale acceptance proof onto the head where its command still passes.

A `(proven: <command> rc=<n> <sha>)` marker stays valid when <sha> is the
measured head or an ancestor of it (issue #3108). A later push that is not a
descendant of that sha makes `scope` red with `tick-stale-head-unflagged`
(issue #3357). This helper does not weaken that rule. It rewrites a stale
sha to the head the same command was just re-run against, and only when that
command exits with the recorded rc. The commit made on top of that head then
has the named sha as an ancestor, which is what the gate already accepts.

The default is a dry run. `--apply` rewrites the body file. Nothing here
commits, pushes, merges, or edits a pull request.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

PROVEN = re.compile(r"\(proven:\s*(.*?)\)\s*$")
SHA = re.compile(r"\b([0-9a-f]{7,40})\b")
RC = re.compile(r"\brc(?:\s*=\s*|\s+)(\S+)")
RUN = re.compile(r"\brun\s*=\s*\d+\b", re.IGNORECASE)
SECTION = "Acceptance criteria"


def _section(body: str) -> str:
    lines = body.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.startswith("## ") and line[3:].strip() == SECTION:
            start = i + 1
            break
    if start is None:
        return ""
    end = len(lines)
    for i in range(start, len(lines)):
        if lines[i].startswith("## "):
            end = i
            break
    return "\n".join(lines[start:end])


def _ancestor(older: str, newer: str, cwd: Path) -> bool:
    if not older or not newer:
        return False
    proc = subprocess.run(  # proc-allow: merge-base non-zero means not an ancestor
        ["git", "merge-base", "--is-ancestor", f"{older}^{{commit}}", f"{newer}^{{commit}}"],
        cwd=cwd, capture_output=True,
    )
    return proc.returncode == 0


def classify(shas: set[str], head: str, is_ancestor) -> str:
    """current, ancestor, stale, or none. A non-ancestor stays stale (#3357)."""
    if not shas:
        return "none"
    if any(head.startswith(s) or s.startswith(head) for s in shas):
        return "current"
    if any(is_ancestor(s, head) for s in shas):
        return "ancestor"
    return "stale"


def _command_and_rc(proven: str) -> tuple[str, str] | None:
    if RUN.search(proven):
        return None
    match = RC.search(proven)
    if not match or not SHA.search(proven):
        return None
    command = proven[: match.start()].strip(" ·,")
    if not command:
        return None
    return command, match.group(1).rstrip(").,")


def _run(command: str, cwd: Path) -> int:
    proc = subprocess.run(command.split(), cwd=cwd, capture_output=True)  # proc-allow: the recorded command's exit code is the verdict
    return proc.returncode


def rewrite(body: str, head: str, is_ancestor, run) -> tuple[str, list[str]]:
    """Return the rewritten body and one verdict line per proven checkbox.

    `run(command, recorded_rc) -> bool` is the only thing allowed to approve a
    rewrite. A marker with only a run id is left as SKIP.
    """
    lines = body.splitlines()
    in_section = False
    out: list[str] = []
    verdicts: list[str] = []
    item = 0
    for line in lines:
        if line.startswith("## ") and line[3:].strip() == SECTION:
            in_section = True
            out.append(line)
            continue
        if in_section and line.startswith("## "):
            in_section = False
        if not in_section or not line.lstrip().startswith("- ["):
            out.append(line)
            continue
        match = PROVEN.search(line)
        if not match:
            out.append(line)
            continue
        item += 1
        proven = match.group(1)
        shas = {m.group(1) for m in SHA.finditer(proven)}
        kind = classify(shas, head, is_ancestor)
        if kind in ("current", "ancestor", "none"):
            verdicts.append(f"{kind.upper()} item {item}")
            out.append(line)
            continue
        parsed = _command_and_rc(proven)
        if parsed is None:
            verdicts.append(f"SKIP item {item} run-id-or-no-command")
            out.append(line)
            continue
        command, rc = parsed
        if not run(command, rc):
            verdicts.append(f"KEPT item {item} command-failed {command}")
            out.append(line)
            continue
        new_proven = proven
        for sha in sorted(shas, key=len, reverse=True):
            new_proven = re.sub(rf"\b{re.escape(sha)}\b", head, new_proven)
        verdicts.append(f"RETICK item {item} {command} -> {head[:12]}")
        out.append(line[: match.start(1)] + new_proven + line[match.end(1):])
    return "\n".join(out) + ("\n" if body.endswith("\n") else ""), verdicts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--body", type=Path, required=True)
    ap.add_argument("--head", required=True)
    ap.add_argument("--repo", type=Path, default=Path.cwd())
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    text = args.body.read_text()
    if not _section(text):
        print("[acceptance-head-flag] no ## Acceptance criteria section")
        return 2

    def run(command: str, rc: str) -> bool:
        try:
            recorded = int(rc)
        except ValueError:
            return False
        return _run(command, args.repo) == recorded

    new, verdicts = rewrite(text, args.head, lambda a, b: _ancestor(a, b, args.repo), run)
    for line in verdicts:
        print(f"[acceptance-head-flag] {line}")
    if not verdicts:
        print("[acceptance-head-flag] NONE")
    if args.apply and new != text:
        args.body.write_text(new)
        print(f"[acceptance-head-flag] WROTE {args.body}")
    elif args.apply:
        print("[acceptance-head-flag] UNCHANGED")
    else:
        print("[acceptance-head-flag] DRY-RUN")
    return 0


if __name__ == "__main__":
    sys.exit(main())
