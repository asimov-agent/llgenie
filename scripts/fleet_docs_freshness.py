#!/usr/bin/env python3
"""The fleet documents' asserted numbers are re-derived from the tree (issue #6217).

A fleet document that states "13 profiles" or "39 workflows" is making a claim about ONE commit.
`docs/BOT-FLEET.md` asserted a measurement taken against `99077b0ff` and nothing re-checked it; a
profile added to `agents/manifest.json` or a workflow deleted from `.github/workflows/` left the prose
asserting a count the tree no longer supported. AGENTS.md already treats a stale number as a defect
for issues ("An issue's numbers name the commit they were measured on"); this gate applies the same
discipline to the standing fleet documents.

Each fleet document carries:

    Measured <YYYY-MM-DD> against `origin/main` `<sha>`
    <!-- fleet-measure: profiles=13 workflows=39 docs=11 entity-pages=0 -->

`check` re-derives every asserted count from the current tree and fails RED when a claim no longer
matches, or when a fleet document has no measurement line at all. `report` prints the same census and
exits 0 whatever it finds — a report prints, a gate fails.

Stdlib only, no network, exactly like `scripts/check_workflows.py`, so `ci-unit` runs it on a bare
host.

    python3 scripts/fleet_docs_freshness.py check    # exit 1 on any finding
    python3 scripts/fleet_docs_freshness.py report   # print the census, always exit 0
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))  # so `python3 scripts/fleet_docs_freshness.py` can import the helpers

from scripts.targets_coverage import makefile_targets  # noqa: E402  the same projection check-wiring uses

#: The fleet documents the freshness gate owns. Each must state what it measured and when.
FLEET_DOCS = (
    "docs/ARCHITECTURE.md",
    "docs/BOT-FLEET.md",
    "docs/FLEET-SOP.md",
    "docs/BOTS.md",
)

#: `Measured 2026-12-06 against `origin/main` `a5cf9d606`` — the date and the sha it was measured on.
MEASURE_RE = re.compile(r"Measured (\d{4}-\d{2}-\d{2}) against `([^`]+)` `([0-9a-f]{7,40})`")
#: The machine-readable claims: `<!-- fleet-measure: profiles=13 workflows=39 -->`.
CLAIM_RE = re.compile(r"<!--\s*fleet-measure:\s*([^>]+?)\s*-->")

#: Each denominator, and the function that counts it from the tree. `make -qp`, never a line regex
#: (AGENTS.md: targets come from `make -qp`), is what `make check-wiring` uses too.
def profiles(root: Path) -> int:
    data = json.loads((root / "agents" / "manifest.json").read_text(encoding="utf-8"))
    return len(data.get("profiles", []))


def workflows(root: Path) -> int:
    return len(sorted((root / ".github" / "workflows").glob("*.yml")))


def docs_files(root: Path) -> int:
    return len(sorted((root / "docs").glob("*.md")))


def entity_pages(root: Path) -> int:
    return len(sorted((root / "agent-wiki" / "entities").glob("*.md")))


def make_target_count(root: Path) -> int:
    """The make roster, exactly as `make check-wiring` projects it: `make -qp`, never a line regex."""
    try:
        return len(makefile_targets(root))
    except Exception:  # the roster is unreadable on this tree: the gate names it, never guesses it
        return -1


DERIVED = {
    "profiles": profiles,
    "workflows": workflows,
    "docs": docs_files,
    "entity-pages": entity_pages,
    "make-targets": make_target_count,
}

#: The agent image pins the Hermes installer's bytes to a sha256 (issue #2958), and the pin is only
#: re-measured when a lane happens to run `make agent-image-installer-sha`. Measured 2026-12-07, the
#: pin sat against bytes the URL no longer serves and three unrelated lanes went red on `linux / unit`
#: for it (issue #6444). The fleet report reads the pin's own measurement stamp so the drift is visible
#: before a foreign lane trips on it.
AGENT_DOCKERFILE = "containers/agent/Dockerfile"
#: The day the pinned installer bytes were last measured, from the comment above the ARG — which
#: wraps across lines in the Dockerfile, so the match must span whitespace, not just one line.
PIN_STAMP_RE = re.compile(r"Measured[#\s]*(\d{4}-\d{2}-\d{2})\s+against\s+(https?://[^\s`]+)")
#: A pin older than this is a finding: the URL is unversioned, so a week without a re-measure is long
#: enough for an upstream edit to land (issue #6444).
PIN_MAX_AGE_DAYS = 7


def installer_pin(root: Path) -> dict:
    """The agent image's installer pin and the date it was last measured; {} when the file is absent."""
    path = root / AGENT_DOCKERFILE
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8", errors="replace")
    sha = ""
    for line in text.splitlines():
        match = re.search(r'ARG HERMES_INSTALL_SCRIPT_SHA="([0-9a-fA-F]{64})"', line)
        if match:
            sha = match.group(1).lower()
            break
    stamp = PIN_STAMP_RE.search(text)
    return {"sha": sha, "measured": stamp.group(1) if stamp else None,
            "url": stamp.group(2) if stamp else ""}


