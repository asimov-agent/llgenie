#!/usr/bin/env python3
"""The wiki is a graph, not a list: every note is a node, every [[link]] an edge (issue #6186).

`agent-wiki/` is the repo's memory - one dated note per landed change. Measured on `main` at
`e8e194fd3`: 1191 notes, **0** of them carrying a `[[wikilink]]` and **0** opening with a YAML
frontmatter block (the tree's only `[[...]]` hit is `[[:space:]]` inside a shell snippet). What
`make check-docs` proves is that a note references an issue and has an index row; it proves
nothing about whether the note connects to anything, so the graph a reader wants - which decision
led to which - is rebuildable only by grepping issue numbers, and every note is an island.

This module turns the corpus into an explicit graph with the same shape a vault-style wiki uses:
a node per note, an edge per `[[link]]` (body or frontmatter `related:`), frontmatter that makes
the node queryable, and a census that names what is disconnected.

    wiki_graph.py report   print the census: nodes, edges, orphans, dangling links, components
    wiki_graph.py links-report  print the density census: pages below the outbound-link floor
    wiki_graph.py check    exit 1 on a dangling link, a self-edge, a malformed frontmatter, a
                           stale committed graph, an orphan count above the recorded baseline, or
                           a sparse-page count above the recorded baseline
    wiki_graph.py write    write the committed graph (data/wiki-graph.json) and the orphan and
                           link-density baseline (data/wiki-graph-baseline.json) from the tree

Why a ratchet instead of a hard rule: the corpus predates the convention, so a gate that
demanded connectivity would fail on 1191 legacy notes and be ignored. A SHRINK-ONLY ratchet (the
same shape as the import-root ratchet, issue #1101) makes every new orphan a finding while the
legacy set is retired one edge at a time. A dangling link, by contrast, is a defect the moment it
is written: a link to a note that does not exist is a claim with no referent.

Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
from scripts.wiki_schema import PAGE_TYPES, PAGE_STATUSES, page_kind  # noqa: E402  #6358
WIKI_DIR = "agent-wiki"
GRAPH_RELPATH = "data/wiki-graph.json"
BASELINE_RELPATH = "data/wiki-graph-baseline.json"

#: The kinds a wiki page may declare. The contract's three page types come from
#: `scripts/wiki_schema.py` so the schema gate and the graph gate read one vocabulary
#: (issue #6358); the descriptive kinds are the shapes older notes already carry, kept so a
#: regenerated graph does not redden on the corpus that predates the contract.
NODE_TYPES = PAGE_TYPES | {"concept", "source", "synthesis", "decision", "incident", "tooling"}
NODE_STATUSES = PAGE_STATUSES

#: A page a reader can follow onward from carries at least this many links to other notes. The
#: corpus predates the convention, so the floor is a shrink-only ratchet, not a hard rule: the
#: count of pages below it may fall, never rise (issue #6196).
MIN_OUTBOUND_LINKS = 2

LINK_RE = re.compile(r"\[\[([^\]\n]+)\]\]")
#: A plain markdown link inside a note is a link too - Obsidian reads it as a vault link,
#: so the gate has to resolve it as well (issue #6344).
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
SKIP_DIRS = {".git", "build", "node_modules", ".venv", "__pycache__", ".hermes"}
FRONT_RE = re.compile(r"^---\n(.*?)\n---\n", re.S)
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ISSUE_RE = re.compile(r"#(\d+)")
KNOWN_KEYS = {"type", "status", "aliases", "related", "last-reviewed", "sources", "confidence",
              "date", "issue", "title", "openspec", "pr"}


def _notes(root: Path) -> list[Path]:
    #: The vault is the whole `agent-wiki/` tree, not just its top level. Entity pages and archived
    #: records are pages a note can link to, so a graph that only reads the top level reads every
    #: link to them as dangling (issue #6223).
    pages = list((root / WIKI_DIR).glob("*.md"))
    for sub in ("entities", "_archive"):
        pages.extend((root / WIKI_DIR / sub).glob("*.md"))
    return sorted(pages)


def _parse_frontmatter(text: str) -> tuple[dict, str]:
    """Split a leading `--- ... ---` block into a flat dict; anything else is body."""
    m = FRONT_RE.match(text)
    if not m:
        return {}, text
    fields: dict[str, object] = {}
    for line in m.group(1).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, _, value = line.partition(":")
        key, value = key.strip(), value.strip()
        if not key:
            continue
        if value.startswith("[") and value.endswith("]"):
            items = [item.strip().strip('"').strip("'") for item in value[1:-1].split(",")]
            fields[key] = [item for item in items if item]
        else:
            fields[key] = value.strip('"').strip("'")
    return fields, text[m.end():]


def _title(text: str, stem: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return stem


def _link_targets(body: str, fields: dict) -> list[str]:
    #: A wikilink written inside a code span or a fenced block is an EXAMPLE, not an edge. The
    # corpus is full of notes quoting shell snippets, and `[[:space:]]` is a POSIX bracket class,
    # not a note name. Only prose links connect nodes.
    prose = re.sub(r"```.*?```", "", body, flags=re.S)
    prose = re.sub(r"`[^`]*`", "", prose)
    targets = [m.group(1) for m in LINK_RE.finditer(prose) if not m.group(1).startswith(":")]
    #: A plain markdown link is a link as well: Obsidian reads it as a vault link, and the gate
    # must not disagree with the reader about what is connected (issue #6344). Off-site URLs are
    # not part of the graph.
    for match in MD_LINK_RE.finditer(prose):
        href = match.group(2).strip()
        if href.startswith(("http://", "https://", "mailto:", "#")):
            continue
        targets.append(href)
    related = fields.get("related")
    if isinstance(related, list):
        targets.extend(related)
    elif isinstance(related, str):
        targets.append(related)
    return [_strip_brackets(target) for target in targets]


def _strip_brackets(target: str) -> str:
    """A frontmatter `related: ["[[note]]"]` entry carries the brackets the body link already has."""
    target = target.strip()
    if target.startswith("[[") and target.endswith("]]"):
        return target[2:-2].strip()
    return target


def _repo_files(root: Path) -> set[str]:
    """Every file in the tree a link could point at, repo-relative.

    Obsidian's vault is `agent-wiki/`, so a note that links to `.github/workflows/registry-sync.yml`
    is unresolved in the vault even though the file is in the repo (issue #6344). The gate must use
    the same denominator the reader does: the whole tree.
    """
    files: set[str] = set()
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        parts = rel.parts
        if not parts or parts[0] in SKIP_DIRS:
            continue
        files.add(str(rel))
        files.add(str(rel).removesuffix(".md"))
    return files


def _resolve(target: str, index: dict[str, str], files: set[str]) -> tuple[str, str] | None:
    """Map a link target to `("note", stem)` or `("file", path)`; None means it exists nowhere.

    The vault Obsidian opens is `agent-wiki/`, so a note that writes `agent-wiki/x.md` or points at
    `.github/workflows/y.yml` is unresolved inside the vault while both files sit in the repo. The
    gate uses the reader's denominator: the whole tree (issue #6344).
    """
    name = target.split("|", 1)[0].strip()
    if not name:
        return None
    name = name.removeprefix(WIKI_DIR + "/")
    stem = name.removesuffix(".md")
    if stem in index:
        return ("note", stem)
    note = index.get(name.lower().replace(" ", "-"))
    if note:
        return ("note", note)
    if name in files or stem in files:
        return ("file", name)
    tail = stem.split("/")[-1]
    #: A vault-relative link (`../note.md`) names the note by its basename, which is exactly how
    #: Obsidian resolves it; entity pages write their source links that way (issue #6223).
    if tail in index:
        return ("note", index[tail])
    return ("file", tail) if tail in files else None


def build(root: Path) -> dict:
    notes = _notes(root)
    index: dict[str, str] = {}
    for path in notes:
        index[path.stem] = path.stem
    nodes: list[dict] = []
    issue_ids: set[int] = set()
    for path in notes:
        text = path.read_text(encoding="utf-8", errors="replace")
        fields, body = _parse_frontmatter(text)
        title = _title(text, path.stem)
        index[title.lower().replace(" ", "-")] = path.stem
        issue_ids.update(int(number) for number in ISSUE_RE.findall(text))
        nodes.append({"note": path.stem, "title": title, "fields": fields})
    nodes.sort(key=lambda n: n["note"])

    files = _repo_files(root)
    edges: list[dict] = []
    dangling: list[dict] = []
    references: list[dict] = []
    for path in notes:
        text = path.read_text(encoding="utf-8", errors="replace")
        fields, body = _parse_frontmatter(text)
        for target in _link_targets(body, fields):
            resolved = _resolve(target, index, files)
            name = target.split("|", 1)[0].strip()
            if resolved is None:
                dangling.append({"note": path.stem, "target": name})
            elif resolved[0] == "file":
                #: the link points at a real file that is not a note - a workflow, a data json.
                #: Resolved, recorded, and not an edge between notes (issue #6344).
                if resolved[1] != path.name:
                    references.append({"note": path.stem, "target": resolved[1]})
            elif resolved[1] != path.stem:
                edges.append({"from": path.stem, "to": resolved[1]})

    out: dict[str, set] = {}
    inn: dict[str, set] = {}
    for edge in edges:
        out.setdefault(edge["from"], set()).add(edge["to"])
        inn.setdefault(edge["to"], set()).add(edge["from"])

    degree = {node["note"]: len(out.get(node["note"], set())) + len(inn.get(node["note"], set()))
              for node in nodes}
    orphans = sorted(stem for stem, deg in degree.items() if deg == 0)

    #: connected components over the undirected edge set, restricted to linked nodes
    seen: set[str] = set()
    components = 0
    adjacency: dict[str, set] = {}
    for edge in edges:
        adjacency.setdefault(edge["from"], set()).add(edge["to"])
        adjacency.setdefault(edge["to"], set()).add(edge["from"])
    for stem in adjacency:
        if stem in seen:
            continue
        components += 1
        stack = [stem]
        while stack:
            current = stack.pop()
            if current in seen:
                continue
            seen.add(current)
            stack.extend(adjacency[current])

    return {
        "nodes": len(nodes),
        "edges": len(edges),
        "edge_list": edges,
        "linked_nodes": len(seen),
        "orphans": len(orphans),
        "orphan_notes": orphans,
        "components": components,
        "dangling": dangling,
        "references": references,
        "issues": len(issue_ids),
        #: Stems only. A node title is dated-history prose copied out of the note, and the
        #: committed artifact is a live file: `make check-module-names` refuses a retired
        #: module name anywhere outside the dated corpus, so mirroring titles here would
        #: redden the gate on a graph that only reflects what the notes already say (#6344).
        "graph": [{"note": node["note"],
                   "out": sorted(out.get(node["note"], set())),
                   "in": sorted(inn.get(node["note"], set()))}
                  for node in nodes if degree[node["note"]]],
    }


def load_json(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def findings(root: Path) -> list[str]:
    graph = build(root)
    problems: list[str] = []

    for edge in graph["dangling"]:
        problems.append(f"{WIKI_DIR}/{edge['note']}.md: link to {edge['target']!r} resolves to nothing "
                        "in the repo tree (issue #6344)")

    for node in build_nodes_for_validation(root):
        fields = node["fields"]
        for key in sorted(fields):
            if key not in KNOWN_KEYS:
                problems.append(f"{WIKI_DIR}/{node['note']}.md: frontmatter key {key!r} is not part of the schema")
        kind = fields.get("type")
        if kind and kind not in NODE_TYPES:
            problems.append(f"{WIKI_DIR}/{node['note']}.md: type {kind!r} is not one of {sorted(NODE_TYPES)}")
        #: A declared type that contradicts the page's own path is a finding: the contract
        #: decides the kind from where the page lives, so a dated note that declares
        #: `entity` is lying about itself (issue #6358).
        if kind in PAGE_TYPES:
            derived = page_kind(Path(node["path"]))
            if derived != kind:
                problems.append(f"{node['path']}: declares type {kind!r} but its path makes it a {derived} page")
        status = fields.get("status")
        if status and status not in NODE_STATUSES:
            problems.append(f"{WIKI_DIR}/{node['note']}.md: status {status!r} is not one of {sorted(NODE_STATUSES)}")
        reviewed = fields.get("last-reviewed")
        if reviewed and not DATE_RE.match(reviewed):
            problems.append(f"{WIKI_DIR}/{node['note']}.md: last-reviewed {reviewed!r} is not YYYY-MM-DD")
        if node["note"] in (out := node.get("out", set())):
            problems.append(f"{WIKI_DIR}/{node['note']}.md: links to itself")

    committed = load_json(root / GRAPH_RELPATH)
    if committed is None:
        problems.append(f"{GRAPH_RELPATH} is missing - run `make wiki-graph` to build the graph")
    elif committed.get("nodes") != graph["nodes"] or committed.get("edges") != graph["edges"]:
        problems.append(
            f"{GRAPH_RELPATH} is stale: it records {committed.get('nodes')} nodes / "
            f"{committed.get('edges')} edges, the tree has {graph['nodes']} nodes / {graph['edges']} edges "
            "- run `make wiki-graph`")

    baseline = load_json(root / BASELINE_RELPATH)
    if baseline is None:
        problems.append(f"{BASELINE_RELPATH} is missing - run `make wiki-graph` to record the orphan baseline")
    else:
        if graph["orphans"] > baseline.get("orphans", 0):
            problems.append(
                f"orphan count grew from the recorded {baseline.get('orphans')} to {graph['orphans']}: "
                f"{', '.join(graph['orphan_notes'][:5])} - every note must link to at least one other "
                "(shrink-only ratchet, issue #6186)")
        if graph["edges"] < baseline.get("edges", 0):
            problems.append(
                f"the graph lost edges: {baseline.get('edges')} recorded, {graph['edges']} in the tree - "
                "a wikilink was removed without replacing the connection (issue #6186)")
        floor = baseline.get("link_floor", MIN_OUTBOUND_LINKS)
        recorded = baseline.get("sparse_pages")
        measured = density(root)
        if recorded is None:
            problems.append(
                f"{BASELINE_RELPATH} records no sparse-page count - run `make wiki-graph` to record "
                f"the link-density baseline (issue #6196)")
        elif measured["count"] > recorded:
            problems.append(
                f"link-density: {recorded} page(s) below the {floor}-link floor are on record, the tree "
                f"has {measured['count']}: {', '.join(p['path'] for p in measured['sparse'][:5])} - "
                "every new note must carry at least two links onward (shrink-only ratchet, issue #6196)")

    return problems


def build_nodes_for_validation(root: Path) -> list[dict]:
    """The per-node view check() needs: frontmatter plus its own outgoing edge set."""
    notes = _notes(root)
    index: dict[str, str] = {}
    parsed = []
    for path in notes:
        text = path.read_text(encoding="utf-8", errors="replace")
        fields, body = _parse_frontmatter(text)
        index[path.stem] = path.stem
        parsed.append((path, text, fields, body))
    for path, text, fields, body in parsed:
        for line in text.splitlines():
            if line.startswith("# "):
                index[line[2:].strip().lower().replace(" ", "-")] = path.stem
    files = _repo_files(root)
    nodes = []
    for path, text, fields, body in parsed:
        out = set()
        for target in _link_targets(body, fields):
            resolved = _resolve(target, index, files)
            if resolved and resolved[0] == "note":
                out.add(resolved[1])
        nodes.append({"note": path.stem, "fields": fields, "out": out,
                      "path": str(path.relative_to(root))})
    return nodes


def density(root: Path) -> dict:
    """Every page's outbound note links, and the pages below the floor (issue #6196)."""
    sparse = [{"note": node["note"], "out": len(node["out"]),
               "path": node["path"]} for node in build_nodes_for_validation(root)
              if len(node["out"]) < MIN_OUTBOUND_LINKS]
    sparse.sort(key=lambda page: (page["out"], page["note"]))
    return {"floor": MIN_OUTBOUND_LINKS, "sparse": sparse, "count": len(sparse)}


def cmd_report(root: Path) -> int:
    graph = build(root)
    print(f"[wiki-graph] {graph['nodes']} note(s) in {WIKI_DIR}/, {graph['edges']} edge(s), "
          f"{graph['linked_nodes']} linked, {graph['orphans']} orphan(s), "
          f"{graph['components']} connected component(s), {len(graph['dangling'])} unresolved link(s), "
          f"{len(graph['references'])} link(s) to a repo file, {graph['issues']} distinct issue reference(s)")
    for edge in graph["dangling"]:
        print(f"  UNRESOLVED {WIKI_DIR}/{edge['note']}.md -> {edge['target']}")
    for reference in graph["references"][:10]:
        print(f"  FILE-REF {WIKI_DIR}/{reference['note']}.md -> {reference['target']}")
    if len(graph["references"]) > 10:
        print(f"  ... and {len(graph['references']) - 10} more file references")
    if graph["orphans"]:
        print(f"  {graph['orphans']} orphan note(s); first 10: {', '.join(graph['orphan_notes'][:10])}")
    return 0


def cmd_links_report(root: Path) -> int:
    """The density census: which pages a reader cannot follow onward from (issue #6196)."""
    graph = build(root)
    measured = density(root)
    baseline = load_json(root / BASELINE_RELPATH) or {}
    print(f"[wiki-links] floor {measured['floor']} outbound link(s): "
          f"{measured['count']} of {graph['nodes']} page(s) below it "
          f"(baseline records {baseline.get('sparse_pages', 'none')})")
    print(f"[wiki-links] {graph['nodes']} node(s), {graph['edges']} edge(s), "
          f"{graph['linked_nodes']} linked, {graph['orphans']} orphan(s), "
          f"{graph['components']} component(s)")
    for page in measured["sparse"][:40]:
        print(f"  SPARSE {page['path']} carries {page['out']} outbound link(s)")
    if len(measured["sparse"]) > 40:
        print(f"  ... and {len(measured['sparse']) - 40} more page(s) below the floor")
    for edge in graph["dangling"]:
        print(f"  UNRESOLVED {WIKI_DIR}/{edge['note']}.md -> {edge['target']}")
    return 0


def cmd_check(root: Path) -> int:
    problems = findings(root)
    graph = build(root)
    if not problems:
        print(f"[wiki-graph] OK: {graph['nodes']} nodes, {graph['edges']} edges, "
              f"{graph['orphans']} orphan(s) and {density(root)['count']} page(s) below the "
              f"{MIN_OUTBOUND_LINKS}-link floor, at or below the recorded baseline "
              "(issues #6186, #6196)")
        return 0
    print(f"[wiki-graph] {len(problems)} finding(s):")
    for problem in problems[:40]:
        print(f"  {problem}")
    if len(problems) > 40:
        print(f"  ... and {len(problems) - 40} more")
    return 1


def cmd_write(root: Path) -> int:
    graph = build(root)
    measured = density(root)
    payload = {key: value for key, value in graph.items() if key != "edge_list"}
    (root / GRAPH_RELPATH).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    (root / BASELINE_RELPATH).write_text(
        json.dumps({"orphans": graph["orphans"], "edges": graph["edges"], "notes": graph["nodes"],
                    "sparse_pages": measured["count"], "link_floor": measured["floor"],
                    "rule": "shrink-only: a new orphan, a removed edge, or a page below the "
                            "link floor is a finding, retiring one lowers this number",
                    "issue": 6186, "link_issue": 6196}, indent=2) + "\n", encoding="utf-8")
    #: the corpus memory records what the run measured (issue #6196). The log is a node of the
    #: graph, so it is only appended to when it already exists: seeding it here would make the
    #: artifacts this same run just wrote stale against the tree.
    from scripts.wiki_index import append as log_append
    if (root / WIKI_DIR / "log.md").exists():
        log_append(f"wiki-graph: {graph['nodes']} node(s), {graph['edges']} edge(s), "
                   f"{graph['orphans']} orphan(s), {measured['count']} page(s) below the "
                   f"{measured['floor']}-link floor", root)
    print(f"[wiki-graph] wrote {GRAPH_RELPATH} ({graph['nodes']} nodes, {graph['edges']} edges) "
          f"and {BASELINE_RELPATH} ({graph['orphans']} orphan(s), "
          f"{measured['count']} sparse page(s))")
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("report", "links-report", "check", "write"))
    parser.add_argument("--root", default=str(REPO))
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    if not (root / WIKI_DIR).is_dir():
        print(f"[wiki-graph] ERROR: {root / WIKI_DIR} is not a directory", file=sys.stderr)
        return 2
    return {"report": cmd_report, "links-report": cmd_links_report,
           "check": cmd_check, "write": cmd_write}[args.command](root)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
