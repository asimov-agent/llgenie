"""The docs/ link graph: every reference document reachable from the map, every link real.

Issue #6214. The gate is a graph walk from docs/ARCHITECTURE.md with two failure modes: a
document the map cannot reach, and a link that resolves to nothing.
"""
from __future__ import annotations

from pathlib import Path

from scripts import doc_graph


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _corpus(root: Path) -> None:
    """A map that reaches two pages, one of which reaches a third."""
    _write(root, "docs/ARCHITECTURE.md", "# Map\n\n- [Engines](ENGINES.md)\n- [Scans](SCANS.md)\n")
    _write(root, "docs/ENGINES.md", "# Engines\n\nBack to [the map](ARCHITECTURE.md).\n")
    _write(root, "docs/SCANS.md", "# Scans\n\nScanners are in [SCANNERS](SCANNERS.md).\n")
    _write(root, "docs/SCANNERS.md", "# Scanners\n\nRun by [the pipeline](SCANS.md).\n")


def test_the_repository_owns_the_map_it_gates_against():
    """A green gate means nothing: it must be measuring the real docs/ tree."""
    root = Path(__file__).resolve().parent.parent
    assert doc_graph.documents(root), "the gate finds no reference document at all"
    assert doc_graph.ROOT_DOC in doc_graph.documents(root)
    assert doc_graph.violations(root) == []
    assert doc_graph.cmd_check(root) == 0


def test_every_reference_document_is_reachable_from_the_map():
    root = Path(__file__).resolve().parent.parent
    reached = doc_graph.reachable_from(root)
    unreachable = sorted(set(doc_graph.documents(root)) - reached)
    assert unreachable == [], f"documents no page links to: {unreachable}"


def test_a_document_nobody_links_to_is_a_finding(tmp_path):
    _corpus(tmp_path)
    _write(tmp_path, "docs/STRAY.md", "# Stray\n\nNothing here links anywhere.\n")
    findings = doc_graph.violations(tmp_path)
    assert len(findings) == 1
    assert "docs/STRAY.md" in findings[0]
    assert "unreachable" in findings[0]
    assert doc_graph.cmd_check(tmp_path) == 1


def test_reaching_a_page_through_an_intermediate_page_counts(tmp_path):
    """The map need not link everything directly; the graph closes over the hops."""
    _corpus(tmp_path)
    _write(tmp_path, "docs/SCANNERS.md", "# Scanners\n\nSee [the map](../docs/ARCHITECTURE.md).\n")
    assert doc_graph.violations(tmp_path) == []
    assert doc_graph.reachable_from(tmp_path) == {
        "docs/ARCHITECTURE.md",
        "docs/ENGINES.md",
        "docs/SCANS.md",
        "docs/SCANNERS.md",
    }


def test_a_link_to_a_missing_file_is_a_finding(tmp_path):
    _corpus(tmp_path)
    _write(tmp_path, "docs/ENGINES.md", "# Engines\n\nSee [the old page](GONE.md).\n")
    findings = doc_graph.violations(tmp_path)
    assert len(findings) == 1
    assert "GONE.md" in findings[0]
    assert "broken link" in findings[0]
    assert doc_graph.cmd_check(tmp_path) == 1


def test_both_spellings_of_a_relative_path_resolve(tmp_path):
    """docs pages are written root-relative and doc-relative; neither is a false positive."""
    _corpus(tmp_path)
    _write(tmp_path, "docs/ENGINES.md",
           "# Engines\n\nThe helper is at [skills/engines/README.md](skills/engines/README.md).\n")
    _write(tmp_path, "skills/engines/README.md", "# Engines helper\n")
    assert doc_graph.broken_links(tmp_path) == []
    assert doc_graph.violations(tmp_path) == []


def test_an_anchor_must_name_a_heading_that_exists(tmp_path):
    _corpus(tmp_path)
    _write(tmp_path, "docs/ENGINES.md",
           "# Engines\n\n## Build rule\n\n[the rule](#build-rule) and [the gone one](#moved-rule).\n")
    broken = doc_graph.broken_links(tmp_path)
    assert len(broken) == 1
    doc, text, target = broken[0]
    assert (doc, text, target) == ("docs/ENGINES.md", "the gone one", "#moved-rule")


def test_an_anchor_into_another_document_is_checked_against_that_document(tmp_path):
    _corpus(tmp_path)
    _write(tmp_path, "docs/ENGINES.md", "# Engines\n\n## Backend selection\n")
    _write(tmp_path, "docs/SCANS.md", "# Scans\n\n[backends](ENGINES.md#backend-selection).\n")
    assert doc_graph.broken_links(tmp_path) == []
    _write(tmp_path, "docs/SCANS.md", "# Scans\n\n[backends](ENGINES.md#backend-selection-hardware).\n")
    assert len(doc_graph.broken_links(tmp_path)) == 1


def test_change_index_fragments_are_rows_not_pages(tmp_path):
    _corpus(tmp_path)
    _write(tmp_path, "docs/changes.d/2026-12-07-note.md", "| 2026-12-07 | a row | #1 |\n")
    docs = doc_graph.documents(tmp_path)
    assert "docs/changes.d/2026-12-07-note.md" not in docs
    assert len(docs) == 4


def test_external_and_mailto_links_are_not_edges(tmp_path):
    _corpus(tmp_path)
    _write(tmp_path, "docs/VISION.md",
           "# Vision\n\n[trending-local-llms](https://github.com/x/y) "
           "and [write us](mailto:me@example.com).\n")
    assert doc_graph.violations(tmp_path) != []  # VISION is not linked from the map
    edges = doc_graph.graph(tmp_path)
    assert edges["docs/VISION.md"] == set()
    assert doc_graph.broken_links(tmp_path) == []


def test_report_prints_and_never_blocks(tmp_path, capsys):
    _corpus(tmp_path)
    _write(tmp_path, "docs/STRAY.md", "# Stray\n")
    assert doc_graph.cmd_report(tmp_path) == 0
    printed = capsys.readouterr().out
    assert "[docs-graph]" in printed
    assert "UNREACHABLE" in printed
    assert "docs/STRAY.md" in printed


def test_the_map_is_the_root_and_is_not_unreachable_itself(tmp_path):
    _corpus(tmp_path)
    reached = doc_graph.reachable_from(tmp_path)
    assert doc_graph.ROOT_DOC in reached
    assert doc_graph.inbound(tmp_path)["docs/ARCHITECTURE.md"] == ["docs/ENGINES.md"]
