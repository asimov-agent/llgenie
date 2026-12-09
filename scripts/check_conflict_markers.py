#!/usr/bin/env python3
"""The stray conflict-marker gate (issue #5040): refuse a tracked file that carries a git marker.

`mk/bots.mk` reached `main` (head `eb88b5ec7`) with a line reading
`>>>>>>> 1c88475ea (feat(bots): wire the verdict claim cycle to make targets)` wedged between the
`verify-closure:` target header and its recipe. Nothing rejected it: `lint` checks trailing
newlines and markdown blank lines, `check-file-hygiene` checks runtime artifacts, and a squash
merge can carry a half-resolved conflict into the landed tree, where make then parses the marker as
a rule. A marker in a Makefile is a broken target; a marker in a workflow is a broken step; a marker
in a spec is a spec nobody read.

The gate scans every file git **tracks** and flags a line whose stripped content is exactly a
conflict marker - `<<<<<<<`, `=======`, `>>>>>>>` (with an optional trailing label) - at ANY
indentation (issue #6512), so a marker wedged into a Makefile recipe or a fenced snippet counts.
Prose or code that merely contains the characters on a longer line is not a finding. A lone `=======` line
is not a finding on its own: markdown setext headings underline with `=`, and a real conflict always
brings a chevron. A file with `<<<<<<<` or `>>>>>>>` reports every marker line it carries.

An exception is allowlist-driven and dated, like the hygiene and docs exceptions
(`tests/fixtures/conflict-marker-exceptions.json`): a file that legitimately carries a marker (a
fixture that feeds one to a parser) is recorded with a reason, a date and the issue that decided it.
An exception whose file is no longer tracked, or no longer holds a marker, is STALE and fails.

The merge-time half (issue #5042) reads the PR's own diff: `diff-check` walks the unified patch, tracks
the new-file line number of every added line, and refuses an added marker at any indentation before the squash
can land it. The tree scan above stays the backstop - a marker that reaches `main` through a route the
PR lane did not see is caught by the next unit run.

Usage:
    python3 scripts/check_conflict_markers.py check                 # gate: fail on any marker or stale exception
    python3 scripts/check_conflict_markers.py report                # print the findings, or OK
    python3 scripts/check_conflict_markers.py diff-check --head HEAD --base origin/main
    python3 scripts/check_conflict_markers.py diff-check --diff-file /tmp/pr.diff   # a patch handed in directly
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from proc import run_ok  # noqa: E402  the subprocess policy seam (issue #797)

REPO = Path(__file__).resolve().parent.parent
EXCEPTIONS = REPO / "tests" / "fixtures" / "conflict-marker-exceptions.json"

#: A conflict marker is the whole line: seven chevrons/equals, then an optional label. Leading
#: indentation is allowed (issue #6512): a marker wedged inside a Makefile recipe, a YAML list item
#: or a fenced snippet is just as unresolved as one at column 0. The line must still BE the marker -
#: `<<<<<<<` inside a sentence or a string literal is content, not an unresolved merge.
MARKER = re.compile(r"^\s*(<<<<<<<|=======|>>>>>>>)(?: .*)?$")
CHEVRON = re.compile(r"^\s*<<<<<<<|^\s*>>>>>>>")


def tracked_files() -> list[str]:
    """Every path git tracks in this checkout."""
    out = run_ok(["git", "ls-files"], cwd=str(REPO))
    if out.returncode != 0:
        return []
    return [p for p in out.stdout.splitlines() if p.strip()]


def load_exceptions() -> dict[str, dict]:
    if not EXCEPTIONS.exists():
        return {}
    try:
        data = json.loads(EXCEPTIONS.read_text())
    except json.JSONDecodeError:
        return {}
    return {e["path"]: e for e in data.get("exceptions", []) if e.get("path")}


def scan(path: str) -> tuple[list[int], bool]:
    """The 1-indexed conflict-marker lines of `path` and whether any of them is a chevron. Binary
    files are skipped. Indentation does not excuse a marker (issue #6512); a line of exactly seven
    equals under a non-blank line is a markdown setext heading and is not a marker."""
    file = REPO / path
    if not file.is_file():
        return [], False
    try:
        text = file.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return [], False
    lines = text.splitlines()
    found: list[int] = []
    for i, line in enumerate(lines, start=1):
        if MARKER.match(line):
            found.append(i)
    return found, any(CHEVRON.match(lines[i - 1]) for i in found)


def findings() -> list[str]:
    """One finding per marker-bearing tracked file that is not on the dated allowlist, plus every
    stale exception (its file is gone, or no longer holds a marker)."""
    exceptions = load_exceptions()
    out = []
    for path in tracked_files():
        lines, chevron = scan(path)
        if not lines:
            if path in exceptions:
                out.append(f"{path}: allowlisted exception is stale - the file no longer carries "
                           f"a conflict marker (recorded for {exceptions[path].get('reason', '')})")
            continue
        if path in exceptions or not chevron:
            # A lone `=======` is a setext heading, not a conflict: a real one brings a chevron.
            continue
        where = ", ".join(str(n) for n in lines)
        out.append(f"{path}: conflict marker on line(s) {where}")
    return out


def diff_findings(diff: str) -> list[str]:
    """One finding per added diff line that is a conflict marker at column 0, naming file and line.

    The unified diff is walked hunk by hunk: the `+++ b/<path>` header sets the file and the
    `@@ -a,b +c,d @@` header seeds the new-file line counter, so the reported number is the line the
    marker would land on in the landed file, not a diff offset. The same rule as the tree scan applies:
    a marker needs a chevron in the same file (a bare `=======` is a setext heading), and the dated
    allowlist exempts a fixture that legitimately carries one.
    """
    exceptions = load_exceptions()
    path: str | None = None
    new_line = 0
    added: dict[str, list[tuple[int, str]]] = {}
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            path = line[6:].strip()
            new_line = 0
            continue
        if line.startswith("@@"):
            match = re.search(r"\+(\d+)", line)
            new_line = int(match.group(1)) - 1 if match else 0
            continue
        if line.startswith("+") and not line.startswith("+++"):
            new_line += 1
            if MARKER.match(line[1:]):
                added.setdefault(path or "", []).append((new_line, line[1:]))
        elif line.startswith(" "):
            new_line += 1
    out = []
    for file, markers in added.items():
        if file in exceptions or not any(CHEVRON.match(text) for _, text in markers):
            continue
        out.append(f"{file} line(s) {', '.join(str(n) for n, _ in markers)} add a git conflict marker")
    return out


def diff_check(head: str, base: str, diff_text: str | None = None) -> int:
    """Refuse a PR whose own diff adds a marker, before it can land (issue #5042).

    `diff_text` lets a caller (or a test) hand the patch in directly; otherwise the diff is read from
    git between `base` and `head`.
    """
    if diff_text is None:
        if head == base:
            print("[conflict-markers-diff] OK - no diff to read on this run")
            return 0
        out = run_ok(["git", "diff", base, head], cwd=str(REPO))
        if out.returncode != 0:
            print(f"[conflict-markers-diff] FAIL - cannot read the diff {base}..{head}: {out.stderr.strip()}")
            return 1
        diff_text = out.stdout
    found = diff_findings(diff_text)
    if not found:
        print("[conflict-markers-diff] OK - the diff adds no git conflict marker")
        return 0
    print(f"[conflict-markers-diff] FAIL - {len(found)} added marker line(s):")
    for line in found:
        print(f"  {line}")
    print("Fix: resolve the conflict and commit the resolved file; the merge must not carry a marker.")
    return 1


def check() -> int:
    found = findings()
    if not found:
        print("[conflict-markers] OK — no tracked file carries a git conflict marker")
        return 0
    print(f"[conflict-markers] FAIL — {len(found)} file(s) carry a conflict marker:")
    for line in found:
        print(f"  {line}")
    print("Fix: resolve the conflict and commit the resolved file; a marker must never reach main.")
    return 1


def report() -> int:
    found = findings()
    if not found:
        print("[conflict-markers] OK — no tracked file carries a git conflict marker")
        return 0
    for line in found:
        print(line)
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("check", "report", "diff-check"), default="check", nargs="?")
    parser.add_argument("--head", default="HEAD", help="the PR head ref for diff-check")
    parser.add_argument("--base", default="origin/main", help="the base ref for diff-check")
    parser.add_argument("--diff-file", help="read the unified patch from this file instead of git")
    args = parser.parse_args(argv)
    if args.action == "diff-check":
        text = Path(args.diff_file).read_text() if args.diff_file else None
        return diff_check(args.head, args.base, text)
    return check() if args.action == "check" else report()


if __name__ == "__main__":
    sys.exit(main())
