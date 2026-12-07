#!/usr/bin/env python3
"""Every fleet lane gets a compiled entity page in the wiki (issue #6215).

`agent-wiki/` is 1,225 dated records and no concept layer: nothing says who owns the wiki, who owns
the CI gates, or what the reviewer actually does. Karpathy's wiki pattern is records plus entity
pages - the record is the append-only evidence, the entity page is the answer compiled from it.

This renders one page per profile in `agents/manifest.json` into `agent-wiki/entities/<profile>.md`
from the tree itself: the lane's standing rules, the make targets its own instruction files name and
the Makefile actually defines, the lanes it works with, and the corpus notes that mention it.

  wiki_entities.py report          print the census and every defect; always exits 0
  wiki_entities.py check           exit 1 on a missing page, a hand-edited page, a thin page,
                                   a dangling wikilink, or an entity with no lane
  wiki_entities.py build           write the pages (what `make wiki-entity-build` runs)
  wiki_entities.py roster-check    exit 1 when docs/ARCHITECTURE.md's fleet roster names a lane
                                   without pointing at its entity page

Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MANIFEST = "agents/manifest.json"
WIKI = "agent-wiki"
ENTITIES = "entities"
ARCHITECTURE = "docs/ARCHITECTURE.md"

#: `make <target>` inside a lane's own instruction files.
MAKE_RE = re.compile(r"make ([a-z][a-z0-9-]+)")
#: A make target definition: `name: ## help` or `name:` at column 0.
TARGET_RE = re.compile(r"^(?P<name>[A-Za-z0-9_][A-Za-z0-9_%-]*):")
WIKILINK_RE = re.compile(r"\[\[([^\]]+)\]\]")
NOTE_LINK_RE = re.compile(r"\]\(\.\./([^)\s]+\.md)")
MAX_ENTRY_POINTS = 20
MAX_SOURCES = 10


def profiles(root: Path = REPO) -> list[dict]:
    """The manifest's lanes, in manifest order."""
    data = json.loads((root / MANIFEST).read_text())
    return data.get("profiles", [])


def make_targets(root: Path = REPO) -> set[str]:
    """Every target the Makefile actually defines (root Makefile plus mk/*.mk)."""
    targets: set[str] = set()
    files = [root / "Makefile"]
    if (root / "mk").is_dir():
        files += sorted((root / "mk").glob("*.mk"))
    for path in files:
        if not path.is_file():
            continue
        for line in path.read_text(errors="replace").splitlines():
            m = TARGET_RE.match(line)
            if m:
                targets.add(m.group("name"))
    return targets


def lane_text(root: Path, name: str) -> str:
    """The concatenation of a lane's SOUL.md and every skill markdown it ships."""
    lane = root / "agents" / name
    if not lane.is_dir():
        return ""
    parts = []
    for path in sorted(lane.rglob("*.md")):
        parts.append(path.read_text(errors="replace"))
    return "\n".join(parts)


def note_stems(root: Path = REPO) -> list[str]:
    """Every wiki record's stem, newest first (the notes are dated filenames)."""
    d = root / WIKI
    if not d.is_dir():
        return []
    return sorted((p.stem for p in d.glob("*.md")), reverse=True)


def sources_for(root: Path, name: str, notes: list[str]) -> list[str]:
    """Notes that mention this lane, newest first."""
    return [stem for stem in notes if name in (root / WIKI / f"{stem}.md").read_text(errors="replace")]


def render_entity(root: Path, name: str, targets: set[str], notes: list[str]) -> str:
    """The entity page for one lane, derived from the tree."""
    lane = root / "agents" / name
    soul = lane / "SOUL.md"
    skills = [p for p in (lane / "skills").glob("*") if p.is_dir()] if (lane / "skills").is_dir() else []
    rules = next((p["rules"] for p in profiles(root) if p["name"] == name), [])
    named = sorted({t for t in MAKE_RE.findall(lane_text(root, name)) if t in targets})
    related = sorted({o for o in (p["name"] for p in profiles(root)) if o != name and o in lane_text(root, name)})
    srcs = sources_for(root, name, notes)
    soul_lines = len(soul.read_text(errors="replace").splitlines()) if soul.is_file() else 0

    lines = [
        f"# {name}",
        "",
        f"Compiled by `make wiki-entity-build` from `agents/manifest.json`, this lane's own",
        "instruction files and the wiki records that mention it (issue #6215). Do not hand-edit:",
        "`make check-wiki-entities` reddens a committed page that does not match the render.",
        "",
        "## What the lane is",
        "",
        f"- Tree copy: `agents/{name}/` - SOUL.md ({soul_lines} lines), {len(skills)} skill(s)",
        f"- Standing rules its SOUL must state: {', '.join(f'`{r}`' for r in (rules or [])) or 'none recorded'}",
        "",
        "## Entry points",
        "",
        "The make targets this lane's instruction files name that the Makefile defines:",
        "",
    ]
    if named:
        lines += [f"- `make {t}`" for t in named[:MAX_ENTRY_POINTS]]
        extra = len(named) - MAX_ENTRY_POINTS
        if extra > 0:
            lines.append(f"- ... and {extra} more named in the lane's skill files")
    else:
        lines.append("- none named in its instruction files")

    lines += [
        "",
        "## Lanes it works with",
        "",
    ]
    if related:
        lines += [f"- [[{o}]]" for o in related]
    else:
        lines.append("- none named in its instruction files")

    lines += ["", "## Sources", ""]
    if srcs:
        lines += [f"- [{stem}](../{stem}.md)" for stem in srcs[:MAX_SOURCES]]
        extra = len(srcs) - MAX_SOURCES
        if extra > 0:
            lines.append(f"- ... and {extra} more records that mention this lane")
    else:
        lines.append("- no wiki record mentions this lane yet")

    return "\n".join(lines) + "\n"


