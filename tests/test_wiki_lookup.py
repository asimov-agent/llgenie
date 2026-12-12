#!/usr/bin/env python3
"""The wiki query engine and its gate (issue #6572).

Every rule is exercised against a real corpus written to disk in a fixture checkout - a note that
matches, a note linked from it, and a note that answers nothing - so the ranking, the graph
expansion and the staleness red are observed, not asserted.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import wiki_lookup as wl


@pytest.fixture()
def checkout(tmp_path: Path) -> Path:
    """A repo-shaped checkout: Makefile, agent-wiki/, data/wiki-graph.json."""
    (tmp_path / "agent-wiki").mkdir()
    (tmp_path / "data").mkdir()
    (tmp_path / "Makefile").write_text("all:\n\tpython3 scripts/wiki_lookup.py check\n")
    (tmp_path / "agent-wiki" / "2026-12-01-preflight-gate.md").write_text(
        "# The lane preflight gate\n\n"
        "A lane runs the fast gates before it pushes. See [[2026-12-02-roster]] "
        "for the roster.\n"
    )
    (tmp_path / "agent-wiki" / "2026-12-02-roster.md").write_text(
        "# The roster a lane runs before it pushes\n\nQuizzes about quokkas, nothing here.\n"
    )
    (tmp_path / "agent-wiki" / "2026-12-03-unrelated.md").write_text(
        "---\ntitle: Unrelated\n---\n\n# Unrelated\n\nQuizzes about quokkas.\n"
    )
    graph = {"nodes": 3, "edges": 1, "dangling": [],
            "graph": [{"note": "2026-12-01-preflight-gate", "out": ["2026-12-02-roster"],
                       "in": []},
                      {"note": "2026-12-02-roster", "out": [],
                       "in": ["2026-12-01-preflight-gate"]},
                      {"note": "2026-12-03-unrelated", "out": [], "in": []}]}
    (tmp_path / "data" / "wiki-graph.json").write_text(json.dumps(graph))
    return tmp_path


def test_a_query_ranks_the_note_that_answers_it(checkout: Path):
    # Given the fixture corpus
    index = wl.Index(checkout / "agent-wiki")
    # When a query is run
    hits = index.lookup("preflight gate", limit=5)
    # Then the matching note is the top answer and its path is relative to the checkout
    assert hits and hits[0]["note"] == "2026-12-01-preflight-gate"
    assert hits[0]["path"] == "agent-wiki/2026-12-01-preflight-gate.md"
    assert hits[0]["via"] == "bm25"


def test_a_linked_note_expands_the_answer_one_hop(checkout: Path):
    # Given a note that matches and a linked note that does not contain the term
    index = wl.Index(checkout / "agent-wiki")
    # When the query runs
    hits = {hit["note"]: hit for hit in index.lookup("preflight gate", limit=5)}
    # Then the neighbour is in the answer, marked with the note it came from, below the match
    assert "2026-12-02-roster" in hits
    neighbour = hits["2026-12-02-roster"]
    assert neighbour["via"] == "graph:2026-12-01-preflight-gate"
    assert neighbour["score"] < hits["2026-12-01-preflight-gate"]["score"]


def test_an_unmatched_query_answers_nothing(checkout: Path):
    # Given the fixture corpus
    index = wl.Index(checkout / "agent-wiki")
    # When a query matches no note
    # Then the answer is empty and the renderer says so
    assert index.lookup("quokka") == []
    assert wl.render([]) == "[wiki-lookup] no note answers the query"


def test_the_root_resolves_to_the_checkout_the_command_runs_in(checkout: Path, monkeypatch):
    # Given a working directory that is a checkout
    monkeypatch.chdir(checkout)
    # When the wiki root is resolved with no argument
    root = wl.wiki_root(None)
    # Then it is that checkout's agent-wiki, not the main clone's
    assert root == checkout / "agent-wiki"
    assert wl.repo_of(root) == checkout


def test_neighbors_lists_the_graph_neighbourhood(checkout: Path):
    # Given the fixture graph
    index = wl.Index(checkout / "agent-wiki")
    # When one note's neighbourhood is asked for
    neighbours = index.neighbours("2026-12-01-preflight-gate")
    # Then the linked note is there
    assert neighbours == ["2026-12-02-roster"]


def test_check_passes_on_a_current_corpus(checkout: Path):
    # Given a corpus whose committed graph matches the notes on disk
    # When the gate runs
    rc = wl.main(["check", "--wiki", str(checkout / "agent-wiki"),
                  "--probe", "preflight", "--probe", "gate"])
    # Then it is green
    assert rc == 0


def test_check_reds_when_the_committed_graph_is_stale(checkout: Path, capsys):
    # Given a graph that no longer matches the notes on disk
    graph = json.loads((checkout / "data" / "wiki-graph.json").read_text())
    graph["nodes"] = 2
    (checkout / "data" / "wiki-graph.json").write_text(json.dumps(graph))
    # When the gate runs
    rc = wl.main(["check", "--wiki", str(checkout / "agent-wiki")])
    # Then it fails and names the disagreement
    assert rc == 1
    out = capsys.readouterr().out
    assert "the committed graph has 2 nodes, the tree has 3 notes" in out


def test_check_reds_when_a_query_answers_nothing(checkout: Path, monkeypatch, capsys):
    # Given probe queries the corpus cannot answer
    # When the gate runs with a probe the corpus cannot answer
    rc = wl.main(["check", "--wiki", str(checkout / "agent-wiki"), "--probe", "quokka"])
    # Then it fails and names the probe
    assert rc == 1
    assert "the probe query 'quokka' returns nothing" in capsys.readouterr().out


def test_check_reds_when_the_wiki_is_missing(tmp_path: Path):
    # Given a checkout with no agent-wiki directory
    # When the gate runs
    rc = wl.main(["check", "--wiki", str(tmp_path / "agent-wiki")])
    # Then it fails closed
    assert rc == 1
