#!/usr/bin/env python3
"""Audit the root instruction file and the rule files it points at (issue #6204).

AGENTS.md is read by every session, so its size is a cost every lane pays. The instruction-corpus
refactor (umbrella #6203) moves durable topic rules out of it into `agents/rules/<rule>.md` and
leaves a pointer, so a rule dispute has one file to point at. Nothing else measures that shape:
a section can grow back to 500 lines and no gate would notice.

  agents_audit.py report   print the census (root lines/bytes, sections, the largest section,
                           every rule file, every link and whether it resolves) and exit 0
  agents_audit.py check    exit 1 on a finding

A finding is:
- a root section longer than `ROOT_SECTION_MAX_LINES` — the split exists to keep the root file
  scannable, and the measured largest section on the split's base is 159 lines;
- a link from AGENTS.md to `agents/rules/<name>.md` whose file does not exist (a pointer to a
  rule that is not there);
- a file in `agents/rules/` that AGENTS.md never links (an orphan rule no session can reach);
- a rule file with no `# ` heading, i.e. a document that is not addressable as a rule.

Stdlib only, like every other ci-unit gate.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
AGENTS = "AGENTS.md"
RULES_DIR = "agents/rules"
#: Measured on the base of the split (issue #6204): the largest root section is the Git-workflow
#: rule at 159 lines. Anything above this is a section that should have been split out.
ROOT_SECTION_MAX_LINES = 160
RULE_LINK = re.compile(r"\]\((agents/rules/([A-Za-z0-9_-]+\.md))\)")


def _read(root: Path, rel: str) -> str | None:
    path = root / rel
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8", errors="replace")


def _sections(text: str) -> list[tuple[str, int]]:
    lines = text.splitlines()
    heads = [i for i, line in enumerate(lines) if line.startswith("## ")]
    out = []
    for k, i in enumerate(heads):
        end = heads[k + 1] if k + 1 < len(heads) else len(lines)
        out.append((lines[i].strip(), end - i))
    return out


def audit(root: Path) -> list[str]:
    """Every finding about the root file and its rule files, empty when the corpus is sound."""
    text = _read(root, AGENTS)
    if text is None:
        return [f"{AGENTS} is missing - nothing can be audited"]

    findings: list[str] = []
    for heading, length in _sections(text):
        if length > ROOT_SECTION_MAX_LINES:
            findings.append(
                f"root section is {length} lines (limit {ROOT_SECTION_MAX_LINES}): {heading} "
                "- split it into a rule file under agents/rules/ and link it (issue #6204)"
            )

    linked = {name for _, name in RULE_LINK.findall(text)}
    for target in RULE_LINK.findall(text):
        if not (root / target[0]).is_file():
            findings.append(f"AGENTS.md links {target[0]}, which does not exist")

    rules_dir = root / RULES_DIR
    if rules_dir.is_dir():
        for rule in sorted(rules_dir.iterdir()):
            if rule.is_file() and rule.name not in linked:
                findings.append(
                    f"{RULES_DIR}/{rule.name} is linked by no document - AGENTS.md must name it "
                    "for a session to reach the rule"
                )
            body = rule.read_text(encoding="utf-8", errors="replace")
            if not body.splitlines() or not body.splitlines()[0].startswith("# "):
                findings.append(f"{RULES_DIR}/{rule.name} has no `# ` title heading")
    return findings


def report(root: Path) -> int:
    text = _read(root, AGENTS) or ""
    sections = _sections(text)
    largest = max(sections, key=lambda s: s[1]) if sections else ("(none)", 0)
    print(f"[agents-audit] {AGENTS}: {len(text.splitlines())} lines, {len(text.encode())} b, "
          f"{len(sections)} sections, largest section {largest[1]} lines ({largest[0]})")
    rules_dir = root / RULES_DIR
    if rules_dir.is_dir():
        for rule in sorted(rules_dir.iterdir()):
            if rule.is_file():
                body = rule.read_text(encoding="utf-8", errors="replace")
                print(f"[agents-audit] {RULES_DIR}/{rule.name}: "
                      f"{len(body.splitlines())} lines, {len(body.encode())} b, "
                      f"{sum(1 for l in body.splitlines() if l.startswith('### '))} sub-rule(s)")
    for target, name in RULE_LINK.findall(text):
        ok = (root / target).is_file()
        print(f"[agents-audit] link agents/rules/{name} -> {'present' if ok else 'MISSING'}")
    for finding in audit(root):
        print(f"[agents-audit] note: {finding}")
    return 0


def check(root: Path) -> int:
    findings = audit(root)
    if findings:
        print(f"[check-agents-audit] {len(findings)} finding(s):", file=sys.stderr)
        for finding in findings:
            print(f"  {finding}", file=sys.stderr)
        return 1
    text = _read(root, AGENTS) or ""
    print(f"[check-agents-audit] OK: {AGENTS} has {len(_sections(text))} sections, "
          f"none over {ROOT_SECTION_MAX_LINES} lines, and every rule link resolves")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("report", "check"))
    parser.add_argument("--root", default=str(REPO))
    args = parser.parse_args()
    root = Path(args.root)
    return check(root) if args.command == "check" else report(root)


if __name__ == "__main__":
    sys.exit(main())