def pin_findings(root: Path) -> list[str]:
    """A pin with no measurement stamp at all, or an unreadable one (issue #6444).

    Age is deliberately NOT a blocking finding: a cadence warning that reddens every lane's gate
    because nobody re-measured this week would trip exactly the unrelated lanes the report exists
    to spare. The report prints the age; the gate only fails on a pin with no provenance.
    """
    entry = installer_pin(root)
    if not entry:
        return []
    if not entry["sha"]:
        return [f"installer-pin-missing: {AGENT_DOCKERFILE} declares no HERMES_INSTALL_SCRIPT_SHA "
                "(issue #2958)"]
    if not entry["measured"]:
        return [f"installer-pin-unstamped: {AGENT_DOCKERFILE} pins {entry['sha'][:12]} with no "
                f"`Measured <date> against <url>` line; run `make agent-image-installer-sha` and "
                f"stamp the date in the same commit (issue #6444)"]
    try:
        date.fromisoformat(entry["measured"])
    except ValueError:
        return [f"installer-pin-unreadable: {AGENT_DOCKERFILE} stamps the pin as measured on "
                f"{entry['measured']!r}, not an ISO date (issue #6444)"]
    return []


def pin_age_days(root: Path) -> int | None:
    """How many days have passed since the installer pin was last measured; None if unstamped."""
    entry = installer_pin(root)
    if not entry["measured"]:
        return None
    try:
        return (date.today() - date.fromisoformat(entry["measured"])).days
    except ValueError:
        return None


def claims(root: Path) -> list[dict]:
    """Every fleet document's measurement line and its asserted counts."""
    found: list[dict] = []
    for rel in FLEET_DOCS:
        path = root / rel
        if not path.exists():
            found.append({"doc": rel, "measured": None, "sha": None, "claims": {}, "missing": True})
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        measure = MEASURE_RE.search(text)
        claim_block = CLAIM_RE.search(text)
        claims: dict[str, int] = {}
        if claim_block:
            for pair in claim_block.group(1).split():
                key, _, value = pair.partition("=")
                if key in DERIVED and value.isdigit():
                    claims[key] = int(value)
        found.append({
            "doc": rel,
            "measured": measure.group(1) if measure else None,
            "sha": measure.group(3) if measure else None,
            "claims": claims,
            "missing": measure is None,
        })
    return found


def findings(root: Path) -> list[str]:
    out: list[str] = []
    for entry in claims(root):
        if entry["missing"]:
            out.append(f"missing-measurement: {entry['doc']} carries no `Measured <date> against <sha>` line (issue #6217)")
        if not entry["claims"]:
            out.append(f"missing-claims: {entry['doc']} states no `<!-- fleet-measure: ... -->` counts to check (issue #6217)")
        for key, asserted in entry["claims"].items():
            derived = DERIVED[key](root)
            if derived < 0:
                out.append(f"unreadable-denominator: {key} could not be derived from the tree")
            elif derived != asserted:
                out.append(
                    f"stale-count: {entry['doc']} asserts {key}={asserted}, the tree says {derived} "
                    f"(measured at {entry['sha'] or 'no sha named'})"
                )
    out.extend(pin_findings(root))
    return out


def report(root: Path) -> str:
    lines = [f"[fleet-docs-freshness] {len(FLEET_DOCS)} fleet document(s), census from the current tree"]
    for key in DERIVED:
        lines.append(f"  {key}: {DERIVED[key](root)}")
    pin = installer_pin(root)
    if pin:
        age = pin_age_days(root)
        stamp = f"{pin['measured']} ({age} day(s) ago)" if age is not None else "NO MEASUREMENT STAMP"
        lines.append(f"  installer pin: {pin['sha'][:16]} measured {stamp} against {pin['url'] or 'no url named'}")
        if age is not None and age > PIN_MAX_AGE_DAYS:
            lines.append(f"  - installer-pin-aged: {AGENT_DOCKERFILE}'s pin has not been re-measured in "
                        f"{age} days; run `make agent-image-installer-sha` before the image build's "
                        f"verify step drifts (issue #6444)")
    for entry in claims(root):
        stamp = f"{entry['measured']} @ {entry['sha'][:10]}" if entry["measured"] else "NO MEASUREMENT LINE"
        asserted = ", ".join(f"{k}={v}" for k, v in entry["claims"].items()) or "no asserted counts"
        lines.append(f"  {entry['doc']}: measured {stamp}; asserts {asserted}")
    bad = findings(root)
    if bad:
        lines.append(f"[fleet-docs-freshness] {len(bad)} finding(s):")
        for finding in bad:
            lines.append(f"  - {finding}")
    else:
        lines.append("[fleet-docs-freshness] OK - every asserted count matches the tree")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("check", "report"))
    parser.add_argument("--root", default=str(ROOT))
    args = parser.parse_args(argv)
    root = Path(args.root)
    print(report(root))
    if args.command == "report":
        return 0
    return 1 if findings(root) else 0


if __name__ == "__main__":
    sys.exit(main())
