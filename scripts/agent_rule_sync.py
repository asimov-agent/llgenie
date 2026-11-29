#!/usr/bin/env python3
"""Copy AGENTS.md into each llgenie profile and refresh a soul that would not shrink.

The repository AGENTS.md is the rulebook. A profile home that lacks it, or that
carries a different copy, is stale. SOUL.md is copied from agents/<profile>/SOUL.md
only when every non-empty live line is still in the tree file. A live line the
tree lacks is refused. Skill files are never touched, and this never passes
--force to the profile sync.

The default is a dry run. APPLY writes the files.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def profiles(root: Path) -> list[str]:
    data = json.loads((root / "agents" / "manifest.json").read_text())
    return [item["name"] for item in data["profiles"] if item["name"].startswith("llgenie-")]


def drops_lines(tree: str, live: str) -> bool:
    """True when a non-empty live line is absent from the tree text."""
    tree_lines = {line for line in tree.splitlines() if line.strip()}
    live_lines = {line for line in live.splitlines() if line.strip()}
    return bool(live_lines - tree_lines)


def plan(root: Path, dest: Path) -> list[str]:
    """One verdict line per profile, for AGENTS.md and for SOUL.md."""
    agents = (root / "AGENTS.md").read_text()
    lines: list[str] = []
    for name in profiles(root):
        home = dest / name
        agents_path = home / "AGENTS.md"
        if not agents_path.exists():
            lines.append(f"AGENTS-MISSING {name}")
        elif agents_path.read_text() == agents:
            lines.append(f"AGENTS-SAME {name}")
        else:
            lines.append(f"AGENTS-DIFF {name}")
        soul_tree = root / "agents" / name / "SOUL.md"
        soul_live = home / "SOUL.md"
        if not soul_tree.exists():
            lines.append(f"SOUL-NO-TREE {name}")
            continue
        if not soul_live.exists():
            lines.append(f"SOUL-MISSING {name}")
            continue
        tree_text = soul_tree.read_text()
        live_text = soul_live.read_text()
        if live_text == tree_text:
            lines.append(f"SOUL-SAME {name}")
        elif drops_lines(tree_text, live_text):
            lines.append(f"SOUL-REFUSED {name}")
        else:
            lines.append(f"SOUL-BEHIND {name}")
    return lines


def apply(root: Path, dest: Path, verdicts: list[str]) -> list[str]:
    """Write AGENTS.md wherever it differs, and a soul only when it is behind or missing."""
    agents = (root / "AGENTS.md").read_text()
    wrote: list[str] = []
    for line in verdicts:
        kind, name = line.split(" ", 1)
        home = dest / name
        home.mkdir(parents=True, exist_ok=True)
        if kind in ("AGENTS-MISSING", "AGENTS-DIFF"):
            (home / "AGENTS.md").write_text(agents)
            wrote.append(f"WROTE {home / 'AGENTS.md'}")
        if kind in ("SOUL-MISSING", "SOUL-BEHIND"):
            text = (root / "agents" / name / "SOUL.md").read_text()
            (home / "SOUL.md").write_text(text)
            wrote.append(f"WROTE {home / 'SOUL.md'}")
    return wrote


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    ap.add_argument("--dest", type=Path, default=Path.home() / ".hermes" / "profiles")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    if not (args.root / "AGENTS.md").exists():
        print("[agent-rule-sync] no AGENTS.md")
        return 2
    verdicts = plan(args.root, args.dest)
    for line in verdicts:
        print(f"[agent-rule-sync] {line}")
    if not verdicts:
        print("[agent-rule-sync] NONE")
    refused = [line for line in verdicts if line.startswith("SOUL-REFUSED")]
    if args.apply:
        for line in apply(args.root, args.dest, verdicts):
            print(f"[agent-rule-sync] {line}")
        if refused:
            print("[agent-rule-sync] REFUSED")
            return 1
        print("[agent-rule-sync] APPLIED")
    else:
        print("[agent-rule-sync] DRY-RUN")
    return 0


if __name__ == "__main__":
    sys.exit(main())
