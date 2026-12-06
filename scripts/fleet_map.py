#!/usr/bin/env python3
"""The fleet ownership map, derived from the tree (issue #6213).

`make check-fleet-roster` is a SUBSET check: it only proves that a manifest profile's name appears
somewhere in the ARCHITECTURE roster table. Nothing in the repository answers "which lane owns this
gate, this script, this CI leg?" — at `origin/main` `1d48a5b54` only three of the workflow files name
a Hermes profile at all, and the collaboration edges in the docs are hand-typed prose.

This module derives the map from the tree, and only from the tree (CI has no live profiles, issue
#928):

    lanes      every profile in `agents/manifest.json`, with its rule flags
    entry points  the `make` targets the lane's own SOUL.md or skill name, intersected with the
                  target roster `make check-wiring` projects (`make -qp`, never a line regex)
    gates      those entry points that are `## CI:` gates in `mk/gates.mk`
    producers  `scripts/*.py` that name the lane or its skill directory
    CI legs    `.github/workflows/*.yml` that name the lane
    handoffs   the `-> ` edges in the SOP's `## Handoffs` table

`make fleet-map-report` prints the map and exits 0 whatever it finds; `make check-fleet-map` exits 1
when a manifest lane owns no make target at all, when a fleet document cites a `make` target the
Makefile does not define, or when a workflow dispatches a profile that is not in the manifest.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.targets_coverage import makefile_targets  # noqa: E402  the same projection check-wiring uses

MANIFEST = ROOT / "agents" / "manifest.json"
PROFILE_RE = re.compile(r"llgenie-[A-Za-z0-9][A-Za-z0-9-]*")
#: `make <target>` in prose. Backticks are required so that English ("make the fix", "make targets")
#: is not read as a target, and the token must start with a letter or digit: a citation such as
#: `make -n ci-unit` names a flag, not a target.
MAKE_RE = re.compile(r"`make ([A-Za-z0-9][A-Za-z0-9_.-]*)`")
#: The gates `mk/gates.mk` declares as CI gates.
CI_GATE_LINE = re.compile(r"^([A-Za-z0-9_.-]+): ## CI:", re.M)
#: A dispatch leg: a workflow that names the profile it runs a Hermes lane under.
DISPATCH_RE = re.compile(r"(?:hermes\s+-p\s+|PROFILE=|profile:\s*)(llgenie-[A-Za-z0-9-]+)")
#: A handoff row in the SOP: `| From | To | the artifact | the gate |`. The lane names in the table
#: are prose ("planner", "business analyst / product manager"), so each cell is resolved against the
#: manifest rather than matched verbatim.
HANDOFF_ROW = re.compile(r"^\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|", re.M)
#: The fleet documents whose `make` citations must be real.
FLEET_DOCS = ("docs/FLEET-SOP.md", "docs/BOT-FLEET.md", "docs/ARCHITECTURE.md")


def manifest_profiles(root: Path) -> dict[str, list[str]]:
    """profile name -> its rule flags, straight from agents/manifest.json."""
    data = json.loads((root / "agents" / "manifest.json").read_text(encoding="utf-8"))
    profiles = data.get("profiles", [])
    if not profiles:
        raise ValueError("agents/manifest.json declares no profiles")
    out: dict[str, list[str]] = {}
    for item in profiles:
        name = str(item["name"])
        out[name] = sorted(str(flag) for flag in item.get("rules", []))
    return out


def lane_instruction_files(root: Path) -> dict[str, list[Path]]:
    """Every instruction file a lane owns in the tree: its SOUL plus every SKILL.md under it."""
    out: dict[str, list[Path]] = {}
    agents = root / "agents"
    for profile in manifest_profiles(root):
        lane = agents / profile
        if not lane.is_dir():
            continue
        files = []
        soul = lane / "SOUL.md"
        if soul.exists():
            files.append(soul)
        files.extend(sorted(lane.rglob("SKILL.md")))
        out[profile] = files
    return out


def lane_targets(root: Path) -> dict[str, set[str]]:
    """The make targets each lane names in its own instructions."""
    known = makefile_targets(root)
    out: dict[str, set[str]] = {}
    for profile, files in lane_instruction_files(root).items():
        targets: set[str] = set()
        for path in files:
            for target in MAKE_RE.findall(path.read_text(encoding="utf-8")):
                if target in known:
                    targets.add(target)
        out[profile] = targets
    return out


def ci_gates(root: Path) -> set[str]:
    """Targets declared in mk/gates.mk with a `## CI:` help line."""
    gates_mk = root / "mk" / "gates.mk"
    if not gates_mk.exists():
        return set()
    return set(CI_GATE_LINE.findall(gates_mk.read_text(encoding="utf-8")))


def workflow_legs(root: Path) -> dict[str, list[str]]:
    """profile -> the workflow files that name it (prose mention or dispatch)."""
    out: dict[str, list[str]] = {}
    for path in sorted((root / ".github" / "workflows").glob("*.yml")):
        for profile in set(PROFILE_RE.findall(path.read_text(encoding="utf-8"))):
            out.setdefault(profile, []).append(path.name)
    return out


def dispatch_legs(root: Path) -> dict[str, list[str]]:
    """profile -> the workflows that actually run it (`hermes -p <p>`, `PROFILE=<p>`, `profile: <p>`).

    A comment naming a lane is not a dispatch: `fleet-sync-runner.yml` mentions the
    `llgenie-fleet-sync-tick` host clock in its header without running it, and the gate must not
    confuse the two (issue #6213).
    """
    out: dict[str, list[str]] = {}
    for path in sorted((root / ".github" / "workflows").glob("*.yml")):
        for profile in set(DISPATCH_RE.findall(path.read_text(encoding="utf-8"))):
            out.setdefault(profile, []).append(path.name)
    return out


def producer_scripts(root: Path) -> dict[str, list[str]]:
    """profile -> the scripts under scripts/ that name that lane or its skill directory."""
    out: dict[str, list[str]] = {}
    scripts_dir = root / "scripts"
    for path in sorted(scripts_dir.glob("*.py")):
        text = path.read_text(encoding="utf-8", errors="replace")
        for profile in set(PROFILE_RE.findall(text)):
            out.setdefault(profile, []).append(path.name)
    return out


def handoffs(root: Path) -> list[tuple[str, str, str]]:
    """(from, what, to) edges taken from the SOP's Handoffs table.

    The table names lanes in prose ("planner", "business analyst / product manager"), so each side is
    resolved against the manifest: a cell matches a lane when it contains the lane's short name, its
    spaced spelling, or a known alias for it. A cell that resolves to nothing is not a lane edge.
    """
    sop = root / "docs" / "FLEET-SOP.md"
    if not sop.exists():
        return []
    text = sop.read_text(encoding="utf-8")
    section = text.split("## Handoffs", 1)
    if len(section) < 2:
        return []
    body = section[1].split("\n## ", 1)[0]
    profiles = sorted(manifest_profiles(root))
    edges: list[tuple[str, str, str]] = []
    for m in HANDOFF_ROW.finditer(body):
        for frm in resolve_lane(m.group(1), profiles):
            for to in resolve_lane(m.group(2), profiles):
                if frm != to:
                    edges.append((frm, m.group(3), to))
    return edges


#: The prose the SOP uses for lanes whose manifest short name reads differently.
LANE_ALIASES = {
    "reviewer": "pr-reviever",
    "review": "pr-reviever",
    "business analyst": "business-analyst",
    "implementer": "issse-implementer",
    "merge lane": "pr-merge-conflict",
    "merge conflict": "pr-merge-conflict",
    "status keeper": "status-keeper",
    "docs lane": "documentation-maintainer",
    "engine improver": "engine-improver",
    "ci pipelines": "ci-pipelines-maintainer",
}


def resolve_lane(cell: str, profiles: list[str]) -> list[str]:
    """Every manifest lane a prose cell refers to."""
    cell = cell.lower()
    out = []
    for profile in profiles:
        short = profile[len("llgenie-"):]
        variants = {short, short.replace("-", " ")}
        variants |= {alias for alias, target in LANE_ALIASES.items() if target == short}
        if any(variant in cell for variant in variants):
            out.append(profile)
    return out


def fleet_doc_targets(root: Path) -> dict[str, set[str]]:
    """doc path -> the make targets it cites."""
    out: dict[str, set[str]] = {}
    for rel in FLEET_DOCS:
        path = root / rel
        if path.exists():
            out[rel] = set(MAKE_RE.findall(path.read_text(encoding="utf-8")))
    return out


#: A lane row in the SOP's `## The lanes` table: the profile token and the Entry point cell.
SOP_LANE_ROW = re.compile(r"^\|\s*`(llgenie-[A-Za-z0-9-]+)`\s*\|\s*([^|]+?)\s*\|", re.M)
#: How many entry points the generated table shows before collapsing the rest.
ENTRY_POINTS_SHOWN = 4


def render_entry_points(targets: set[str]) -> str:
    """The Entry point cell the SOP must carry for a lane: its derived entry points, in order."""
    shown = sorted(targets)[:ENTRY_POINTS_SHOWN]
    if not shown:
        return "no make entry point yet"
    text = ", ".join(f"`make {target}`" for target in shown)
    extra = len(targets) - len(shown)
    return text if extra <= 0 else f"{text} (+{extra} more)"


def sop_entry_points(root: Path) -> dict[str, str]:
    """profile -> the Entry point cell the SOP's lane table currently carries."""
    sop = root / "docs" / "FLEET-SOP.md"
    if not sop.exists():
        return {}
    return {profile: cell for profile, cell in SOP_LANE_ROW.findall(sop.read_text(encoding="utf-8"))}


def sync_lane_table(root: Path = ROOT) -> int:
    """Rewrite the SOP's Entry point column from the derived map (issue #6213).

    `check-fleet-map` refuses a table that drifted from the map; this target is the way back to
    agreement. Only the Entry point cell is touched — the artifact, the never-does rule and the
    reporting line are prose the lanes own.
    """
    sop = root / "docs" / "FLEET-SOP.md"
    if not sop.exists():
        print("[fleet-map] FAIL docs/FLEET-SOP.md does not exist")
        return 1
    text = sop.read_text(encoding="utf-8")
    derived = lane_targets(root)
    changed = 0
    lines = text.splitlines()
    for index, line in enumerate(lines):
        match = SOP_LANE_ROW.match(line)
        if not match:
            continue
        profile = match.group(1)
        wanted = render_entry_points(derived.get(profile, set()))
        if match.group(2) != wanted:
            lines[index] = f"| `{profile}` | {wanted}{line[match.end(2):]}"
            changed += 1
    sop.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[fleet-map] rewrote {changed} Entry point cell(s) from the derived map (issue #6213)")
    return 0


def census(root: Path = ROOT) -> dict:
    profiles = manifest_profiles(root)
    targets = lane_targets(root)
    gates = ci_gates(root)
    legs = workflow_legs(root)
    dispatched = dispatch_legs(root)
    producers = producer_scripts(root)
    edges = handoffs(root)
    lanes = {}
    for profile in sorted(profiles):
        owned = targets.get(profile, set())
        lanes[profile] = {
            "rules": profiles[profile],
            "entry_points": sorted(owned),
            "gates": sorted(t for t in owned if t in gates),
            "scripts": producers.get(profile, []),
            "ci_legs": legs.get(profile, []),
            "dispatched_by": dispatched.get(profile, []),
            "hands_to": [to for frm, _what, to in edges if frm == profile],
            "receives_from": [frm for frm, _what, to in edges if to == profile],
        }
    return {"lanes": lanes, "handoffs": edges, "gates": sorted(gates)}


def findings(root: Path = ROOT) -> list[dict]:
    out: list[dict] = []

    def add(rule: str, subject: str, detail: str) -> None:
        out.append({"rule": rule, "subject": subject, "detail": detail})

    known = makefile_targets(root)
    data = census(root)
    for profile, lane in data["lanes"].items():
        if not lane["entry_points"]:
            add("no-entry-point", profile,
                "the lane is in agents/manifest.json but names no make target the Makefile defines")
    for doc, cited in fleet_doc_targets(root).items():
        for target in sorted(cited - known):
            add("target-not-defined", f"{doc}: make {target}",
                "the Makefile defines no such target (make -qp is the roster of record)")
    manifest_names = set(manifest_profiles(root))
    for profile, workflows in dispatch_legs(root).items():
        if profile in manifest_names:
            continue
        for workflow in workflows:
            add("unknown-profile", f".github/workflows/{workflow}",
                f"dispatches {profile}, which is not in agents/manifest.json")
    claimed = sop_entry_points(root)
    for profile, cell in claimed.items():
        lane = data["lanes"].get(profile)
        wanted = render_entry_points(set(lane["entry_points"]) if lane else set())
        if cell != wanted:
            add("entry-point-drift", f"docs/FLEET-SOP.md: {profile}",
                f"the lane table claims `{cell}`, the derived map says `{wanted}`; "
                "run make fleet-map-table to regenerate it")
    return out


def print_report(root: Path = ROOT) -> int:
    data = census(root)
    print(f"[fleet-map] {len(data['lanes'])} lane(s) derived from agents/manifest.json")
    for profile, lane in data["lanes"].items():
        rules = ", ".join(lane["rules"]) or "no rule flags"
        entry = ", ".join(lane["entry_points"][:8]) or "NONE"
        more = "" if len(lane["entry_points"]) <= 8 else f" (+{len(lane['entry_points']) - 8} more)"
        gates = ", ".join(lane["gates"][:6]) or "none"
        scripts = ", ".join(lane["scripts"][:6]) or "none"
        legs = ", ".join(lane["ci_legs"]) or "none"
        hands = ", ".join(lane["hands_to"]) or "none"
        print(f"  {profile} [{rules}]: {len(lane['entry_points'])} make entry point(s): {entry}{more}")
        print(f"    gates it owns: {gates}")
        print(f"    scripts it produces: {scripts}")
        print(f"    CI legs naming it: {legs}")
        print(f"    dispatched by: {', '.join(lane['dispatched_by']) or 'none'}")
        print(f"    hands work to: {hands}")
    if data["handoffs"]:
        print(f"[fleet-map] {len(data['handoffs'])} handoff edge(s) from docs/FLEET-SOP.md")
    problems = findings(root)
    if problems:
        print(f"[fleet-map] {len(problems)} finding(s):")
        for item in problems:
            print(f"  [{item['rule']}] {item['subject']}: {item['detail']}")
    return 0


def check(root: Path = ROOT) -> int:
    """0 when the derived map agrees with the tree, 1 naming every way it does not."""
    problems = findings(root)
    if not problems:
        print(f"[fleet-map] OK - {len(census(root)['lanes'])} lane(s) each own at least one make "
              "target, every fleet-doc target is defined, no workflow dispatches an unmanifested "
              "profile (issue #6213)")
        return 0
    for item in problems:
        print(f"[fleet-map] FAIL {item['rule']}: {item['subject']} - {item['detail']}")
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="derive the fleet ownership map from the tree (issue #6213)"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    report = sub.add_parser("report", help="print the derived fleet map and exit 0")
    check_parser = sub.add_parser("check", help="exit 1 when the fleet map disagrees with the tree")
    sync_parser = sub.add_parser("sync-table", help="rewrite the SOP lane table's Entry point column from the derived map")
    report.add_argument("--root", default=str(ROOT))
    check_parser.add_argument("--root", default=str(ROOT))
    sync_parser.add_argument("--root", default=str(ROOT))
    args = parser.parse_args(argv)
    root = Path(args.root)
    if args.command == "report":
        return print_report(root)
    if args.command == "sync-table":
        return sync_lane_table(root)
    return check(root)


if __name__ == "__main__":
    sys.exit(main())
