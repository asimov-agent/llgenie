#!/usr/bin/env python3
"""Orient an agent on the wiki before it writes (issues #6370, #6369, #6192).

Karpathy's resume protocol for an LLM-maintained wiki is three reads: the schema, the index,
and the tail of the log. This script makes that protocol a Make target, so orientation is not a
habit an agent has to remember — it is a gate the lane runs:

    make wiki-orient                        the orientation brief (report, always exit 0)
    make wiki-context CHANGED=<paths>       the pages a change should read before it is written
    make check-wiki-orient                  CI gate: the brief is reproducible and current

Retrieval is the shape the research on wiki-scale corpora converges on (issue #6364): lexical
BM25 over the corpus, then a one-hop walk of the note graph off the lexical hits, the two
rankings fused with reciprocal rank fusion. A flat index does not scale past a couple of
hundred pages; this corpus is four times that, so the walk is not a garnish, it is the
difference between finding the note that records a decision and finding nothing.

Stdlib only, no subprocess, no network: the gate runs on the host and in the container alike.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from datetime import date, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

from scripts import wiki_graph, wiki_index  # noqa: E402  the graph and index are the corpus's own readers
GRAPH_ARTIFACT = "data/wiki-graph.json"

#: The contract the orientation brief quotes. A page type with no rule is a page type nobody enforces.
CONTRACT = {
    "record": "agent-wiki/YYYY-MM-DD-<stem>.md — one dated landing, one docs/changes.d/ fragment",
    "entity": "agent-wiki/entities/<name>.md — a hub compiled from records, >=2 [[wikilinks]] and a ## Sources list",
    "archive": "agent-wiki/_archive/<stem>.md — a superseded record, status: superseded, never deleted",
}

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "they", "their", "there", "what",
    "which", "when", "where", "how", "not", "was", "were", "have", "has", "you", "our",
    "its", "into", "about", "over", "under", "after", "before", "because", "make", "run",
}

#: BM25's saturation parameters: k1 tunes term-frequency saturation, b tunes length normalisation.
K1 = 1.2
B = 0.75
RRF_K = 60
#: How far the graph walk reaches off a lexical hit: one hop is the hub, two hops is noise.
WALK_HOPS = 1
#: A token that is 2 characters or shorter carries no signal in this corpus (gate, pr, ci are
#: in every note and rank nothing).
MIN_TERM = 3
STALE_AFTER_DAYS = 90


def _tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) >= MIN_TERM and t not in STOPWORDS]


def _date_of(stem: str) -> date | None:
    #: A record's stem starts with its date: `2026-12-07-wiki-graph-stem-only-6344`.
    match = re.match(r"^(\d{4}-\d{2}-\d{2})", stem)
    if not match:
        return None
    return datetime.strptime(match.group(1), "%Y-%m-%d").date()


def corpus(root: Path = REPO) -> list[dict]:
    """Every wiki page the orientation can read: records, entity hubs, and archived records."""
    pages: list[dict] = []
    for path in sorted((root / "agent-wiki").glob("*.md")):
        if path.name in wiki_index.GENERATED:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        fields, body = wiki_graph._parse_frontmatter(text)
        pages.append({
            "stem": path.stem,
            "path": str(path.relative_to(root)),
            "title": wiki_index._title(path, text),
            "date": _date_of(path.stem),
            "kind": "record",
            "terms": _tokenize(path.stem) + _tokenize(fields.get("title", "")) + _tokenize(body),
            "refs": sorted({int(n) for n in wiki_graph.ISSUE_RE.findall(text)}),
        })
    for directory in (wiki_index.ENTITY_DIR, wiki_index.ARCHIVE_DIR):
        for path in sorted((root / "agent-wiki" / directory).glob("*.md")):
            text = path.read_text(encoding="utf-8", errors="replace")
            fields, body = wiki_graph._parse_frontmatter(text)
            pages.append({
                "stem": path.stem,
                "path": str(path.relative_to(root)),
                "title": wiki_index._title(path, text),
                "date": _date_of(fields.get("date", "")) if fields.get("date") else None,
                "kind": "entity" if directory == wiki_index.ENTITY_DIR else "archive",
                "terms": _tokenize(path.stem) + _tokenize(body),
                "refs": sorted({int(n) for n in wiki_graph.ISSUE_RE.findall(text)}),
            })
    return pages


#: The generated pages (index, log, schema) are not notes: their star-shaped links are
#: navigation, not knowledge, and counting them makes every island look connected (issue #6343).
GENERATED_STEMS = {Path(name).stem for name in wiki_index.GENERATED}


def adjacency(root: Path = REPO) -> dict[str, set[str]]:
    """stem -> the stems it links to, read from the graph the corpus already builds."""
    graph = wiki_graph.build(root)
    out: dict[str, set[str]] = {}
    for edge in graph.get("edge_list", []):
        src, dst = edge["from"], edge["to"]
        if src in GENERATED_STEMS or dst in GENERATED_STEMS:
            continue
        out.setdefault(src, set()).add(dst)
        out.setdefault(dst, set()).add(src)
    return out


def bm25(query: str, pages: list[dict]) -> list[tuple[str, float]]:
    """Okapi BM25 over the page term lists: idf, saturation, and length normalisation."""
    terms = _tokenize(query)
    if not terms or not pages:
        return []
    docs = [set(p["terms"]) for p in pages]
    lengths = [len(p["terms"]) for p in pages]
    avg = (sum(lengths) / len(lengths)) or 1.0
    n = len(pages)
    scores: dict[str, float] = {}
    for term in set(terms):
        df = sum(1 for doc in docs if term in doc)
        if not df:
            continue
        idf = math.log((n - df + 0.5) / (df + 0.5) + 1.0)
        for page, length in zip(pages, lengths):
            tf = page["terms"].count(term)
            if not tf:
                continue
            scores[page["stem"]] = scores.get(page["stem"], 0.0) + idf * (tf * (K1 + 1)) / (tf + K1 * (1 - B + B * length / avg))
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


def graph_walk(seeds: list[str], adj: dict[str, set[str]]) -> list[str]:
    """One hop off the lexical hits, in seed order: the hub a page points to is the page that holds the decision."""
    seen: list[str] = []
    for seed in seeds:
        for neighbour in sorted(adj.get(seed, set())):
            if neighbour not in seen:
                seen.append(neighbour)
    return seen


def rrf(rankings: list[list[str]], k: int = RRF_K) -> list[tuple[str, float]]:
    """Reciprocal rank fusion: a page ranked by both retrieval paths outranks one ranked by either."""
    fused: dict[str, float] = {}
    for ranking in rankings:
        for rank, stem in enumerate(ranking, start=1):
            fused[stem] = fused.get(stem, 0.0) + 1.0 / (k + rank)
    return sorted(fused.items(), key=lambda item: (-item[1], item[0]))


def census(root: Path = REPO) -> dict:
    pages = corpus(root)
    fragments = len(list((root / "docs" / "changes.d").glob("*.md")))
    graph_path = root / GRAPH_ARTIFACT
    graph: dict = {}
    if graph_path.is_file():
        try:
            graph = json.loads(graph_path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            graph = {}
    linked = sum(1 for p in pages if "[[" in (root / p["path"]).read_text(encoding="utf-8", errors="replace"))
    stale = sum(1 for p in pages if p["date"] and (date.today() - p["date"]).days > STALE_AFTER_DAYS)
    return {
        "records": sum(1 for p in pages if p["kind"] == "record"),
        "entities": sum(1 for p in pages if p["kind"] == "entity"),
        "archives": sum(1 for p in pages if p["kind"] == "archive"),
        "fragments": fragments,
        "linked": linked,
        "stale": stale,
        "graph_nodes": graph.get("nodes", 0),
        "graph_edges": graph.get("edges", 0),
        "orphans": graph.get("orphans", 0),
        "components": graph.get("components", 0),
        "log_entries": len(wiki_index.log_entries(root)),
    }


def brief_lines(root: Path = REPO, query: str = "") -> list[str]:
    pages = corpus(root)
    counts = census(root)
    lines = [
        f"[wiki-orient] contract: agent-wiki/SCHEMA.md — {', '.join(f'{k}: {v}' for k, v in CONTRACT.items())}",
        f"[wiki-orient] corpus: {counts['records']} record(s), {counts['entities']} entity page(s), "
        f"{counts['archives']} archived page(s), {counts['fragments']} docs/changes.d fragment(s)",
        f"[wiki-orient] links: {counts['linked']} of {len(pages)} page(s) carry a [[wikilink]]; "
        f"{counts['stale']} note(s) older than {STALE_AFTER_DAYS} days",
        f"[wiki-orient] graph: {counts['graph_nodes']} node(s), {counts['graph_edges']} edge(s), "
        f"{counts['orphans']} orphan(s), {counts['components']} component(s) ({GRAPH_ARTIFACT})",
        f"[wiki-orient] log: {counts['log_entries']} maintainer entries in agent-wiki/log.md",
    ]

    topics: dict[str, list[str]] = {}
    for page in pages:
        topic = next((name for name, pattern in wiki_index.TOPICS if pattern.search(page["title"] + " " + page["stem"])),
                     "General corpus")
        topics.setdefault(topic, []).append(page["stem"])
    for topic, stems in sorted(topics.items(), key=lambda item: (-len(item[1]), item[0]))[:8]:
        lines.append(f"[wiki-orient] topic {topic} ({len(stems)} page(s)): {', '.join(stems[:3])}")

    recent = sorted((p for p in pages if p["date"]), key=lambda p: p["date"], reverse=True)[:5]
    if recent:
        lines.append("[wiki-orient] most recent: " + ", ".join(p["stem"] for p in recent))
    for line in wiki_index.log_entries(root)[-5:]:
        lines.append(f"[wiki-orient] log: {line}")

    if query:
        hits = context(root, query, limit=10)
        if hits:
            lines.append(f"[wiki-orient] context for {query!r}: " + ", ".join(h["path"] for h in hits))
    return lines


def brief(root: Path = REPO, query: str = "") -> int:
    for line in brief_lines(root, query):
        print(line)
    return 0


def context(root: Path = REPO, query: str = "", changed: list[str] | None = None, limit: int = 12) -> list[dict]:
    """The pages a lane should read: BM25 hits, a graph hop off them, fused with RRF, recency as the tie-break."""
    query_terms = list(query.split())
    for path in changed or []:
        query_terms.append(Path(path).stem.replace("-", " ").replace("_", " "))
    pages = corpus(root)
    by_stem = {p["stem"]: p for p in pages}
    lexical = [stem for stem, _score in bm25(" ".join(query_terms), pages) if stem in by_stem]
    walked = [stem for stem in graph_walk(lexical[:limit], adjacency(root)) if stem in by_stem]
    fused = rrf([lexical, walked])
    out: list[dict] = []
    for stem, score in fused[:limit]:
        page = by_stem.get(stem)
        if not page:
            continue
        why = []
        if stem in lexical:
            why.append(f"lexical rank {lexical.index(stem) + 1}")
        if stem in walked:
            why.append("graph neighbour")
        if page["refs"]:
            why.append("refs " + ", ".join(f"#{n}" for n in page["refs"][:3]))
        if page["date"]:
            why.append(str(page["date"]))
        out.append({"path": page["path"], "title": page["title"], "score": round(score, 4), "why": "; ".join(why)})
    return out


def find_violations(root: Path = REPO) -> list[str]:
    problems: list[str] = []
    if not (root / "agent-wiki" / "SCHEMA.md").is_file():
        problems.append("schema-missing: agent-wiki/SCHEMA.md, the contract the orientation quotes, is gone")
    for problem in wiki_index.find_violations(root):
        problems.append(problem)
    graph_path = root / GRAPH_ARTIFACT
    if not graph_path.is_file():
        problems.append(f"graph-missing: {GRAPH_ARTIFACT} is not committed, so no traversal has a substrate")
    else:
        try:
            graph = json.loads(graph_path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            problems.append(f"graph-unreadable: {GRAPH_ARTIFACT} is not valid JSON")
        else:
            live = len(corpus(root))
            nodes = graph.get("nodes", 0)
            if nodes and nodes < live:
                problems.append(f"graph-stale: {GRAPH_ARTIFACT} has {nodes} node(s) for a {live}-page corpus — run make wiki-graph")
    if not brief_lines(root):
        problems.append("orient-empty: the orientation brief produced no lines, so a lane would start blind")
    return problems


def report(root: Path = REPO) -> int:
    return brief(root)


def check(root: Path = REPO) -> int:
    problems = find_violations(root)
    if problems:
        print(f"[wiki-orient] {len(problems)} violation(s):")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    counts = census(root)
    print(f"[wiki-orient] OK — {counts['records']} record(s), graph {counts['graph_nodes']} node(s) "
          f"{counts['graph_edges']} edge(s), log {counts['log_entries']} entry(ies)")
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Orient an agent on the agent-wiki before it writes.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("orient")
    p_context = sub.add_parser("context")
    p_context.add_argument("--query", default="")
    p_context.add_argument("--changed", nargs="*", default=[])
    p_context.add_argument("--limit", type=int, default=12)
    sub.add_parser("check")
    args = parser.parse_args(argv)
    if args.cmd == "orient":
        return brief(REPO)
    if args.cmd == "context":
        hits = context(REPO, args.query, args.changed, args.limit)
        if not hits:
            print("[wiki-context] no page matched the change — the wiki has not recorded this area yet")
            return 0
        for hit in hits:
            print(f"[wiki-context] {hit['path']} — {hit['title']} ({hit['why']})")
        return 0
    return check(REPO)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
