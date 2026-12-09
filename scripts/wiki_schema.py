#!/usr/bin/env python3
"""The agent-wiki page contract, and the stages that maintain it (issue #6193).

`agent-wiki/SCHEMA.md` says what a page must look like. This module is the only reader of that
contract, and it is the body of four Makefile targets:

  make wiki-schema-report     print the census of the corpus            (exits 0)
  make check-wiki-schema      fail RED on a finding the baseline lacks  (exits 1)
  make wiki-schema-baseline   re-record the grandfathered debt          (exits 0)
  make wiki-maintain          run every maintenance stage, fail closed  (exits 1 on a red stage)

The existing 1,224 notes are grandfathered in data/wiki-schema-baseline.json: the gate reddens a
NEW violation, never the debt that predates the contract, so the ratchet only tightens. No gate
logic is mocked — every stage reads the real corpus, and the tests point the reader at a fixture
corpus of the same shape.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WIKI_DIR = REPO / "agent-wiki"
FRAGMENT_DIR = REPO / "docs" / "changes.d"
BASELINE_PATH = REPO / "data" / "wiki-schema-baseline.json"

#: pages that hold the contract itself, or are rendered artifacts of the corpus
NON_PAGE_NAMES = {"SCHEMA.md", "index.md", "log.md", "README.md", "AGENTS.md"}

#: `agent-wiki/_meta/` holds the rendered slices of the topic map (issue #6376). They are derived
#: artifacts written by `make wiki-index-build`, not authored pages, so the record contract in
#: SCHEMA.md does not apply to them.
DERIVED_DIRS = {"_meta"}

#: The vocabulary the contract in agent-wiki/SCHEMA.md defines. The graph gate reads these
#: rather than carrying its own list, so the two gates can never disagree about one field
#: (issue #6358).
PAGE_TYPES = {"record", "entity", "archive"}
PAGE_STATUSES = {"draft", "reviewed", "stale", "superseded"}

#: rule id -> the shape a page must have, as a reader sees it in the report
RULES: dict[str, str] = {
    "no-title": "the first line after frontmatter is not an `# ` heading",
    "no-ref": "the page cites no issue or PR (`#<number>`)",
    "entity-thin": "an entity page carries fewer than 2 `[[wikilinks]]`",
    "entity-sources": "an entity page has no `## Sources` section",
    "archive-status": "an archive page carries no `status: superseded` line",
    "orphan-index": "a record note has no docs/changes.d/<stem>.md fragment",
}

#: a record is stale once its date is older than this and it is not archived
STALE_AFTER_DAYS = 120

REF_RE = re.compile(r"#\d+")
WIKILINK_RE = re.compile(r"\[\[[^\]]+\]\]")
DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})-")


def _frontmatter_stripped(text: str) -> str:
    """Drop a leading YAML frontmatter block so the title test sees the real first line."""
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        for i, line in enumerate(lines[1:], start=1):
            if line.strip() == "---":
                return "\n".join(lines[i + 1:])
        return ""
    return text


def page_kind(path: Path) -> str:
    """Given a page path, return its type: record, entity or archive."""
    parts = path.parts
    if "_archive" in parts:
        return "archive"
    if "entities" in parts:
        return "entity"
    return "record"


def pages(wiki_dir: Path) -> list[Path]:
    """Every page in the corpus, sorted by path, contract files excluded."""
    if not wiki_dir.is_dir():
        return []
    out = []
    for path in sorted(wiki_dir.rglob("*.md")):
        if path.name in NON_PAGE_NAMES:
            continue
        if DERIVED_DIRS & set(path.relative_to(wiki_dir).parts[:-1]):
            continue
        out.append(path)
    return out


def find_violations(wiki_dir: Path, fragment_dir: Path) -> list[tuple[str, str]]:
    """Every (path, rule) pair in the corpus that breaks the contract."""
    findings: list[tuple[str, str]] = []
    for path in pages(wiki_dir):
        text = path.read_text(encoding="utf-8", errors="replace")
        body = _frontmatter_stripped(text)
        kind = page_kind(path)

        first = next((line for line in body.splitlines() if line.strip()), "")
        if not first.startswith("# "):
            findings.append((str(path.relative_to(wiki_dir)), "no-title"))
        if not REF_RE.search(text):
            findings.append((str(path.relative_to(wiki_dir)), "no-ref"))
        if kind == "entity":
            if len(WIKILINK_RE.findall(text)) < 2:
                findings.append((str(path.relative_to(wiki_dir)), "entity-thin"))
            if not re.search(r"^## Sources", text, re.M):
                findings.append((str(path.relative_to(wiki_dir)), "entity-sources"))
        if kind == "archive" and "status: superseded" not in text:
            findings.append((str(path.relative_to(wiki_dir)), "archive-status"))
        if kind == "record" and not (fragment_dir / path.name).exists():
            findings.append((str(path.relative_to(wiki_dir)), "orphan-index"))
    return sorted(findings)


def load_baseline(baseline_path: Path) -> set[tuple[str, str]]:
    """The grandfathered debt: (path, rule) pairs recorded when the contract landed."""
    if not baseline_path.exists():
        return set()
    try:
        data = json.loads(baseline_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return set()
    return {(v["path"], v["rule"]) for v in data.get("violations", [])}


def _counts(findings: list[tuple[str, str]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for _, rule in findings:
        counts[rule] = counts.get(rule, 0) + 1
    return counts


def report(wiki_dir: Path, fragment_dir: Path, baseline_path: Path) -> int:
    corpus = pages(wiki_dir)
    findings = find_violations(wiki_dir, fragment_dir)
    baseline = load_baseline(baseline_path)
    new = [f for f in findings if f not in baseline]
    kinds: dict[str, int] = {}
    for path in corpus:
        kinds[page_kind(path)] = kinds.get(page_kind(path), 0) + 1
    print(f"[wiki-schema] {len(corpus)} page(s): "
          + ", ".join(f"{k}={kinds.get(k, 0)}" for k in ("record", "entity", "archive")))
    for rule, count in sorted(_counts(findings).items()):
        print(f"  {rule}: {count} ({RULES[rule]})")
    if not findings:
        print("  no violations")
    print(f"[wiki-schema] grandfathered={len(baseline)} new={len(new)}")
    for path, rule in new:
        print(f"  NEW {rule}: {path}")
    return 0


def check(wiki_dir: Path, fragment_dir: Path, baseline_path: Path) -> int:
    findings = find_violations(wiki_dir, fragment_dir)
    baseline = load_baseline(baseline_path)
    new = [f for f in findings if f not in baseline]
    fixed = [f for f in baseline if f not in findings]
    print(f"[wiki-schema] {len(findings)} violation(s): {len(new)} new, "
          f"{len(findings) - len(new)} grandfathered")
    if not baseline:
        print("  no baseline: run `make wiki-schema-baseline` to grandfather the existing corpus")
    for path, rule in new:
        print(f"  {rule}: {path}  [{RULES[rule]}]")
    if fixed:
        print(f"  baseline is stale: {len(fixed)} recorded violation(s) no longer exist; "
              "run `make wiki-schema-baseline` to shrink the debt")
    return 1 if new else 0


def baseline(wiki_dir: Path, fragment_dir: Path, baseline_path: Path) -> int:
    findings = find_violations(wiki_dir, fragment_dir)
    payload = {
        "violations": [{"path": path, "rule": rule} for path, rule in findings],
        "counts": _counts(findings),
        "pages": len(pages(wiki_dir)),
    }
    baseline_path.parent.mkdir(parents=True, exist_ok=True)
    baseline_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"[wiki-schema] baseline written: {len(findings)} grandfathered violation(s) "
          f"across {payload['pages']} page(s)")
    return 0


def _stem_collisions(wiki_dir: Path) -> list[tuple[str, int]]:
    seen: dict[str, list[str]] = {}
    for path in pages(wiki_dir):
        stem = DATE_RE.sub("", path.stem)
        seen.setdefault(stem, []).append(path.name)
    return sorted((s, len(v)) for s, v in seen.items() if len(v) > 1)


def _stale(wiki_dir: Path, today: date) -> list[str]:
    stale = []
    for path in pages(wiki_dir):
        m = DATE_RE.match(path.name)
        if not m:
            continue
        try:
            when = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            continue
        if (today - when).days > STALE_AFTER_DAYS:
            stale.append(path.name)
    return stale


def maintain(wiki_dir: Path, fragment_dir: Path, baseline_path: Path, today: date) -> int:
    """Run every maintenance stage in order; a gated stage fails closed."""
    rc = 0
    schema_rc = check(wiki_dir, fragment_dir, baseline_path)
    print(f"[wiki-maintain] schema: {'FAIL' if schema_rc else 'OK'}")
    rc = max(rc, schema_rc)

    corpus = pages(wiki_dir)
    records = [p for p in corpus if page_kind(p) == "record"]
    record_names = {p.name for p in records}
    missing = [p for p in records if not (fragment_dir / p.name).exists()]
    extra = [p for p in sorted(fragment_dir.glob("*.md")) if p.name not in record_names] \
        if fragment_dir.is_dir() else []
    print(f"[wiki-maintain] index: {len(records)} record(s), "
          f"{len(missing)} without a fragment, {len(extra)} fragment(s) with no note")

    linked = sum(1 for p in corpus if WIKILINK_RE.search(p.read_text(encoding="utf-8", errors="replace")))
    print(f"[wiki-maintain] links: {linked} of {len(corpus)} page(s) carry a [[wikilink]] "
          "(the link gate lands in issue #6196)")

    collisions = _stem_collisions(wiki_dir)
    print(f"[wiki-maintain] dedupe: {len(collisions)} stem(s) repeat "
          f"({sum(n for _, n in collisions) if collisions else 0} note(s)); merge in issue #6197")

    archived = [p for p in corpus if page_kind(p) == "archive"]
    print(f"[wiki-maintain] archive: {len(archived)} archived page(s) (move rule in issue #6198)")

    stale = _stale(wiki_dir, today)
    print(f"[wiki-maintain] staleness: {len(stale)} note(s) older than {STALE_AFTER_DAYS} days "
          "(the contradiction lint lands in issue #6199)")
    return rc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="the agent-wiki page contract (issue #6193)")
    parser.add_argument("mode", choices=("report", "check", "baseline", "maintain"))
    parser.add_argument("--wiki", default=str(WIKI_DIR))
    parser.add_argument("--fragments", default=str(FRAGMENT_DIR))
    parser.add_argument("--baseline", default=str(BASELINE_PATH))
    parser.add_argument("--today", default=None, help="YYYY-MM-DD, for the staleness stage")
    args = parser.parse_args(argv)
    wiki = Path(args.wiki)
    fragments = Path(args.fragments)
    baseline_path = Path(args.baseline)
    if args.mode == "report":
        return report(wiki, fragments, baseline_path)
    if args.mode == "check":
        return check(wiki, fragments, baseline_path)
    if args.mode == "baseline":
        return baseline(wiki, fragments, baseline_path)
    today = date.fromisoformat(args.today) if args.today else date.today()
    return maintain(wiki, fragments, baseline_path, today)


if __name__ == "__main__":
    sys.exit(main())
