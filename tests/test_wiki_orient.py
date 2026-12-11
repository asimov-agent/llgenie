#!/usr/bin/env python3
"""The orientation seam and its gate (issues #6370, #6369, #6192).

Every rule runs against a real corpus on disk — a fixture tree, not a mock — so the retrieval is
exercised on notes that actually link to each other. Stdlib + the repo's own modules only.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import wiki_graph, wiki_index, wiki_orient


def write_note(root: Path, stem: str, body: str) -> None:
    (root / "agent-wiki" / f"{stem}.md").write_text(body, encoding="utf-8")


@pytest.fixture()
def corpus(tmp_path: Path) -> Path:
    root = tmp_path
    (root / "agent-wiki").mkdir()
    (root / "data").mkdir()
    (root / "docs" / "changes.d").mkdir(parents=True)
    (root / "agent-wiki" / "SCHEMA.md").write_text("# Wiki schema\n\nThe contract.\n", encoding="utf-8")
    write_note(root, "2026-12-01-gate-order",
              "# Gate order\n\nThe registry sync must run before the gate that reads it (issue #6344).\n")
    write_note(root, "2026-12-02-engine-params",
              "# Engine params\n\nEngine parameters for llama.cpp are chosen per architecture "
              "(issue #6341). See [[2026-12-01-gate-order]].\n")
    write_note(root, "2026-12-03-island", "# Island\n\nNo links here.\n")
    (root / "agent-wiki" / "entities").mkdir()
    (root / "agent-wiki" / "entities" / "llama-cpp.md").write_text(
        "# llama.cpp\n\nThe engine this fleet runs. See [[2026-12-02-engine-params]] "
        "and [[2026-12-01-gate-order]].\n\n## Sources\n\n- engine bump record\n", encoding="utf-8")
    wiki_index.build(root)  # renders index.md and seeds log.md
    (root / "data" / "wiki-graph.json").write_text(json.dumps(wiki_graph.build(root)), encoding="utf-8")
    return root


def test_the_corpus_includes_records_and_entity_hubs(corpus: Path) -> None:
    pages = wiki_orient.corpus(corpus)
    stems = {p["stem"] for p in pages}
    assert {"2026-12-01-gate-order", "2026-12-02-engine-params", "2026-12-03-island", "llama-cpp"} <= stems
    kinds = {p["kind"] for p in pages}
    assert kinds == {"record", "entity"}
    counts = wiki_orient.census(corpus)
    assert counts["records"] == 3 and counts["entities"] == 1


def test_bm25_ranks_the_note_that_says_the_word_above_the_note_that_does_not(corpus: Path) -> None:
    pages = wiki_orient.corpus(corpus)
    ranked = [stem for stem, _score in wiki_orient.bm25("engine parameters architecture", pages)]
    assert ranked[0] == "2026-12-02-engine-params"
    assert "2026-12-03-island" not in ranked


def test_a_query_with_no_matching_term_returns_nothing(corpus: Path) -> None:
    assert wiki_orient.bm25("flurbocadmium", wiki_orient.corpus(corpus)) == []
    assert wiki_orient.context(corpus, "flurbocadmium") == []


def test_adjacency_reads_pairs_and_is_symmetric(corpus: Path) -> None:
    adj = wiki_orient.adjacency(corpus)
    assert "2026-12-01-gate-order" in adj["2026-12-02-engine-params"]
    assert "2026-12-02-engine-params" in adj["2026-12-01-gate-order"]
    assert adj.get("2026-12-03-island", set()) == set()  #: an island has no edges at all


def test_a_changed_file_reaches_the_note_it_records_through_the_graph_hop(corpus: Path) -> None:
    #: The engine note mentions the gate note; querying the gate note's own stem pulls the hub in.
    hits = wiki_orient.context(corpus, changed=["agent-wiki/2026-12-01-gate-order.md"], limit=5)
    assert hits, "a changed page must retrieve at least the note that records it"
    assert any(h["path"] == "agent-wiki/2026-12-01-gate-order.md" for h in hits)
    assert any("graph neighbour" in h["why"] for h in hits)


def test_a_page_ranked_by_both_paths_outranks_one_ranked_by_either(corpus: Path) -> None:
    fused = dict(wiki_orient.rrf([["a", "b"], ["b", "c"]]))
    assert fused["b"] > fused["a"] > fused["c"]


def test_census_counts_links_from_the_pages_themselves(corpus: Path) -> None:
    counts = wiki_orient.census(corpus)
    assert counts["linked"] == 2  #: engine-params and the entity hub carry a [[wikilink]]
    assert counts["graph_nodes"] == 7  #: the 3 records + the entity hub + SCHEMA, log and index


def test_a_note_older_than_the_staleness_floor_is_counted(corpus: Path) -> None:
    write_note(corpus, "2026-01-01-old-record", "# Old record\n\nA landing from long ago.\n")
    assert wiki_orient.census(corpus)["stale"] == 1


def test_a_missing_graph_artifact_is_a_violation(corpus: Path) -> None:
    (corpus / "data" / "wiki-graph.json").unlink()
    problems = wiki_orient.find_violations(corpus)
    assert any(p.startswith("graph-missing") for p in problems), problems
    assert wiki_orient.check(corpus) == 1


def test_a_graph_behind_the_corpus_is_a_violation(corpus: Path) -> None:
    graph = json.loads((corpus / "data" / "wiki-graph.json").read_text())
    graph["nodes"] = 2
    (corpus / "data" / "wiki-graph.json").write_text(json.dumps(graph), encoding="utf-8")
    problems = wiki_orient.find_violations(corpus)
    assert any(p.startswith("graph-stale") for p in problems), problems


def test_a_missing_schema_is_a_violation(corpus: Path) -> None:
    (corpus / "agent-wiki" / "SCHEMA.md").unlink()
    assert any(p.startswith("schema-missing") for p in wiki_orient.find_violations(corpus))


def test_check_passes_on_a_consistent_corpus(corpus: Path) -> None:
    assert wiki_orient.check(corpus) == 0


def test_the_brief_reports_the_contract_the_census_and_the_log(corpus: Path) -> None:
    lines = wiki_orient.brief_lines(corpus)
    text = "\n".join(lines)
    assert "[wiki-orient] contract:" in text
    assert "[wiki-orient] corpus: 3 record(s), 1 entity page(s)" in text
    assert "[wiki-orient] graph: 7 node(s)" in text
    assert "[wiki-orient] most recent: 2026-12-03-island" in text
    assert any(line.startswith("[wiki-orient] log:") for line in lines)


def test_context_caps_at_the_requested_limit(corpus: Path) -> None:
    hits = wiki_orient.context(corpus, "engine gate island", limit=2)
    assert len(hits) == 2
    assert all({"path", "title", "score", "why"} <= set(h) for h in hits)
