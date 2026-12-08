#!/usr/bin/env python3
"""The wiki line a PR body must carry: which corpus pages name the area a lane changed (issue #6378).

`make wiki-orient` and `make wiki-context` (issue #6370) read the wiki; nothing yet records that
the read happened. Measured at `origin/main` `8dc5e591d`: 0 of the open agent PR bodies carry a
`Wiki:` line, so a lane that consulted the 1,247-note corpus is indistinguishable from one that
ignored it. This module is the retrieval half of the record: it scans `agent-wiki/` for the files a
lane touched and prints the exact line the body must carry, so the lane copies a verdict instead of
inventing one.

    wiki_line.py line --changed scripts/foo.py tests/test_foo.py   print the line for a change set
    wiki_line.py line --query "wiki line gate"                     the line for a topic

Stdlib only: no subprocess, no network, no model.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
WIKI_DIR = "agent-wiki"
#: The honest negative: a lane that found nothing says so rather than staying silent.
NONE_LINE = "Wiki: none — the corpus has no record of this area"
#: A page counts as naming a file when the file's own name or its stem appears in it.
MAX_PAGES = 5

#: The line a body must carry. `Wiki:` at the start of a line, then the pages or the negative.
WIKI_LINE_RE = re.compile(r"^\s*Wiki:\s*\S.*$", re.MULTILINE)


def pages(root: Path) -> list[Path]:
    """Every wiki page: the dated records, the entity pages, the archive, and the meta plans."""
    base = root / WIKI_DIR
    if not base.is_dir():
        return []
    out = [p for p in base.rglob("*.md")]
    return sorted(p for p in out if p.name not in {"index.md", "SCHEMA.md"})


def _terms(changed: list[str]) -> list[str]:
    """The tokens a page must name: the path, the basename, and the stem before the extension."""
    terms: list[str] = []
    for item in changed:
        name = str(item).strip()
        if not name:
            continue
        terms.append(name)
        stem = Path(name).name
        terms.append(stem)
        dot = stem.rfind(".")
        if dot > 0:
            terms.append(stem[:dot])
    return [t for t in dict.fromkeys(terms) if len(t) >= 4]


def matching_pages(root: Path, terms: list[str], limit: int = MAX_PAGES) -> list[dict]:
    """Pages that name at least one term, ranked by how many distinct terms they name."""
    scored: list[tuple[int, Path]] = []
    for page in pages(root):
        try:
            text = page.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        hits = sum(1 for term in terms if term in text)
        if hits:
            scored.append((hits, page))
    scored.sort(key=lambda pair: (-pair[0], str(pair[1])))
    return [{"path": str(p.relative_to(root)), "hits": h} for h, p in scored[:limit]]


def wiki_line(root: Path, changed: list[str], limit: int = MAX_PAGES) -> str:
    """The copy-ready `Wiki:` line for a change set: the pages, or the honest negative."""
    hits = matching_pages(root, _terms(changed), limit)
    if not hits:
        return NONE_LINE
    return "Wiki: " + "; ".join(hit["path"] for hit in hits)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Print the Wiki: line a PR body must carry (issue #6378).")
    ap.add_argument("cmd", choices=("line", "report"))
    ap.add_argument("--root", default=str(REPO))
    ap.add_argument("--changed", nargs="+", default=[], help="the files this lane touches")
    ap.add_argument("--query", default="", help="topic terms instead of a change set")
    ap.add_argument("--limit", type=int, default=MAX_PAGES)
    a = ap.parse_args(argv)
    root = Path(a.root)
    terms = list(a.changed) + ([a.query] if a.query else [])
    if a.cmd == "report":
        hits = matching_pages(root, _terms(terms) if a.changed else [a.query], a.limit)
        print(f"wiki-line: {len(hits)} page(s) name the change set")
        for hit in hits:
            print(f"  {hit['path']} ({hit['hits']} term(s))")
        return 0
    print(wiki_line(root, terms, a.limit))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
