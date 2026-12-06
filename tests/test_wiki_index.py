"""The wiki index and log renderer (issue #6194).

Every test builds a fixture corpus in a temp directory: the renderer takes a root, so the gate is
provable without touching the real 1,225-note corpus.
"""
from __future__ import annotations

import re
import tempfile
from pathlib import Path

from scripts.wiki_index import (TOPICS, append, build, check, find_violations, log_entries,
                               pages, render_index, report)

NOTE = """# {title}

## What was done
- verified against the spec (issue #{issue})
"""


def _root(pages_spec: list[tuple[str, str, int]]) -> Path:
    root = Path(tempfile.mkdtemp())
    wiki = root / "agent-wiki"
    wiki.mkdir()
    for stem, title, issue in pages_spec:
        (wiki / f"{stem}.md").write_text(NOTE.format(title=title, issue=issue))
    return root


def test_the_index_lists_every_note_with_its_topic_and_refs():
    root = _root([("2026-11-01-engine-params", "engine launch parameters", 12),
                  ("2026-11-02-ci-gate", "the CI gate wiring", 13)])
    text = render_index(root)
    assert "2 active page(s) in 2 topic(s)" in text
    assert "Engines and inference servers (1 page(s))" in text
    assert "[engine launch parameters](2026-11-01-engine-params.md) — 2026-11-01 — #12" in text


def test_building_twice_is_byte_identical():
    root = _root([("2026-11-01-a", "first record", 1), ("2026-11-02-b", "second record", 2)])
    build(root)
    first = (root / "agent-wiki" / "index.md").read_text()
    build(root)
    assert (root / "agent-wiki" / "index.md").read_text() == first


def test_a_missing_index_is_a_violation():
    root = _root([("2026-11-01-a", "first record", 1)])
    problems = find_violations(root)
    assert any(p.startswith("index-missing") for p in problems)
    assert check(root) == 1


def test_a_hand_edited_index_is_stale():
    root = _root([("2026-11-01-a", "first record", 1)])
    build(root)
    index = root / "agent-wiki" / "index.md"
    index.write_text(index.read_text().replace("first record", "hand-written summary"))
    assert check(root) == 1
    assert any(p.startswith("index-stale") for p in find_violations(root))


def test_a_note_added_after_the_render_is_unlisted():
    root = _root([("2026-11-01-a", "first record", 1)])
    build(root)
    (root / "agent-wiki" / "2026-11-05-z.md").write_text(NOTE.format(title="new record", issue=9))
    problems = find_violations(root)
    assert any(p == "index-unlisted: 2026-11-05-z.md exists and the index does not name it"
               for p in problems)
    assert check(root) == 1


def test_an_index_entry_for_a_deleted_page_is_dangling():
    root = _root([("2026-11-01-a", "first record", 1), ("2026-11-02-b", "second record", 2)])
    build(root)
    (root / "agent-wiki" / "2026-11-02-b.md").unlink()
    problems = find_violations(root)
    assert any(p.startswith("index-dangling") for p in problems)
    assert check(root) == 1


def test_a_note_without_a_heading_is_still_indexed_by_its_stem():
    root = Path(tempfile.mkdtemp())
    wiki = root / "agent-wiki"
    wiki.mkdir()
    (wiki / "2026-11-03-bare.md").write_text("no heading here, only issue #7\n")
    build(root)
    text = render_index(root)
    assert "[2026-11-03-bare](2026-11-03-bare.md)" in text
    assert check(root) == 0


def test_report_prints_and_never_fails_even_with_defects():
    root = _root([("2026-11-01-a", "first record", 1)])
    assert report(root) == 0
    assert check(root) == 1


def test_build_seeds_the_log_and_check_passes():
    root = _root([("2026-11-01-a", "first record", 1)])
    build(root)
    assert check(root) == 0
    assert len(log_entries(root)) == 1


def test_append_is_the_only_way_a_line_reaches_the_log():
    root = _root([("2026-11-01-a", "first record", 1)])
    build(root)
    assert append("merged 3 duplicate stems", root) == 0
    entries = log_entries(root)
    assert len(entries) == 2
    assert re.match(r"^- \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z merged 3 duplicate stems$", entries[-1])
    assert append("", root) == 2


def test_entity_and_archive_pages_are_sections_not_notes():
    root = _root([("2026-11-01-a", "first record", 1)])
    (root / "agent-wiki" / "entities").mkdir()
    (root / "agent-wiki" / "entities" / "registry-gate.md").write_text("# registry gate\n\nsee #5\n")
    (root / "agent-wiki" / "_archive").mkdir()
    (root / "agent-wiki" / "_archive" / "2026-01-01-old.md").write_text("# old decision\n\nsee #6\n")
    build(root)
    text = render_index(root)
    assert "## Entities (1 page(s))" in text
    assert "## Archived (1 page(s))" in text
    assert "entities/registry-gate.md" in text
    assert len(pages(root)) == 1
    assert check(root) == 0


def test_topics_cover_the_corpus_without_a_default_bucket_for_domain_notes():
    root = _root([("2026-11-01-a", "engine launch parameters for llama.cpp", 1),
                  ("2026-11-02-b", "the registry sync gate", 2),
                  ("2026-11-03-c", "SOUL file length", 3)])
    by_topic = {p["topic"] for p in pages(root)}
    assert by_topic == {"Engines and inference servers",
                        "Registry, models and quantization",
                        "Agent instructions and profiles"}
    assert all(name in {name_ for name_, _ in TOPICS} for name in by_topic)
