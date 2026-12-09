"""The wiki entry point: a topic map plus derived slices inside declared budgets (issues #6194, #6376).

Every test builds a fixture corpus in a temp directory: the renderer takes a root, so the gate is
provable without touching the real 1,257-note corpus.
"""
from __future__ import annotations

import re
import tempfile
from pathlib import Path

from scripts.wiki_index import (MAP_MAX_BYTES, MAP_MAX_LINES, META_DIR, SLICE_MAX_BYTES,
                               SLICE_MAX_PAGES, TOPICS, append, artifacts, build, check,
                               find_violations, log_entries, pages, render_index, report,
                               topic_slices)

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


def test_the_map_names_every_topic_and_links_the_slice_that_holds_it():
    root = _root([("2026-11-01-engine-params", "engine launch parameters", 12),
                  ("2026-11-02-ci-gate", "the CI gate wiring", 13)])
    build(root)
    text = render_index(root)
    assert "2 page(s) in 2 topic(s)" in text
    assert ("**Engines and inference servers** — 1 page(s) — "
            "[engines-and-inference-servers.md](_meta/engines-and-inference-servers.md)") in text
    slice_text = (root / "agent-wiki" / META_DIR / "engines-and-inference-servers.md").read_text()
    assert "[engine launch parameters](../2026-11-01-engine-params.md) — 2026-11-01 — #12" in slice_text
    assert check(root) == 0


def test_the_map_never_carries_the_flat_page_list():
    root = _root([(f"2026-11-{day:02d}-note", f"note {day}", day) for day in range(1, 21)])
    build(root)
    text = (root / "agent-wiki" / "index.md").read_text()
    assert text.count("\n- **") == len(topic_slices(root))
    assert "../2026-11-01-note.md" not in text
    assert len(text.splitlines()) <= MAP_MAX_LINES


def test_building_twice_is_byte_identical():
    root = _root([("2026-11-01-a", "first record", 1), ("2026-11-02-b", "second record", 2)])
    build(root)
    first = [(rel, (root / "agent-wiki" / rel).read_text()) for rel, _, _ in artifacts(root)]
    build(root)
    second = [(rel, (root / "agent-wiki" / rel).read_text()) for rel, _, _ in artifacts(root)]
    assert first == second


def test_a_missing_index_is_a_violation():
    root = _root([("2026-11-01-a", "first record", 1)])
    problems = find_violations(root)
    assert any(p.startswith("index-missing") for p in problems)
    assert check(root) == 1


def test_a_hand_edited_map_is_stale():
    root = _root([("2026-11-01-a", "first record", 1)])
    build(root)
    index = root / "agent-wiki" / "index.md"
    index.write_text(index.read_text().replace("Unclassified records", "My own list"))
    assert check(root) == 1
    assert any(p.startswith("index-stale") for p in find_violations(root))


def test_a_hand_edited_slice_is_stale():
    root = _root([("2026-11-01-a", "first record", 1)])
    build(root)
    path = root / "agent-wiki" / META_DIR / "unclassified-records.md"
    path.write_text(path.read_text().replace("# Unclassified records", "# My own list"))
    assert check(root) == 1
    assert any(p.startswith("slice-stale") for p in find_violations(root))


def test_a_note_added_after_the_render_is_unlisted():
    root = _root([("2026-11-01-a", "first record", 1)])
    build(root)
    (root / "agent-wiki" / "2026-11-05-z.md").write_text(NOTE.format(title="new record", issue=9))
    problems = find_violations(root)
    assert any(p == "index-unlisted: 2026-11-05-z.md exists and no slice names it"
               for p in problems)
    assert check(root) == 1


def test_a_page_deleted_after_the_render_leaves_a_dangling_slice_link():
    root = _root([("2026-11-01-a", "first record", 1), ("2026-11-02-b", "second record", 2)])
    build(root)
    (root / "agent-wiki" / "2026-11-02-b.md").unlink()
    problems = find_violations(root)
    assert any(p.startswith("slice-dangling") for p in problems)
    assert check(root) == 1


