"""Measure the instruction corpus against its budget (issue #6205).

The agent instruction corpus is the thing every lane reads before it does
anything, so it has a hard ceiling: `AGENTS.md` stays under `AGENTS_MAX_BYTES`,
every `agents/<profile>/SOUL.md` stays under `SOUL_MAX_LINES`, and every
profile `SKILL.md` stays under `SKILL_MAX_CHARS` (the cap `scripts/check_agent_profiles.py`
already ratchets). A corpus that is already over budget at the moment this gate
lands is grandfathered in `data/agents-budget-baseline.json` so an open lane
still greens; the ratchet means a grandfathered file may only shrink, and a
file that crosses its budget for the first time is RED.

`make agents-budget-report` prints the census and always exits 0.
`make check-agents-budget` fails on a new over-budget file or on growth past the
recorded baseline.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

AGENTS_MAX_BYTES = 20_000
SOUL_MAX_LINES = 40
SKILL_MAX_CHARS = 100_000
BASELINE = "data/agents-budget-baseline.json"


def measure(root: pathlib.Path) -> list[dict]:
    """Every instruction file the budget covers, with what it measures."""
    files = []
    agents_md = root / "AGENTS.md"
    if agents_md.is_file():
        text = agents_md.read_text(encoding="utf-8")
        files.append({"file": "AGENTS.md", "kind": "agents-md",
                      "bytes": len(text.encode()), "lines": len(text.splitlines()),
                      "limit": AGENTS_MAX_BYTES, "unit": "bytes"})
    for soul in sorted(root.glob("agents/*/SOUL.md")):
        text = soul.read_text(encoding="utf-8")
        files.append({"file": str(soul.relative_to(root)), "kind": "soul",
                      "lines": len(text.splitlines()),
                      "bytes": len(text.encode()), "limit": SOUL_MAX_LINES, "unit": "lines"})
    for skill in sorted(root.glob("agents/*/skills/*/SKILL.md")):
        text = skill.read_text(encoding="utf-8")
        files.append({"file": str(skill.relative_to(root)), "kind": "skill",
                      "chars": len(text), "limit": SKILL_MAX_CHARS, "unit": "chars"})
    return files


def measured_of(item: dict) -> int:
    return item["bytes"] if item["unit"] == "bytes" else item["lines"] if item["unit"] == "lines" else item["chars"]


def load_baseline(root: pathlib.Path) -> dict:
    path = root / BASELINE
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, json.JSONDecodeError):
        return {}
    entries = data.get("entries", {}) if isinstance(data, dict) else {}
    return {str(k): int(v) for k, v in entries.items() if isinstance(v, (int, float))}


def findings(root: pathlib.Path) -> list[str]:
    """RED findings: an over-budget file with no baseline, or one that grew."""
    out = []
    baseline = load_baseline(root)
    for item in measure(root):
        value = measured_of(item)
        if value <= item["limit"]:
            continue
        recorded = baseline.get(item["file"])
        if recorded is None:
            out.append(f"{item['file']} is over budget: {value} {item['unit']} "
                       f"against a {item['limit']} {item['unit']} ceiling and it has no "
                       f"baseline row in {BASELINE}")
        elif value > recorded:
            out.append(f"{item['file']} grew past its grandfathered baseline: "
                       f"{value} {item['unit']} now, {recorded} recorded "
                       f"(the ratchet allows only shrinkage)")
    return out


def record(root: pathlib.Path) -> int:
    """Write the grandfathered rows for every file currently over budget."""
    entries = {}
    for item in measure(root):
        value = measured_of(item)
        if value > item["limit"]:
            entries[item["file"]] = value
    path = root / BASELINE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"measured_by": "scripts/agents_budget.py", "entries": entries},
                              indent=2) + "\n", encoding="utf-8")
    print(f"[agents-budget] recorded {len(entries)} grandfathered file(s) in {BASELINE}")
    return 0


def report(root: pathlib.Path) -> int:
    baseline = load_baseline(root)
    over = 0
    for item in measure(root):
        value = measured_of(item)
        tokens = item["chars"] // 4 if item["unit"] == "chars" else item["bytes"] // 4
        if value <= item["limit"]:
            continue
        over += 1
        recorded = baseline.get(item["file"])
        tag = f"grandfathered at {recorded}" if recorded is not None else "no baseline row"
        print(f"[agents-budget] {item['file']}: {value} {item['unit']} "
              f"vs ceiling {item['limit']} {item['unit']} (~{tokens} tokens, {tag})")
    print(f"[agents-budget] {over} file(s) over budget, "
          f"{len(baseline)} grandfathered row(s) in {BASELINE}")
    return 0


def main(argv: list[str]) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=str(pathlib.Path(__file__).resolve().parent.parent))
    parser = argparse.ArgumentParser(description="Measure the instruction corpus against its budget")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("report", parents=[common])
    sub.add_parser("check", parents=[common])
    sub.add_parser("record", parents=[common])
    args = parser.parse_args(argv)
    root = pathlib.Path(args.root)
    if args.cmd == "record":
        return record(root)
    if args.cmd == "report":
        return report(root)
    bad = findings(root)
    if bad:
        for line in bad:
            print(f"[agents-budget] FAIL: {line}")
        print(f"[agents-budget] {len(bad)} violation(s)")
        return 1
    report(root)
    print("[agents-budget] OK - no file grew past its ceiling or its baseline")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
