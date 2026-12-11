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
from proc import run_ok  # the subprocess policy seam (issue #797)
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
                    f"(measured at {entry['sha'] or 'no sha named'}); repair: make fleet-docs-stamp"
                )
    return out


def stamp(root: Path, ref: str = "origin/main", sha: str | None = None) -> list[str]:
    """Rewrite every fleet document's measurement line and claim block from the tree.

    The gate's `check` can only say a number is stale; `stamp` is the repair that keeps a lane from
    hand-editing four documents every time the census moves (issue #6362). Idempotent: stamping the
    same tree twice writes the same bytes.
    """
    today = date.today().isoformat()
    if sha is None:
        sha = run_ok(["git", "-C", str(root), "rev-parse", "HEAD"]).stdout.strip() or "unknown"
    census = " ".join(f"{key}={DERIVED[key](root)}" for key in DERIVED)
    written: list[str] = []
    for rel in FLEET_DOCS:
        path = root / rel
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        line = f"Measured {today} against `{ref}` `{sha}`"
        block = f"<!-- fleet-measure: {census} -->"
        if MEASURE_RE.search(text):
            text = MEASURE_RE.sub(line, text, count=1)
        else:
            # No measurement line at all: put it under the document's first heading so the gate finds it.
            head, _, rest = text.partition("\n")
            text = f"{head}\n\n{line}\n{block}\n{rest}"
        if CLAIM_RE.search(text):
            text = CLAIM_RE.sub(block, text, count=1)
        elif not MEASURE_RE.search(text):
            text = f"{text}\n{block}\n"
        path.write_text(text, encoding="utf-8")
        written.append(rel)
    return written


def report(root: Path) -> str:
    lines = [f"[fleet-docs-freshness] {len(FLEET_DOCS)} fleet document(s), census from the current tree"]
    for key in DERIVED:
        lines.append(f"  {key}: {DERIVED[key](root)}")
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
    parser.add_argument("command", choices=("check", "report", "stamp"))
    parser.add_argument("--root", default=str(ROOT))
    parser.add_argument("--ref", default="origin/main", help="the ref the stamp names (issue #6362)")
    args = parser.parse_args(argv)
    root = Path(args.root)
    if args.command == "stamp":
        written = stamp(root, ref=args.ref)
        print(f"[fleet-docs-stamp] stamped {len(written)} fleet document(s): {', '.join(written)}")
    print(report(root))
    if args.command == "report":
        return 0
    return 1 if findings(root) else 0


if __name__ == "__main__":
    sys.exit(main())
