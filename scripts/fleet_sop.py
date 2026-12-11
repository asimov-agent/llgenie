#!/usr/bin/env python3
"""The fleet SOP as a gate: the procedure document must match the tree it describes (issue #6212).

`docs/FLEET-SOP.md` is the standard operating procedure for the llgenie fleet: the pipeline a work
item follows, the thirteen lanes, the handoffs between them and the escalation path. A procedure that
no gate reads is prose, and prose drifts: at `origin/main` `a5cf9d606` the collaboration edges in
`docs/ARCHITECTURE.md` were six lines naming twelve lanes, only three of the thirty-nine workflow
files named a Hermes profile, and `grep -ril 'sop' docs agent-wiki` returned nothing.

Five refusals, all deterministic and all hermetic (the tree copy is the only source, because CI has no
live profiles, issue #928):

    sections   the SOP exists and carries its six sections in order, with a `Measured <date>
               against <sha>` line naming the commit its counts come from
    lanes      every profile in `agents/manifest.json` has a row in the lanes table — a SUBSET rule,
               the same shape `make check-fleet-roster` uses (issue #3106): a table that names an
               extra lane is not a defect, a manifest lane missing from it is
    targets    every `make <target>` the SOP names is a target the Makefile actually defines
    links      every relative document link in the SOP resolves to a file in the tree
    reach      `docs/ARCHITECTURE.md` and `README.md` each link the SOP

`make fleet-sop-report` prints the census and exits 0 whatever it finds; `make check-fleet-sop`
exits 1 on any finding. A report that can block is a report nobody runs.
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

from scripts.targets_coverage import makefile_targets  # noqa: E402  the make roster projection check-wiring reads

SOP_PATH = ROOT / "docs" / "FLEET-SOP.md"
MANIFEST = ROOT / "agents" / "manifest.json"
ARCHITECTURE = ROOT / "docs" / "ARCHITECTURE.md"
README = ROOT / "README.md"

#: The sections the SOP must carry, in this order. The pipeline is a sequence, so an
#: out-of-order section is as much a defect as a missing one.
SECTIONS = [
    "The pipeline for one work item",
    "The lanes",
    "Handoffs",
    "Escalation",
    "Where each rule is enforced",
    "Pacing",
]
#: A SOP that states no measured reference is an assertion, not a measurement (issue #6217 is the
#: freshness gate that re-derives the counts; this one only insists the reference is there).
#: The fleet documents share one stamp shape (issue #6217): the ref they were measured against may be
#: named before the sha — `origin/main`, `HEAD`, a lane branch — as long as the sha itself is there.
#: Both spellings are a measurement; a line that names no sha is an assertion. The reader must accept
#: exactly what the writer writes: `scripts/fleet_docs_freshness.py::MEASURE_RE` accepts any backticked
#: ref, and a gate that reads only one of those spellings reddens every lane that stamped the other
#: (issue #6362, nine lanes red on the same assertion).
MEASURED_RE = re.compile(r"Measured \d{4}-\d{2}-\d{2} against (?:`[^`]+` )?`([0-9a-f]{7,40})`")
MAKE_TARGET_RE = re.compile(r"`make ([A-Za-z0-9_.-]+)(?: PROFILE=<p>)?`")
#: `](target)` and `](target#anchor)` — absolute URLs and anchors are nobody's business here.
LINK_RE = re.compile(r"\]\(([^)\s]+)\)")
#: A markdown table row whose first cell is a profile token in backticks.
LANE_ROW_RE = re.compile(r"^\|\s*`(llgenie-[A-Za-z0-9-]+)`", re.M)
#: Every `make` target the Makefile defines, from the same projection `make check-wiring` reads.
TARGET_RULE = "targets"


def manifest_profiles(path: Path) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    names = [str(item["name"]) for item in data.get("profiles", [])]
    if not names:
        raise ValueError(f"{path}: no profiles declared")
    return names


def section_order(text: str) -> list[str]:
    """The SOP's `## ` headings, in the order they appear."""
    return [line.strip()[3:].strip() for line in text.splitlines() if line.startswith("## ")]


def lane_rows(text: str) -> list[str]:
    return [m.group(1) for m in LANE_ROW_RE.finditer(text)]


def cited_targets(text: str) -> list[str]:
    return sorted(set(MAKE_TARGET_RE.findall(text)))


