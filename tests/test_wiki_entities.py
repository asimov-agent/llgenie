"""The fleet entity layer: one compiled wiki page per lane (issue #6215).

Hermetic fixtures: every test builds a tiny repo (a manifest, two lanes, a Makefile, three wiki
records and a roster) so the gate's verdict is proved against a known tree rather than the 1,226
note corpus.
"""
from __future__ import annotations

from pathlib import Path

from scripts import wiki_entities


def build_tree(root: Path) -> None:
    # Given a repo with three lanes, a Makefile, and notes that mention them
    (root / "agents").mkdir(parents=True, exist_ok=True)
    (root / "agents" / "manifest.json").write_text(
        '{"profiles": [{"name": "llgenie-planner", "rules": ["never-merge"]}, '
        '{"name": "llgenie-tester", "rules": ["never-implement"]}, '
        '{"name": "llgenie-architect", "rules": []}]}\n'
    )
    for lane, soul in (
        ("llgenie-planner", "# planner\n\nRun `make check-wiki-entities`; the lane works with "
                            "llgenie-tester and llgenie-architect.\n"),
        ("llgenie-tester", "# tester\n\nRun `make lint`; the lane works with llgenie-planner "
                           "and llgenie-architect.\n"),
        ("llgenie-architect", "# architect\n\nDesign only; the lane works with llgenie-planner "
                              "and llgenie-tester.\n"),
    ):
        lane_dir = root / "agents" / lane
        lane_dir.mkdir(parents=True, exist_ok=True)
        (lane_dir / "SOUL.md").write_text(soul)
    (root / "Makefile").write_text("lint: ## lint\n\tpython3 -c 'pass'\ncheck-wiki-entities: ## check\n\ttrue\n")
    wiki = root / "agent-wiki"
    wiki.mkdir(parents=True, exist_ok=True)
    for stem in ("2026-12-01-planner-lane.md", "2026-12-02-tester-lane.md", "2026-12-03-both-lanes.md"):
        (wiki / stem).write_text(f"# {stem}\n\nllgenie-planner, llgenie-tester and llgenie-architect all appear here.\n")
    (root / "docs").mkdir(parents=True, exist_ok=True)
    (root / "docs" / "ARCHITECTURE.md").write_text(
        "## Host lane fleet\n\n| Profile | Role |\n|---|---|\n"
        "| `llgenie-planner` | triage |\n| `llgenie-tester` | tests |\n| `llgenie-architect` | design |\n\n"
        "- [llgenie-planner](../agent-wiki/entities/llgenie-planner.md)\n"
        "- [llgenie-tester](../agent-wiki/entities/llgenie-tester.md)\n"
        "- [llgenie-architect](../agent-wiki/entities/llgenie-architect.md)\n"
    )


def test_build_then_check_passes(tmp_path: Path) -> None:
    # Given a tree whose entity pages have not been rendered yet
    build_tree(tmp_path)
    # When the lane builds them and the gate re-reads them
    assert wiki_entities.build(tmp_path) == 0
    assert wiki_entities.check(tmp_path) == 0
    # Then every lane has a page naming its rules, targets, neighbours and sources
    page = (tmp_path / "agent-wiki" / "entities" / "llgenie-planner.md").read_text()
    assert page.startswith("# llgenie-planner\n")
    assert "`never-merge`" in page
    assert "[[llgenie-tester]]" in page
    assert "## Sources" in page
    assert "2026-12-01-planner-lane.md" in page


def test_a_missing_page_is_a_finding(tmp_path: Path) -> None:
    # Given a rendered entity layer
    build_tree(tmp_path)
    wiki_entities.build(tmp_path)
    # When a lane's page is deleted
    (tmp_path / "agent-wiki" / "entities" / "llgenie-tester.md").unlink()
    # Then the check fails and names the lane
    assert wiki_entities.check(tmp_path) == 1
    findings = wiki_entities.find_violations(tmp_path)
    assert any(v.startswith("missing-entity") and "llgenie-tester" in v for v in findings)