def entity_path(root: Path, name: str) -> Path:
    return root / WIKI / ENTITIES / f"{name}.md"


def render_all(root: Path = REPO) -> dict[str, str]:
    targets = make_targets(root)
    notes = note_stems(root)
    return {p["name"]: render_entity(root, p["name"], targets, notes) for p in profiles(root)}


def find_violations(root: Path = REPO) -> list[str]:
    """Every way the entity layer can be wrong: missing, stale, thin, dangling, orphan."""
    rendered = render_all(root)
    known = set(rendered)
    violations: list[str] = []

    for name, text in rendered.items():
        path = entity_path(root, name)
        if not path.is_file():
            violations.append(f"missing-entity: {path} - lane {name} has no page")
            continue
        committed = path.read_text(errors="replace")
        if committed != text:
            violations.append(f"entity-stale: {path} does not match the render - run `make wiki-entity-build`")
        if not committed.startswith(f"# {name}\n"):
            violations.append(f"entity-title: {path} has no `# {name}` heading")
        links = set(WIKILINK_RE.findall(committed))
        if len(links) < 2:
            violations.append(f"entity-thin: {path} carries {len(links)} wikilink(s); an entity needs at least 2")
        for link in sorted(links):
            if link not in known:
                violations.append(f"dangling-wikilink: {path} links [[{link}]], which is not a lane")
        if "## Sources" not in committed:
            violations.append(f"entity-thin: {path} has no `## Sources` section")
        cited = NOTE_LINK_RE.findall(committed)
        if len(cited) < 2:
            violations.append(f"entity-thin: {path} cites {len(cited)} record(s); an entity needs at least 2")
        for stem in cited:
            if not (root / WIKI / stem).is_file():
                violations.append(f"dangling-source: {path} cites {WIKI}/{stem}, which does not exist")

    entity_dir = root / WIKI / ENTITIES
    for path in sorted(entity_dir.glob("*.md")) if entity_dir.is_dir() else []:
        if path.stem not in known:
            violations.append(f"unknown-entity: {path} names no lane in {MANIFEST}")

    roster = (root / ARCHITECTURE).read_text(errors="replace") if (root / ARCHITECTURE).is_file() else ""
    for name in sorted(known):
        if f"agent-wiki/{ENTITIES}/{name}.md" not in roster:
            violations.append(f"roster-pointer: {ARCHITECTURE} names {name} but points at no entity page")
    return violations


def report(root: Path = REPO) -> int:
    """Print the census and every defect. Never fails (issue #475: a report that blocks is a report nobody runs)."""
    rendered = render_all(root)
    violations = find_violations(root)
    built = sum(1 for name in rendered if entity_path(root, name).is_file())
    print(f"[wiki-entities] {len(rendered)} lane(s) in {MANIFEST}, {built} page(s) on disk")
    for name in sorted(rendered):
        print(f"  {name}: {entity_path(root, name)}")
    if violations:
        for v in violations:
            print(f"  finding: {v}")
        print(f"[wiki-entities] {len(violations)} finding(s); `make wiki-entity-build` regenerates the pages")
    else:
        print("[wiki-entities] entity layer complete")
    return 0


def check(root: Path = REPO) -> int:
    violations = find_violations(root)
    if violations:
        for v in violations:
            print(f"[wiki-entities] ERROR: {v}", file=sys.stderr)
        print(f"[wiki-entities] {len(violations)} violation(s)", file=sys.stderr)
        return 1
    print(f"[wiki-entities] OK - {len(render_all(root))} lane page(s) match the tree")
    return 0


def build(root: Path = REPO) -> int:
    rendered = render_all(root)
    out = root / WIKI / ENTITIES
    out.mkdir(parents=True, exist_ok=True)
    for name, text in rendered.items():
        (out / f"{name}.md").write_text(text)
    print(f"[wiki-entities] wrote {len(rendered)} entity page(s) to {WIKI}/{ENTITIES}/")
    return 0


def roster_check(root: Path = REPO) -> int:
    """`docs/ARCHITECTURE.md`'s roster must point at every lane's entity page."""
    violations = [v for v in find_violations(root) if v.startswith("roster-pointer:")]
    if violations:
        for v in violations:
            print(f"[fleet-entity-pages] ERROR: {v}", file=sys.stderr)
        return 1
    print(f"[fleet-entity-pages] OK - the roster points at every lane's entity page")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Compile one wiki entity page per fleet lane.")
    parser.add_argument("command", choices=["report", "check", "build", "roster-check"])
    parser.add_argument("--root", default=str(REPO), help="repo root to measure (default: this repo)")
    args = parser.parse_args()
    root = Path(args.root)
    if args.command == "report":
        return report(root)
    if args.command == "check":
        return check(root)
    if args.command == "build":
        return build(root)
    return roster_check(root)


if __name__ == "__main__":
    sys.exit(main())