def linked_files(text: str, root: Path) -> list[str]:
    out = []
    for raw in LINK_RE.findall(text):
        target = raw.split("#", 1)[0]
        if not target or target.startswith(("http://", "https://", "mailto:")):
            continue
        # a link inside docs/FLEET-SOP.md is relative to docs/; the repo root is the fallback
        if (root / "docs" / target).exists() or (root / target).exists():
            continue
        out.append(raw)
    return out


def find_violations(root: Path = ROOT, targets: set[str] | None = None) -> list[dict]:
    """Every way the SOP disagrees with the tree, as (rule, subject, detail) findings.

    `targets` lets a caller (or a test) hand in the make roster instead of re-projecting it;
    when it is None the projection `make check-wiring` uses is taken from the tree.
    """
    findings: list[dict] = []

    def add(rule: str, subject: str, detail: str) -> None:
        findings.append({"rule": rule, "subject": subject, "detail": detail})

    sop_path = root / "docs" / "FLEET-SOP.md"
    if not sop_path.exists():
        return [{"rule": "sections", "subject": "docs/FLEET-SOP.md",
                 "detail": "the SOP document does not exist"}]

    sop = sop_path.read_text(encoding="utf-8")
    headings = section_order(sop)
    for section in SECTIONS:
        if section not in headings:
            add("sections", section, f"the SOP has no `## {section}` section")
    if headings[: len(SECTIONS)] != SECTIONS:
        add("sections", "order", f"the six sections appear as {headings[:6]}, not in pipeline order")
    if not MEASURED_RE.search(sop):
        add("sections", "measured", "the SOP names no `Measured <date> against <sha>` reference")

    profiles = manifest_profiles(root / "agents" / "manifest.json")
    rows = lane_rows(sop)
    for profile in profiles:
        if profile not in rows:
            add("lanes", profile, f"`{profile}` is in agents/manifest.json but has no lane row")

    live = set(targets if targets is not None else makefile_targets(root))
    for target in cited_targets(sop):
        if target not in live:
            add(TARGET_RULE, target, f"the SOP cites `make {target}` and the Makefile does not define it")

    for link in linked_files(sop, root):
        add("links", link, f"the SOP links `{link}`, which is not a file in the tree")

    for name, doc in (("docs/ARCHITECTURE.md", root / "docs" / "ARCHITECTURE.md"),
                      ("README.md", root / "README.md")):
        if not doc.exists():
            add("reach", name, f"{name} does not exist")
            continue
        if "FLEET-SOP.md" not in doc.read_text(encoding="utf-8"):
            add("reach", name, f"{name} does not link docs/FLEET-SOP.md")

    return findings


def report(root: Path = ROOT, targets: set[str] | None = None) -> tuple[str, int]:
    findings = find_violations(root, targets)
    sop_path = root / "docs" / "FLEET-SOP.md"
    sop = sop_path.read_text(encoding="utf-8") if sop_path.exists() else ""
    manifest = root / "agents" / "manifest.json"
    profiles = manifest_profiles(manifest) if manifest.exists() else []
    lines = [
        f"[fleet-sop] docs/FLEET-SOP.md: {len(section_order(sop))} section(s), "
        f"{len(lane_rows(sop))} lane row(s), {len(cited_targets(sop))} make target(s) cited",
        f"[fleet-sop] manifest profiles: {len(profiles)}",
    ]
    if findings:
        lines.append(f"[fleet-sop] {len(findings)} finding(s):")
        for item in findings:
            lines.append(f"  {item['rule']}: {item['subject']} — {item['detail']}")
    else:
        lines.append("[fleet-sop] the SOP matches the manifest, the Makefile and the docs")
    return "\n".join(lines), len(findings)


def check(root: Path = ROOT, targets: set[str] | None = None) -> int:
    findings = find_violations(root, targets)
    if not findings:
        print("[fleet-sop] OK — every manifest lane has a row, every cited target exists, "
              "every link resolves, and the reference documents link the SOP")
        return 0
    print(f"[fleet-sop] {len(findings)} finding(s):")
    for item in findings:
        print(f"  {item['rule']}: {item['subject']} — {item['detail']}")
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("report", help="print the fleet SOP census (never fails, issue #6212)")
    sub.add_parser("check", help="fail when the SOP disagrees with the tree (issue #6212)")
    args = parser.parse_args(argv)
    if args.command == "report":
        text, _ = report()
        print(text)
        return 0
    return check()


if __name__ == "__main__":
    sys.exit(main())