def test_a_hand_edited_page_is_stale(tmp_path: Path) -> None:
    # Given a generated page
    build_tree(tmp_path)
    wiki_entities.build(tmp_path)
    path = tmp_path / "agent-wiki" / "entities" / "llgenie-planner.md"
    # When someone edits it by hand
    path.write_text(path.read_text() + "\nHand-written claim about the lane.\n")
    # Then the gate says the render, not the file, is the definition of correct
    assert wiki_entities.check(tmp_path) == 1
    assert any(v.startswith("entity-stale") for v in wiki_entities.find_violations(tmp_path))


def test_a_dangling_wikilink_is_a_finding(tmp_path: Path) -> None:
    # Given a page that links a lane that does not exist
    build_tree(tmp_path)
    wiki_entities.build(tmp_path)
    path = tmp_path / "agent-wiki" / "entities" / "llgenie-planner.md"
    path.write_text(path.read_text().replace("[[llgenie-tester]]", "[[llgenie-ghost-lane]]"))
    # Then the check names it as dangling
    assert any(v.startswith("dangling-wikilink") for v in wiki_entities.find_violations(tmp_path))


def test_a_page_without_two_sources_is_thin(tmp_path: Path) -> None:
    # Given a page whose Sources section names only one record
    build_tree(tmp_path)
    wiki_entities.build(tmp_path)
    path = tmp_path / "agent-wiki" / "entities" / "llgenie-tester.md"
    path.write_text(
        "# llgenie-tester\n\n"
        "Works with [[llgenie-planner]] and [[llgenie-architect]].\n\n"
        "## Sources\n\n"
        "- [2026-12-01-planner-lane](../2026-12-01-planner-lane.md)\n"
    )
    # Then the gate calls it thin, and a dangling source is named too
    violations = wiki_entities.find_violations(tmp_path)
    assert any(v.startswith("entity-thin") and "llgenie-tester" in v for v in violations)
    path.write_text(
        "# llgenie-tester\n\n"
        "Works with [[llgenie-planner]] and [[llgenie-architect]].\n\n"
        "## Sources\n\n"
        "- [gone](../2026-12-99-does-not-exist.md)\n"
        "- [gone2](../2026-12-98-does-not-exist.md)\n"
    )
    assert any(v.startswith("dangling-source") for v in wiki_entities.find_violations(tmp_path))


def test_an_entity_with_no_lane_is_a_finding(tmp_path: Path) -> None:
    # Given an entity page for something the manifest does not list
    build_tree(tmp_path)
    wiki_entities.build(tmp_path)
    (tmp_path / "agent-wiki" / "entities" / "llgenie-ghost.md").write_text("# llgenie-ghost\n\nissue #6215\n")
    assert any(v.startswith("unknown-entity") for v in wiki_entities.find_violations(tmp_path))
    assert wiki_entities.check(tmp_path) == 1


def test_report_never_fails(tmp_path: Path) -> None:
    # Given a broken entity layer
    build_tree(tmp_path)
    # When the report runs without any pages built
    assert wiki_entities.report(tmp_path) == 0
    assert any(v.startswith("missing-entity") for v in wiki_entities.find_violations(tmp_path))


def test_the_render_is_deterministic(tmp_path: Path) -> None:
    # Given the same tree read twice
    build_tree(tmp_path)
    first = wiki_entities.render_all(tmp_path)
    second = wiki_entities.render_all(tmp_path)
    # Then the pages are identical, so a committed page can be compared byte-for-byte
    assert first == second
    assert len(first) == 3


def test_the_roster_must_point_at_every_page(tmp_path: Path) -> None:
    # Given a roster that names a lane but points at no entity page
    build_tree(tmp_path)
    wiki_entities.build(tmp_path)
    roster = tmp_path / "docs" / "ARCHITECTURE.md"
    roster.write_text(roster.read_text().replace("../agent-wiki/entities/llgenie-tester.md", "no link here"))
    # Then the pointer gate fails naming the lane
    assert wiki_entities.roster_check(tmp_path) == 1
    assert any(v.startswith("roster-pointer") and "llgenie-tester" in v for v in wiki_entities.find_violations(tmp_path))
    # And it passes when the pointer is restored
    roster.write_text(roster.read_text().replace("no link here", "../agent-wiki/entities/llgenie-tester.md"))
    assert wiki_entities.roster_check(tmp_path) == 0
