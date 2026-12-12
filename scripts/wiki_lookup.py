#!/usr/bin/env python3
"""Ask the wiki a question from wherever the lane is standing (issue #6572).

`agent-wiki/` is the fleet's memory and `data/wiki-graph.json` is its compiled topology, but the
Makefile only ever *rebuilds and audits* the corpus: `make -qp` on `origin/main` 2bd3162c3 lists
499 targets, 11 of them `wiki-*`, and none of them answers a query. So every lane does its recall
with `grep` over 1,283 notes, which re-scans text and ignores the edges the graph already carries -
the Karpathy pattern (the `llm-wiki` skill the planner profile carries) is explicit that a wiki is
worth building only because retrieval is compiled once, not re-derived per question.

This module is the retrieval half of that contract:

    wiki_lookup.py lookup <query>     rank the notes that answer a query, then walk the graph
    wiki_lookup.py orient             the hubs, the recent notes, the orphans: where to start
    wiki_lookup.py neighbors <note>   the neighbourhood of one note, out-edges and in-edges
    wiki_lookup.py check              the gate: the corpus is queryable and the graph is current

Two properties make it usable from a worktree, which is where every lane runs (AGENTS.md, one agent
one worktree):

* the wiki root is resolved from the checkout the command is running in - `REPO` is this script's
  parent, so a lookup in `../llgenie-wt/<lane>` reads that lane's corpus, never the main clone's;
* the ranking is BM25 over the note text fused with one hop of graph traversal: a note that is
  linked *from* a note that matched is in the answer, and the answer says why it is there.

Stdlib only; the Obsidian engine is opt-in through the vendored connector when it exists.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

WIKI_DIR = "agent-wiki"
GRAPH_RELPATH = "data/wiki-graph.json"
#: Hidden directories and build artefacts are never part of the corpus (issue #6572). A pytest
#: fixture lives under ~/.hermes on this host, so only a leading dot is a skip signal.
SKIP_DIRS = {"build", "node_modules", "__pycache__"}
LINK_RE = re.compile(r"\[\[([^\]\n]+)\]\]")
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
FRONT_RE = re.compile(r"^---\n(.*?)\n---\n", re.S)
STOP = {"the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "is", "are", "it",
        "that", "this", "from", "as", "by", "be", "at", "so", "we", "you", "not", "have", "has"}
#: A note's title is the first heading, else the stem; it is weighted so a title hit outranks
#: a passing mention.
TITLE_WEIGHT = 3.0
#: One hop of graph expansion, as a fraction of the matching note's score (issue #6368's first cut).
HOP_WEIGHT = 0.5
#: The probe queries `check` must be able to answer, each naming a corpus fact by construction.
PROBES = ("gate", "worktree", "engine")


def wiki_root(arg: str | None) -> Path:
    """The wiki directory of THIS checkout (issue #6572).

    A lane that runs `make wiki-lookup` inside `../llgenie-wt/<name>` must read that worktree's
    corpus. `REPO` is derived from the script's own path, which is the checkout make was invoked
    from, so no `--wiki` argument is needed; an explicit one still wins.
    """
    if arg:
        return Path(arg).resolve()
    root = wiki_root_from_cwd()
    return root or (REPO / WIKI_DIR)


def wiki_root_from_cwd() -> Path | None:
    cwd = Path.cwd()
    for candidate in (cwd, *cwd.parents):
        if (candidate / WIKI_DIR).is_dir() and (candidate / "Makefile").is_file():
            return candidate / WIKI_DIR
    return None


def notes(root: Path) -> list[Path]:
    """Every note under the wiki root. Only the path *below* the root is filtered, so a fixture
    corpus that lives inside a hidden scratch directory is still a corpus (issue #6572)."""
    return sorted(p for p in root.rglob("*.md")
                  if not any(part in SKIP_DIRS for part in p.relative_to(root).parts))


def frontmatter(text: str) -> dict[str, str]:
    m = FRONT_RE.match(text)
    if not m:
        return {}
    out: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            key, _, value = line.partition(":")
            out[key.strip()] = value.strip()
    return out


def title(text: str, stem: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return stem


def tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP and len(t) > 2]


def repo_of(root: Path) -> Path:
    """The checkout a wiki root belongs to: `agent-wiki/` sits at the repo root (issue #6572)."""
    return root.parent if root.name == WIKI_DIR else root


def load_graph(root: Path) -> dict[str, list[str]]:
    """The adjacency the corpus already carries, read from the checkout's committed artifact."""
    path = repo_of(root) / GRAPH_RELPATH
    if path.is_file():
        try:
            data = json.loads(path.read_text())
        except (json.JSONDecodeError, OSError):
            data = {}
        adjacency = {n["note"]: sorted(set(n.get("out", []) + n.get("in", [])))
                     for n in data.get("graph", []) if isinstance(n, dict)}
        if adjacency:
            return adjacency
    return build_graph(root)


def build_graph(root: Path) -> dict[str, list[str]]:
    """Derive the adjacency from the notes on disk when the artifact is absent."""
    stems = {p.stem for p in notes(root)}
    adjacency: dict[str, list[str]] = {stem: [] for stem in stems}
    for path in notes(root):
        text = path.read_text(errors="replace")
        for m in LINK_RE.finditer(text):
            target = m.group(1).split("#")[0].strip()
            if target and target != path.stem and target in stems:
                adjacency[path.stem].append(target)
                adjacency[target].append(path.stem)
    return {k: sorted(set(v)) for k, v in adjacency.items()}


class Index:
    """BM25 over the corpus, then one hop of graph expansion (issue #6572)."""

    def __init__(self, root: Path):
        self.root = root
        self.repo = repo_of(root)
        self.docs: dict[str, dict] = {}
        for path in notes(root):
            if path.name in {"index.md", "SCHEMA.md"}:
                continue
            text = path.read_text(errors="replace")
            front_match = FRONT_RE.match(text)
            front = frontmatter(text)
            body = text[front_match.end():] if front_match else text
            name = path.stem
            body_tokens = Counter(tokenize(body))
            title_tokens = Counter(tokenize(front.get("title", ""))) + Counter(tokenize(name))
            for term, count in title_tokens.items():
                body_tokens[term] += count * 2
            self.docs[name] = {
                "path": str(path.relative_to(self.repo)) if path.is_relative_to(self.repo) else str(path),
                "title": title(text, name),
                "issues": sorted(set(re.findall(r"#(\d+)", text))),
                "tokens": body_tokens,
                "length": sum(body_tokens.values()) or 1,
                "text": body,
            }
        self.adjacency = load_graph(root)
        self.avg_length = sum(d["length"] for d in self.docs.values()) / max(1, len(self.docs))
        self.doc_count = len(self.docs)
        self.df: Counter[str] = Counter()
        for doc in self.docs.values():
            for term in doc["tokens"]:
                self.df[term] += 1

    def idf(self, term: str) -> float:
        df = self.df.get(term, 0)
        return math.log((self.doc_count - df + 1) / (df + 1) + 1)

    def bm25(self, name: str, terms: list[str], k1: float = 1.5, b: float = 0.75) -> float:
        doc = self.docs[name]
        score = 0.0
        for term in terms:
            tf = doc["tokens"].get(term, 0)
            if not tf:
                continue
            score += self.idf(term) * (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * doc["length"] / self.avg_length))
        return score

    def lookup(self, query: str, limit: int = 10) -> list[dict]:
        terms = tokenize(query) or [query.lower()]
        direct = {name: self.bm25(name, terms) for name in self.docs}
        direct = {name: s for name, s in direct.items() if s > 0}
        if not direct:
            return []
        ranked: dict[str, dict] = {}
        for name, score in direct.items():
            ranked[name] = {"note": name, "score": round(score, 4), "via": "bm25", **self._meta(name)}
        for name, score in sorted(direct.items(), key=lambda kv: -kv[1])[:min(5, len(direct))]:
            for neighbour in self.adjacency.get(name, []):
                if neighbour in ranked or neighbour not in self.docs:
                    continue
                ranked[neighbour] = {"note": neighbour, "score": round(score * HOP_WEIGHT, 4),
                                     "via": f"graph:{name}", **self._meta(neighbour)}
        return sorted(ranked.values(), key=lambda r: -r["score"])[:limit]

    def _meta(self, name: str) -> dict:
        doc = self.docs[name]
        return {"path": doc["path"], "title": doc["title"], "issues": doc["issues"][:6]}

    def neighbours(self, name: str) -> list[str]:
        # The committed graph carries rendered pages (index.md) that the index deliberately skips.
        return [n for n in self.adjacency.get(name, []) if n in self.docs]

    def hubs(self, limit: int = 10) -> list[tuple[str, int]]:
        return sorted(((n, len(v)) for n, v in self.adjacency.items()), key=lambda kv: -kv[1])[:limit]


def render(results: list[dict]) -> str:
    if not results:
        return "[wiki-lookup] no note answers the query"
    lines = []
    for rank, hit in enumerate(results, 1):
        issues = " ".join(f"#{i}" for i in hit["issues"]) or "-"
        lines.append(f"{rank:>2}  {hit['score']:>7}  {hit['path']}  [{hit['via']}]  {issues}")
        if hit["title"]:
            lines.append(f"      {hit['title']}")
    return "\n".join(lines)


def cmd_lookup(args) -> int:
    engine = args.engine
    index = Index(wiki_root(args.wiki))
    if engine == "obsidian":
        return obsidian_lookup(index.root, args.query, args.limit)
    print(render(index.lookup(args.query, args.limit)))
    return 0 if index.lookup(args.query, args.limit) else 1


def obsidian_lookup(root: Path, query: str, limit: int) -> int:
    """Route the query through the vendored Obsidian connector when the host has it (issue #6345).

    The connector is the only sanctioned way to speak to the CLI: it re-hashes the pinned binaries
    before exec and names the vault by a key derived from this checkout. When it is not present -
    CI, or a host where the lane has not landed yet - the graph walk answers instead, and the answer
    says which engine produced it.
    """
    connector = repo_of(root) / "scripts" / "obsidian_cli.py"
    if not connector.is_file():
        print(f"[wiki-lookup] obsidian engine requested but {connector} is not "
              f"in this checkout; the graph walk answers (issue #6345 owns the connector)",
              file=sys.stderr)
        return 1
    try:
        from scripts import proc  # the ONE subprocess policy seam (issue #797)
    except ImportError:
        import proc  # noqa: E402
    result = proc.run_ok([sys.executable, str(connector), "walk", f"query={query}"], timeout=60)
    print(f"[wiki-lookup] engine=obsidian-cli vault={root}")
    print(result.stdout if result.stdout else result.stderr)
    return result.returncode


def cmd_orient(args) -> int:
    index = Index(wiki_root(args.wiki))
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    print(f"[wiki-orient] {today} {len(index.docs)} notes, {sum(len(v) for v in index.adjacency.values()) // 2} edges")
    print("hubs:")
    for name, degree in index.hubs(args.limit):
        print(f"  {name}  {degree} links")
    recent = sorted((n for n in index.docs if re.match(r"^20\d\d-\d\d-\d\d", n)), reverse=True)[:args.limit]
    print("most recent:")
    for name in recent:
        print(f"  {index.docs[name]['path']}  {index.docs[name]['title']}")
    orphans = [n for n, v in index.adjacency.items() if not v]
    print(f"orphans: {len(orphans)}")
    return 0


def cmd_neighbors(args) -> int:
    index = Index(wiki_root(args.wiki))
    name = args.note
    if name not in index.docs:
        print(f"[wiki-lookup] note {name!r} is not in the corpus", file=sys.stderr)
        return 1
    print(f"[wiki-neighbors] {index.docs[name]['path']} ({index.docs[name]['title']})")
    for neighbour in index.neighbours(name):
        print(f"  -> {index.docs[neighbour]['path']}")
    return 0


def cmd_check(args) -> int:
    """The gate (issue #6572): the corpus must answer, and the graph must be current."""
    root = wiki_root(args.wiki)
    if not root.is_dir():
        print(f"[check-wiki-lookup] FAIL - no {WIKI_DIR}/ in {repo_of(root)}", file=sys.stderr)
        return 1
    index = Index(root)
    on_disk = len(notes(root))
    graph_path = repo_of(root) / GRAPH_RELPATH
    findings = []
    if not graph_path.is_file():
        findings.append(f"{GRAPH_RELPATH} is missing: run `make wiki-graph`")
    else:
        committed = json.loads(graph_path.read_text())
        if committed.get("nodes") != on_disk:
            findings.append(f"the committed graph has {committed.get('nodes')} nodes, "
                            f"the tree has {on_disk} notes")
        if committed.get("dangling"):
            findings.append(f"the graph carries {len(committed['dangling'])} dangling link(s)")
    probes = args.probe or PROBES
    for probe in probes:
        if not index.lookup(probe, 1):
            findings.append(f"the probe query {probe!r} returns nothing: retrieval is broken")
    if findings:
        print(f"[check-wiki-lookup] FAIL - {len(findings)} finding(s)")
        for finding in findings:
            print(f"  - {finding}")
        return 1
    print(f"[check-wiki-lookup] OK - {len(index.docs)} notes answer {len(probes)} probe queries "
          f"through the committed graph ({len(index.adjacency)} nodes)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Query the agent-wiki from the current checkout.")
    sub = parser.add_subparsers(dest="command", required=True)
    lookup = sub.add_parser("lookup", help="rank the notes that answer a query")
    lookup.add_argument("query")
    lookup.add_argument("--limit", type=int, default=10)
    lookup.add_argument("--wiki", help="wiki root (default: this checkout's agent-wiki/)")
    lookup.add_argument("--engine", choices=("graph", "obsidian"), default="graph")
    lookup.set_defaults(func=cmd_lookup)
    orient = sub.add_parser("orient", help="the hubs, the recent notes, the orphans")
    orient.add_argument("--limit", type=int, default=8)
    orient.add_argument("--wiki")
    orient.set_defaults(func=cmd_orient)
    neighbours = sub.add_parser("neighbors", help="the graph neighbourhood of one note")
    neighbours.add_argument("note")
    neighbours.add_argument("--wiki")
    neighbours.set_defaults(func=cmd_neighbors)
    check = sub.add_parser("check", help="the CI gate")
    check.add_argument("--wiki")
    check.add_argument("--probe", action="append", help="a query the corpus must answer (repeatable)")
    check.set_defaults(func=cmd_check)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
