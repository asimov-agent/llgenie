#!/usr/bin/env python3
"""The stray conflict-marker gate (issue #5040): refuse a tracked file that carries a git marker.

`mk/bots.mk` reached `main` (head `eb88b5ec7`) with a line reading
`>>>>>>> 1c88475ea (feat(bots): wire the verdict claim cycle to make targets)` wedged between the
`verify-closure:` target header and its recipe. Nothing rejected it: `lint` checks trailing
newlines and markdown blank lines, `check-file-hygiene` checks runtime artifacts, and a squash
merge can carry a half-resolved conflict into the landed tree, where make then parses the marker as
a rule. A marker in a Makefile is a broken target; a marker in a workflow is a broken step; a marker
in a spec is a spec nobody read.

The gate scans every file git **tracks** and flags a line that is exactly a conflict marker -
`<<<<<<<`, `=======`, `>>>>>>>` (with an optional trailing label) - anchored at column 0, so
indented prose or code that merely contains the characters is not a finding. A lone `=======` line
is not a finding on its own: markdown setext headings underline with `=`, and a real conflict always
brings a chevron. A file with `<<<<<<<` or `>>>>>>>` reports every marker line it carries.

An exception is allowlist-driven and dated, like the hygiene and docs exceptions
(`tests/fixtures/conflict-marker-exceptions.json`): a file that legitimately carries a marker (a
fixture that feeds one to a parser) is recorded with a reason, a date and the issue that decided it.
An exception whose file is no longer tracked, or no longer holds a marker, is STALE and fails.

Usage:
    python3 scripts/check_conflict_markers.py check    # gate: fail on any marker or stale exception
    python3 scripts/check_conflict_markers.py report   # print the findings, or OK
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

#: A conflict marker is the whole line: seven chevrons/equals, then an optional label. Column 0 is
#: the point - an indented `<<<<<<<` inside a string is content, not an unresolved merge.
MARKER = re.compile(r"^(<<<<<<<|=======|>>>>>>>)(?: .*)?$")
CHEVRON = re.compile(r"^<<<<<<<|^>>>>>>>")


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
    files are skipped."""
    file = REPO / path
    if not file.is_file():
        return [], False
    try:
        text = file.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return [], False
    lines = [i for i, line in enumerate(text.splitlines(), start=1) if MARKER.match(line)]
    return lines, any(CHEVRON.match(text.splitlines()[i - 1]) for i in lines)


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
    parser.add_argument("action", choices=("check", "report"), default="check", nargs="?")
    args = parser.parse_args(argv)
    return check() if args.action == "check" else report()


if __name__ == "__main__":
    sys.exit(main())
