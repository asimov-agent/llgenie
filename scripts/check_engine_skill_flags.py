#!/usr/bin/env python3
"""Fail when an engine skill documents a launch flag the generated params never emit (issue #242).

`skills/engines/<id>/SKILL.md` is the single source of truth for how an engine is launched, and
`make check-engine-params` only proves the committed params match what the skill's FRONT MATTER
generates. It says nothing about the prose a reviewer reads: a flag documented under
`## Hardware parameters` can be silently absent from every rendered launch. Measured on main
(68d666dd0) six skills documented 22 such flags and 21 of them appeared nowhere in
`containers/engines/params/*.json`.

The contract this gate enforces: every `--flag` documented inside a section whose heading names
`Hardware parameters` or `Fork-only` must be either (a) emitted by the committed params of at
least one backend variant of that engine, or (b) declared `(operator-only)` on the line that
documents it. There is no third state.

Commands:
  check  [--root DIR] [--engine ID]   exit 1 with one finding per drifted flag
  report [--root DIR]                 print the census, exit 0

Stdlib only, like scripts/check_workflows.py: ci-unit runs it on a bare host.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO_ROOT / "skills" / "engines"
PARAMS_DIR = REPO_ROOT / "containers" / "engines" / "params"

#: Sections that document how the engine is launched for THIS hardware. A flag documented
#: anywhere else (an upstream example, a manual run in an issue quote) is not this contract.
DOC_HEADING = re.compile(r"^##+ .*(Hardware parameters|Fork-only)", re.M)
#: A flag introduced by an opening backtick, with or without its argument after it.
FLAG = re.compile(r"`(--[A-Za-z0-9][A-Za-z0-9_-]*)")
#: The exemption, spelled the same way every skill spells it.
OPERATOR_ONLY = re.compile(r"\(\s*operator[- ]only", re.IGNORECASE)
#: The fields of a generated variant that carry the launch the container actually runs.
LAUNCH_KEYS = ("pre_launch", "launch", "post_launch", "env", "run_args")


def doc_sections(text: str) -> list[tuple[str, list[str]]]:
    """(heading, groups) for every 'Hardware parameters' / 'Fork-only' section of a skill body.

    A group is one bullet and its indented continuation lines, or one standalone line: the unit a
    reader documents a launch flag in, and the unit an `(operator-only)` declaration applies to.
    """
    body = text.split("---", 2)[-1]
    sections: list[tuple[str, list[str]]] = []
    heading: str | None = None
    groups: list[str] = []
    for line in body.splitlines():
        if line.startswith("#"):
            if heading is not None:
                sections.append((heading, groups))
            if DOC_HEADING.match(line):
                heading, groups = line, []
            else:
                heading, groups = None, []
        elif heading is None or not line.strip():
            continue
        elif line.startswith("- "):
            groups.append(line)
        elif line[:1].isspace() and groups:
            groups[-1] += "\n" + line
        else:
            groups.append(line)
    if heading is not None:
        sections.append((heading, groups))
    return sections


def documented_flags(skill_path: Path) -> list[tuple[str, str, bool]]:
    """(flag, bullet, exempt) for every flag the skill documents as part of its hardware launch.

    A flag is exempt when `(operator-only)` appears in the bullet (or line) that documents it, or on
    the heading of the section that documents it - the two places a reader can honestly declare it.
    """
    out: list[tuple[str, str, bool]] = []
    seen: set[str] = set()
    for heading, groups in doc_sections(skill_path.read_text()):
        heading_exempt = bool(OPERATOR_ONLY.search(heading))
        for group in groups:
            for flag in FLAG.findall(group):
                if flag in seen:
                    continue
                seen.add(flag)
                out.append((flag, group, heading_exempt or bool(OPERATOR_ONLY.search(group))))
    return out


def emitted_flags(params_path: Path) -> set[str]:
    """Every flag the generated params pass, across every backend variant."""
    if not params_path.is_file():
        return set()
    emitted: set[str] = set()
    try:
        data = json.loads(params_path.read_text())
    except (ValueError, OSError):
        return set()
    for variant in (data.get("variants") or {}).values():
        for key in LAUNCH_KEYS:
            value = variant.get(key)
            if value is None:
                continue
            blob = " ".join(value) if isinstance(value, list) else str(value)
            emitted.update(re.findall(r"--[A-Za-z0-9][A-Za-z0-9_-]*", blob))
    return emitted


def findings(root: Path, engine: str | None = None) -> list[str]:
    """One finding per documented flag that the params never emit and the skill never exempts."""
    out: list[str] = []
    for skill_dir in sorted((root / "skills" / "engines").iterdir()):
        skill_path = skill_dir / "SKILL.md"
        if not skill_path.is_file():
            continue
        if engine and skill_dir.name != engine:
            continue
        emitted = emitted_flags(root / "containers" / "engines" / "params" / f"{skill_dir.name}.json")
        for flag, _line, exempt in documented_flags(skill_path):
            if flag in emitted or exempt:
                continue
            out.append(f"{skill_dir.name}: {flag} is documented in its hardware section but never "
                       f"emitted by containers/engines/params/{skill_dir.name}.json "
                       f"(emit it, or mark the line or the section heading `(operator-only)`)")
    return out


def census(root: Path) -> list[tuple[str, str, str]]:
    rows = []
    for skill_dir in sorted((root / "skills" / "engines").iterdir()):
        skill_path = skill_dir / "SKILL.md"
        if not skill_path.is_file():
            continue
        emitted = emitted_flags(root / "containers" / "engines" / "params" / f"{skill_dir.name}.json")
        for flag, _line, exempt in documented_flags(skill_path):
            rows.append((skill_dir.name, flag, "emitted" if flag in emitted
                        else "operator-only" if exempt else "MISSING"))
    return rows


def check(root: Path, engine: str | None = None) -> int:
    """Exit 1 with one finding per drifted flag; exit 0 when every documented flag is accounted for."""
    found = findings(root, engine)
    if not found:
        rows = census(root)
        print(f"[engine-skill-flags] OK: {len(rows)} documented flags, every one emitted or "
              f"marked operator-only (issue #242)")
        return 0
    for line in found:
        print(f"[engine-skill-flags] DRIFT: {line}", file=sys.stderr)
    print(f"[engine-skill-flags] {len(found)} documented flag(s) the params never emit (issue #242)",
          file=sys.stderr)
    return 1


def report(root: Path) -> int:
    rows = census(root)
    for name, flag, state in rows:
        print(f"[engine-skill-flags] {name} {flag}: {state}")
    print(f"[engine-skill-flags] {len(rows)} documented flags: "
          f"{sum(1 for _, _, s in rows if s == 'emitted')} emitted, "
          f"{sum(1 for _, _, s in rows if s == 'operator-only')} operator-only, "
          f"{sum(1 for _, _, s in rows if s == 'MISSING')} missing")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("command", choices=("check", "report"), help="check fails on drift, report prints it")
    parser.add_argument("--root", default=str(REPO_ROOT), help="repository root (default: this repo)")
    parser.add_argument("--engine", help="check one engine skill only")
    args = parser.parse_args(argv)

    root = Path(args.root)
    if args.command == "report":
        return report(root)
    return check(root, args.engine)


if __name__ == "__main__":
    sys.exit(main())