def test_a_slice_file_the_build_does_not_render_is_a_finding():
    root = _root([("2026-11-01-a", "first record", 1)])
    build(root)
    (root / "agent-wiki" / META_DIR / "hand-written-topic.md").write_text("# hand written\n")
    problems = find_violations(root)
    assert any(p.startswith("slice-stray") for p in problems)
    assert check(root) == 1


def test_a_topic_bigger_than_the_cap_is_split_into_slices_under_the_cap():
    root = _root([(f"2026-{month:02d}-{day:02d}-engine", f"engine record {month}-{day}", day)
                 for month in range(1, 13) for day in range(1, 31)])
    build(root)
    entry = next(e for e in topic_slices(root) if e["topic"] == "Engines and inference servers")
    assert len(entry["pages"]) > SLICE_MAX_PAGES
    assert entry["split"] and len(entry["parts"]) > 1
    for _label, rel, group in entry["parts"]:
        assert len(group) <= SLICE_MAX_PAGES
        assert len((root / "agent-wiki" / rel).read_text().encode()) <= SLICE_MAX_BYTES
    sub_map = (root / "agent-wiki" / META_DIR / "engines-and-inference-servers.md").read_text()
    assert "**Engines and inference servers — 2026-11**" in sub_map
    assert check(root) == 0


def test_a_slice_over_the_declared_budget_reddens_the_gate():
    root = _root([("2026-11-01-a", "first record", 1)])
    build(root)
    pad = "x" * 180
    path = root / "agent-wiki" / META_DIR / "unclassified-records.md"
    path.write_text("# Unclassified records\n\n" + "\n".join(
        f"- [{pad}note {i}](../2026-11-01-a.md) — 2026-11-01 — #1"
        for i in range(SLICE_MAX_PAGES + 1)) + "\n")
    problems = find_violations(root)
    assert any(p.startswith("slice-pages") for p in problems)
    assert any(p.startswith("slice-budget") for p in problems)
    assert check(root) == 1


def test_a_note_without_a_heading_is_still_indexed_by_its_stem():
    root = Path(tempfile.mkdtemp())
    wiki = root / "agent-wiki"
    wiki.mkdir()
    (wiki / "2026-11-03-bare.md").write_text("no heading here, only issue #7\n")
    build(root)
    slice_text = (root / "agent-wiki" / META_DIR / "unclassified-records.md").read_text()
    assert "[2026-11-03-bare](../2026-11-03-bare.md)" in slice_text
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


def test_entity_and_archive_pages_get_their_own_slices():
    root = _root([("2026-11-01-a", "first record", 1)])
    (root / "agent-wiki" / "entities").mkdir()
    (root / "agent-wiki" / "entities" / "registry-gate.md").write_text("# registry gate\n\nsee #5\n")
    (root / "agent-wiki" / "_archive").mkdir()
    (root / "agent-wiki" / "_archive" / "2026-01-01-old.md").write_text("# old decision\n\nsee #6\n")
    build(root)
    text = render_index(root)
    assert "**Entities** — 1 page(s) — [entities.md](_meta/entities.md)" in text
    assert "**Archived** — 1 page(s) — [archived.md](_meta/archived.md)" in text
    entities_slice = (root / "agent-wiki" / META_DIR / "entities.md").read_text()
    assert "../entities/registry-gate.md" in entities_slice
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


def test_the_committed_corpus_sits_inside_the_declared_budgets():
    """The budget means something for the real wiki, not only for fixtures (issue #6376)."""
    repo = Path(__file__).resolve().parent.parent
    assert check(repo) == 0
    index = (repo / "agent-wiki" / "index.md").read_text()
    assert len(index.splitlines()) <= MAP_MAX_LINES
    assert len(index.encode()) <= MAP_MAX_BYTES
    for _rel, kind, rendered in artifacts(repo):
        if kind == "slice":
            assert len(rendered.encode()) <= SLICE_MAX_BYTES
            assert len(re.findall(r"^- \[", rendered, re.M)) <= SLICE_MAX_PAGES
