#!/usr/bin/env python3
"""The wiki graph builder and its gate (issue #6186).

Every rule the gate enforces is exercised against a real corpus on disk - a fixture tree, not a
mocked one - so a note that is written wrong reddens the gate and a note that is written right
passes it. Stdlib + the repo's own module only.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import wiki_graph as wg


def write_note(root: Path, stem: str, body: str) -> None:
    (root / "agent-wiki" / f"{stem}.md").write_text(body, encoding="utf-8")


@pytest.fixture()
def corpus(tmp_path: Path) -> Path:
    root = tmp_path
    (root / "agent-wiki").mkdir()
    (root / "data").mkdir()
    write_note(root, "2026-12-01-lane-a", "# Lane A\n\nSee [[2026-12-02-lane-b]] for the follow-up.\n")
    write_note(root, "2026-12-02-lane-b", "# Lane B\n\nBuilt on [[Lane A|the first lane]].\n")
    write_note(root, "2026-12-03-island", "# Island\n\nNo links here.\n")
    return root


def test_every_wikilink_is_an_edge_and_a_note_without_one_is_an_orphan(corpus: Path) -> None:
    graph = wg.build(corpus)
    assert graph["nodes"] == 3
    assert graph["edges"] == 2
    assert graph["orphans"] == 1
    assert graph["orphan_notes"] == ["2026-12-03-island"]
    assert graph["components"] == 1


def test_a_note_resolves_by_stem_and_by_title(corpus: Path) -> None:
    graph = wg.build(corpus)
    edges = {(edge["from"], edge["to"]) for edge in graph["edge_list"]}
    assert ("2026-12-01-lane-a", "2026-12-02-lane-b") in edges
    #: [[Lane A|the first lane]] resolves through the H1 title, not the filename
    assert ("2026-12-02-lane-b", "2026-12-01-lane-a") in edges
    assert graph["dangling"] == []


def test_a_link_to_a_note_that_does_not_exist_is_a_finding(corpus: Path) -> None:
    write_note(corpus, "2026-12-04-dangler", "# Dangler\n\nSee [[2026-12-31-nonexistent]].\n")
    problems = wg.findings(corpus)
    assert any("2026-12-04-dangler.md: link to '2026-12-31-nonexistent' resolves to nothing "
               "in the repo tree" in p for p in problems), problems


def test_the_committed_artifact_mirrors_stems_not_dated_titles(corpus: Path) -> None:
    #: Given a note whose dated title is prose a stem cannot carry
    write_note(corpus, "2026-12-06-naming",
               "# 2026-12-06 - the launchers were renamed across the whole tree\n\n"
               "Built on [[Lane A|the first lane]].\n")
    #: When the graph is written to its committed path
    wg.cmd_write(corpus)
    text = (corpus / "data" / "wiki-graph.json").read_text(encoding="utf-8")
    #: Then the artifact records the note by stem and carries none of its title prose
    assert "2026-12-06-naming" in text
    assert "renamed across the whole tree" not in text
    assert all("title" not in node for node in json.loads(text)["graph"])


def test_a_shell_bracket_class_is_not_read_as_a_link(corpus: Path) -> None:
    write_note(corpus, "2026-12-05-shell", "# Shell\n\nSplit on `[[:space:]]`.\n")
    graph = wg.build(corpus)
    assert graph["dangling"] == []
    assert "2026-12-05-shell" in graph["orphan_notes"]


def test_frontmatter_related_entries_are_edges_too(corpus: Path) -> None:
    write_note(corpus, "2026-12-06-front",
              "---\ntype: decision\nstatus: reviewed\nlast-reviewed: 2026-12-06\n"
              'related: ["[[2026-12-01-lane-a]]"]\n---\n\n# Front\n\nNothing else.\n')
    graph = wg.build(corpus)
    edges = {(edge["from"], edge["to"]) for edge in graph["edge_list"]}
    assert ("2026-12-06-front", "2026-12-01-lane-a") in edges
    wg.cmd_write(corpus)
    assert wg.findings(corpus) == []


def test_removing_a_link_is_a_finding(corpus: Path) -> None:
    wg.cmd_write(corpus)
    #: the edge between lane-a and lane-b is deleted, and nothing replaces it
    write_note(corpus, "2026-12-02-lane-b", "# Lane B\n\nStand-alone now.\n")
    problems = wg.findings(corpus)
    assert any("the graph lost edges" in p for p in problems), problems
    assert any("data/wiki-graph.json is stale" in p for p in problems), problems


def test_off_schema_frontmatter_is_a_finding(corpus: Path) -> None:
    write_note(corpus, "2026-12-07-bad",
              "---\ntype: widget\nstatus: maybe\nlast-reviewed: 06/12/2026\nmystery: yes\n---\n\n# Bad\n\n")
    problems = wg.findings(corpus)
    assert any("type 'widget' is not one of" in p for p in problems), problems
    assert any("status 'maybe' is not one of" in p for p in problems), problems
    assert any("last-reviewed '06/12/2026' is not YYYY-MM-DD" in p for p in problems), problems
    assert any("frontmatter key 'mystery' is not part of the schema" in p for p in problems), problems


def test_a_link_inside_code_is_an_example_not_an_edge(corpus: Path) -> None:
    write_note(corpus, "2026-12-10-example",
              "# Example\n\nWrite links like `[[some-note]]`:\n\n```\n[[another-note]]\n```\n")
    graph = wg.build(corpus)
    assert graph["dangling"] == []
    assert "2026-12-10-example" in graph["orphan_notes"]


def test_a_note_that_links_to_itself_is_a_finding(corpus: Path) -> None:
    write_note(corpus, "2026-12-08-self", "# Self\n\nSee [[2026-12-08-self]].\n")
    assert any("links to itself" in p for p in wg.findings(corpus))


def test_the_orphan_ratchet_is_shrink_only(corpus: Path) -> None:
    wg.cmd_write(corpus)
    baseline = json.loads((corpus / "data/wiki-graph-baseline.json").read_text())
    assert baseline["orphans"] == 1
    #: one more island: the recorded baseline is exceeded
    write_note(corpus, "2026-12-09-another-island", "# Another island\n\nNothing links it.\n")
    problems = wg.findings(corpus)
    assert any("orphan count grew from the recorded 1 to 2" in p for p in problems), problems
    #: retiring an orphan (linking it in) is allowed and lowers the number
    write_note(corpus, "2026-12-09-another-island",
              "# Another island\n\nNow connected to [[2026-12-01-lane-a]].\n")
    assert not any("orphan count grew" in p for p in wg.findings(corpus))


def test_a_stale_committed_graph_is_a_finding(corpus: Path) -> None:
    wg.cmd_write(corpus)
    assert wg.cmd_check(corpus) == 0
    payload = json.loads((corpus / "data/wiki-graph.json").read_text())
    payload["nodes"] = 999
    (corpus / "data/wiki-graph.json").write_text(json.dumps(payload), encoding="utf-8")
    problems = wg.findings(corpus)
    assert any("data/wiki-graph.json is stale" in p for p in problems), problems
    assert wg.cmd_check(corpus) == 1


def test_the_report_numbers_are_the_numbers_the_tree_has(corpus: Path) -> None:
    graph = wg.build(corpus)
    problems = wg.findings(corpus)
    #: with no dangling links and no artifact yet, the ONLY findings are the two missing files
    assert len(problems) == 2, problems
    assert graph["issues"] == 0
    assert graph["linked_nodes"] == 2


def test_write_leaves_an_artifact_the_gate_accepts(corpus: Path) -> None:
    assert wg.cmd_write(corpus) == 0
    payload = json.loads((corpus / "data/wiki-graph.json").read_text(encoding="utf-8"))
    assert payload["nodes"] == 3 and payload["edges"] == 2 and payload["orphans"] == 1
    assert wg.cmd_check(corpus) == 0


def test_the_real_repo_corpus_is_measurable_not_fabricated() -> None:
    root = Path(wg.REPO)
    if not (root / "agent-wiki").is_dir():
        pytest.skip("the repo wiki is not in this checkout")
    graph = wg.build(root)
    notes = wg._notes(root)
    assert graph["nodes"] == len(notes)
    assert graph["linked_nodes"] + graph["orphans"] == graph["nodes"]
    assert graph["components"] <= graph["linked_nodes"]


def test_a_markdown_link_to_a_real_repo_file_is_resolved_not_dangling(tmp_path: Path) -> None:
    """Obsidian sees a link to a workflow as unresolved in the vault; the gate uses the tree.

    Given: a note that links to a workflow file that exists in the repo
    When:  the graph is built
    Then:  the link is recorded as a file reference, not a dangling link (issue #6344)
    """
    root = tmp_path
    (root / "agent-wiki").mkdir()
    (root / "data").mkdir()
    (root / ".github" / "workflows").mkdir(parents=True)
    (root / ".github" / "workflows" / "registry-sync.yml").write_text("name: registry-sync\n", encoding="utf-8")
    write_note(root, "2026-11-07-label-refusal",
              "# Label refusal\n\nThe [registry-sync](.github/workflows/registry-sync.yml) step died.\n")
    write_note(root, "2026-11-08-follow-up", "# Follow-up\n\nFollows [[2026-11-07-label-refusal]].\n")

    graph = wg.build(root)
    assert graph["dangling"] == []
    assert {"note": "2026-11-07-label-refusal", "target": ".github/workflows/registry-sync.yml"} in graph["references"]
    assert wg.cmd_write(root) == 0
    assert wg.cmd_check(root) == 0


def test_a_markdown_link_to_a_target_that_exists_nowhere_is_a_finding(tmp_path: Path) -> None:
    """Given: a note linking to a file that is nowhere in the tree
    When:  the gate runs
    Then:  it exits 1 and names the unresolved target (issue #6344)"""
    root = tmp_path
    (root / "agent-wiki").mkdir()
    (root / "data").mkdir()
    write_note(root, "2026-12-06-fleet-map", "# Fleet map\n\nSee [the contract](2026-12-06-wiki-schema-contract.md).\n")
    graph = wg.build(root)
    assert graph["dangling"] == [{"note": "2026-12-06-fleet-map", "target": "2026-12-06-wiki-schema-contract.md"}]
    assert wg.cmd_check(root) == 1
    problems = wg.findings(root)
    assert any("resolves to nothing" in p for p in problems)


def test_a_vault_relative_link_to_a_note_still_resolves(tmp_path: Path) -> None:
    """A note written as `agent-wiki/<note>.md` inside the agent-wiki vault is the same note."""
    root = tmp_path
    (root / "agent-wiki").mkdir()
    (root / "data").mkdir()
    write_note(root, "2026-11-07-self-row", "# Self row\n\nSee [agent-wiki/2026-11-07-other.md](agent-wiki/2026-11-07-other.md).\n")
    write_note(root, "2026-11-07-other", "# Other\n\nNothing else.\n")
    graph = wg.build(root)
    assert graph["dangling"] == []
    assert {"from": "2026-11-07-self-row", "to": "2026-11-07-other"} in graph["edge_list"]


def test_an_entity_page_is_a_node_and_its_relative_source_links_resolve(tmp_path: Path) -> None:
    """Entity pages live in `agent-wiki/entities/`; the graph must see them and their `../` links (issue #6223)."""
    root = tmp_path
    (root / "agent-wiki").mkdir()
    (root / "agent-wiki" / "entities").mkdir()
    (root / "data").mkdir()
    write_note(root, "index", "# Wiki index\n\n- [llgenie-planner](entities/llgenie-planner.md)\n")
    (root / "agent-wiki" / "2026-12-06-entity-pages.md").write_text("# Entity pages\n\nNothing else.\n", encoding="utf-8")
    (root / "agent-wiki" / "entities" / "llgenie-planner.md").write_text(
        "---\ntype: entity\nstatus: active\n---\n\n# llgenie-planner\n\n"
        "Recorded in [../2026-12-06-entity-pages.md](../2026-12-06-entity-pages.md).\n",
        encoding="utf-8",
    )
    graph = wg.build(root)
    assert graph["dangling"] == []
    assert graph["nodes"] == 3
    assert {"from": "index", "to": "llgenie-planner"} in graph["edge_list"]
    assert {"from": "llgenie-planner", "to": "2026-12-06-entity-pages"} in graph["edge_list"]


def test_the_committed_corpus_has_no_unresolved_link() -> None:
    """The gate and the reader must agree on the real tree: nothing links to nothing."""
    root = Path(wg.REPO)
    if not (root / "agent-wiki").is_dir():
        pytest.skip("the repo wiki is not in this checkout")
    graph = wg.build(root)
    assert graph["dangling"] == []
    assert any(ref["target"].startswith(".github/workflows/") for ref in graph["references"])


def _typed_corpus(tmp_path: Path, frontmatter: str) -> Path:
    (tmp_path / "agent-wiki").mkdir()
    (tmp_path / "data").mkdir()
    write_note(tmp_path, "2026-12-07-lane-a", frontmatter + "\n# Lane A\n\nLinks to [[2026-12-07-lane-b]].\n")
    write_note(tmp_path, "2026-12-07-lane-b", "# Lane B\n\nBuilt on [[2026-12-07-lane-a]].\n")
    wg.cmd_write(tmp_path)
    return tmp_path


def test_a_contract_record_is_accepted_by_the_graph_gate(tmp_path: Path) -> None:
    """agent-wiki/SCHEMA.md defines `record` as a page type; the graph gate used to reject it,
    which reddened every lane that followed the contract (issue #6358)."""
    root = _typed_corpus(tmp_path, "---\ntype: record\ndate: 2026-12-07\nissue: 6358\nstatus: reviewed\n---")
    problems = [p for p in wg.findings(root) if "2026-12-07-lane-a" in p]
    assert problems == []
    assert wg.cmd_check(root) == 0


def test_a_status_the_contract_does_not_define_is_still_a_finding(tmp_path: Path) -> None:
    root = _typed_corpus(tmp_path, "---\ntype: record\ndate: 2026-12-07\nstatus: open\n---")
    problems = wg.findings(root)
    assert any("status 'open' is not one of" in p for p in problems)
    assert wg.cmd_check(root) == 1


def test_a_declared_type_that_contradicts_the_page_path_is_a_finding(tmp_path: Path) -> None:
    root = _typed_corpus(tmp_path, "---\ntype: entity\ndate: 2026-12-07\nstatus: reviewed\n---")
    problems = wg.findings(root)
    assert any("declares type 'entity' but its path makes it a record page" in p for p in problems)
    assert wg.cmd_check(root) == 1

def test_the_density_census_names_every_page_below_the_floor(corpus: Path) -> None:
    """Given: a corpus where one note has no links and two have one link each
    When: the density census runs against the 2-link floor
    Then: every page under the floor is named, the zero-link page first (issue #6196)"""
    measured = wg.density(corpus)
    assert measured["floor"] == 2
    assert measured["count"] == 3
    assert measured["sparse"][0] == {"note": "2026-12-03-island", "out": 0,
                                     "path": "agent-wiki/2026-12-03-island.md"}
    assert sum(page["out"] == 1 for page in measured["sparse"]) == 2


def test_a_page_added_below_the_floor_redens_the_gate(corpus: Path) -> None:
    """Given: a baseline that recorded three pages below the floor
    When:  a note carrying a single outbound link is written
    Then:  the gate exits 1 and names the page that broke the ratchet (issue #6196)"""
    wg.cmd_write(corpus)
    write_note(corpus, "2026-12-11-one-link",
              "# One link\n\nOnly [[2026-12-01-lane-a]] is worth following.\n")
    problems = wg.findings(corpus)
    assert any("link-density: 3 page(s) below the 2-link floor are on record, the tree has 4"
               in p for p in problems), problems
    assert any("2026-12-11-one-link.md" in p for p in problems)
    assert wg.cmd_check(corpus) == 1


def test_retiring_a_sparse_page_lowers_the_recorded_number(corpus: Path) -> None:
    """Given: three pages below the floor on record
    When:  one of them gains a second outbound link and the artifacts are re-rendered
    Then:  the gate is green and the baseline now carries a smaller number (issue #6196)"""
    wg.cmd_write(corpus)
    write_note(corpus, "2026-12-03-island",
              "# Island\n\nNow it points at [[2026-12-01-lane-a]] and [[2026-12-02-lane-b]].\n")
    wg.cmd_write(corpus)
    baseline = json.loads((corpus / "data/wiki-graph-baseline.json").read_text(encoding="utf-8"))
    assert baseline["sparse_pages"] == 2
    assert baseline["link_floor"] == 2
    assert wg.cmd_check(corpus) == 0
    #: the lower number is the new ceiling: a page below it is a finding again
    write_note(corpus, "2026-12-11-one-link",
              "# One link\n\nOnly [[2026-12-01-lane-a]] is worth following.\n")
    problems = wg.findings(corpus)
    assert any("link-density: 2 page(s) below the 2-link floor are on record, the tree has 3"
               in p for p in problems), problems


def test_the_links_report_is_a_report_and_never_a_gate(corpus: Path) -> None:
    """Given: a corpus carrying link debt
    When:  make wiki-links-report runs
    Then:  the census prints, the floor and the recorded baseline are both named, and the rc is 0
           - a report informs, the gate is check-wiki-graph (issue #6196)"""
    import contextlib
    import io
    wg.cmd_write(corpus)
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        rc = wg.cmd_links_report(corpus)
    out = buffer.getvalue()
    assert rc == 0
    assert "[wiki-links] floor 2 outbound link(s): 3 of 3 page(s) below it (baseline records 3)" in out
    assert "SPARSE agent-wiki/2026-12-03-island.md carries 0 outbound link(s)" in out
    assert wg.cmd_check(corpus) == 0


def test_the_graph_write_records_its_census_in_the_corpus_memory(tmp_path: Path) -> None:
    """Given: a wiki whose log carries no graph census
    When:  make wiki-graph writes the artifacts
    Then:  agent-wiki/log.md ends with a dated wiki-graph: line naming the node, edge, orphan and
           sparse counts of that same run, and the baseline carries the sparse count (issue #6196)"""
    root = tmp_path
    (root / "agent-wiki").mkdir()
    (root / "data").mkdir()
    write_note(root, "2026-12-01-lane-a", "# Lane A\n\nSee [[2026-12-02-lane-b]].\n")
    write_note(root, "2026-12-02-lane-b", "# Lane B\n\nBuilt on [[2026-12-01-lane-a]].\n")
    (root / "agent-wiki" / "log.md").write_text("# Wiki log\n\n- 2026-12-01 seeded\n", encoding="utf-8")
    assert wg.cmd_write(root) == 0
    log = (root / "agent-wiki" / "log.md").read_text(encoding="utf-8")
    census = [line for line in log.splitlines() if "wiki-graph:" in line]
    assert len(census) == 1, log
    assert "3 node(s), 2 edge(s), 1 orphan(s), 3 page(s) below the 2-link floor" in census[0]
    assert wg.cmd_check(root) == 0
