"""The fleet documents' asserted numbers are re-derived from the tree, and the gate reddens a stale one (issue #6217).

Every case builds a fixture tree in a temp directory: the four fleet documents are the claims, and the
manifest, the workflow files, the docs tree and the entity pages are the denominators. A fake tree is
the only way to prove the gate can say "no" — CI has no live profiles (issue #928), so the committed
tree is the only source the gate may read.
"""
from __future__ import annotations

import json
from pathlib import Path

from scripts.fleet_docs_freshness import DERIVED, FLEET_DOCS, claims, findings, report, stamp

MEASURE = "Measured 2026-12-07 against `origin/main` `37652dd1c56e1f75c9a604c95428e3cd1a58dc5b`.\n"


def tree(root: Path, profiles: int = 2, workflows: int = 3, extra_docs: int = 0,
         entities: int = 1, targets: int = 4) -> Path:
    """A repository whose only truth is the manifest, the workflows, the docs and the make roster."""
    (root / "agents").mkdir(parents=True, exist_ok=True)
    (root / "agents" / "manifest.json").write_text(
        json.dumps({"profiles": [{"name": f"llgenie-lane-{i}", "rules": []} for i in range(profiles)]}),
        encoding="utf-8",
    )
    workflows_dir = root / ".github" / "workflows"
    workflows_dir.mkdir(parents=True, exist_ok=True)
    for i in range(workflows):
        (workflows_dir / f"lane-{i}.yml").write_text("name: lane\n", encoding="utf-8")
    docs_dir = root / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    for rel in FLEET_DOCS:
        (root / rel).write_text(f"# doc\n\n{MEASURE}\n", encoding="utf-8")
    for i in range(extra_docs):
        (docs_dir / f"extra-{i}.md").write_text("# extra\n", encoding="utf-8")
    entity_dir = root / "agent-wiki" / "entities"
    entity_dir.mkdir(parents=True, exist_ok=True)
    for i in range(entities):
        (entity_dir / f"lane-{i}.md").write_text("# page\n", encoding="utf-8")
    (root / "Makefile").write_text(
        "\n".join(f"target-{i}: ## CI: the gate\n\techo ok\n" for i in range(targets)),
        encoding="utf-8",
    )
    return root


def claim(root: Path) -> str:
    """Stamp every fleet document with the census the tree actually supports."""
    block = "<!-- fleet-measure: " + " ".join(f"{key}={DERIVED[key](root)}" for key in DERIVED) + " -->\n"
    for rel in FLEET_DOCS:
        (root / rel).write_text(f"# doc\n\n{MEASURE}{block}", encoding="utf-8")
    return block


def assert_claim(root: Path, text: str) -> None:
    for rel in FLEET_DOCS:
        (root / rel).write_text(f"# doc\n\n{MEASURE}{text}\n", encoding="utf-8")


def test_a_matching_census_reports_no_finding(tmp_path: Path) -> None:
    root = tree(tmp_path)
    claim(root)
    # Given: fleet documents whose asserted counts equal the tree
    # When: the gate reads the census
    # Then: there is no finding and every document is read
    assert findings(root) == []
    assert "OK - every asserted count matches the tree" in report(root)
    assert len(claims(root)) == 4


def test_a_stale_count_is_a_finding(tmp_path: Path) -> None:
    root = tree(tmp_path, profiles=13)
    claim(root)
    # Given: the manifest carries 12 profiles while the documents still assert the 13 they measured
    (root / "agents" / "manifest.json").write_text(
        json.dumps({"profiles": [{"name": f"llgenie-lane-{i}", "rules": []} for i in range(12)]}),
        encoding="utf-8",
    )
    # When: the gate re-derives the counts
    # Then: each stale assertion is named, with the derived value beside it
    found = findings(root)
    assert len(found) == 4
    assert all("stale-count" in f and "profiles=13" in f and "the tree says 12" in f for f in found)


def test_a_deleted_measurement_line_is_a_finding(tmp_path: Path) -> None:
    root = tree(tmp_path)
    claim(root)
    (root / "docs" / "FLEET-SOP.md").write_text("# the SOP\n\nNo measurement here.\n", encoding="utf-8")
    # Given: a fleet document with its `Measured` line removed
    # When: the gate reads it
    # Then: the document is named for missing its measurement line
    assert any("missing-measurement" in f and "docs/FLEET-SOP.md" in f for f in findings(root))
    assert not any("missing-measurement" in f for f in findings(root) if "docs/BOTS.md" in f)


def test_a_doc_with_no_counts_to_check_is_a_finding(tmp_path: Path) -> None:
    root = tree(tmp_path)
    # Given: documents that state a measurement date but assert no count
    # When: the gate reads them
    # Then: all four are findings — an assertion-free document proves nothing
    found = findings(root)
    assert len(found) == 4
    assert all("missing-claims" in f for f in found)


def test_the_report_prints_and_never_fails(tmp_path: Path) -> None:
    root = tree(tmp_path)
    assert_claim(root, "<!-- fleet-measure: profiles=99 workflows=99 docs=99 entity-pages=99 -->")
    # Given: a tree where every asserted count is wrong
    # When: the report is produced
    # Then: the findings are printed, and the denominators shown are the derived ones
    text = report(root)
    assert "16 finding(s)" in text  # four stale claims in each of the four documents
    assert "profiles: 2" in text and "workflows: 3" in text
    assert "make-targets:" in text  # the roster denominator is read even when a doc omits it


def test_the_denominators_move_with_the_tree(tmp_path: Path) -> None:
    root = tree(tmp_path, extra_docs=2, entities=3)
    claim(root)
    # Given: two more docs files and two more entity pages on disk, asserted in the same breath
    # When: the census is derived
    # Then: the denominators are the tree's, not the document's memory of it
    assert DERIVED["docs"](root) == 6
    assert DERIVED["entity-pages"](root) == 3
    assert findings(root) == []


def test_stamp_rewrites_a_stale_claim_and_the_gate_then_passes(tmp_path: Path) -> None:
    root = tree(tmp_path, extra_docs=3, entities=2)
    assert_claim(root, "<!-- fleet-measure: profiles=13 workflows=39 docs=11 entity-pages=13 -->")
    # Given: four documents asserting counts the tree no longer supports
    # When: the renderer re-stamps them from the tree
    # Then: every asserted count matches, and the gate has nothing left to flag (issue #6548)
    rewritten = stamp(root, sha="deadbeef1234", when="2026-12-08")
    assert rewritten == list(FLEET_DOCS)
    assert findings(root) == []
    text = (root / FLEET_DOCS[0]).read_text(encoding="utf-8")
    assert "Measured 2026-12-08 against `origin/main` `deadbeef1234`" in text
    assert "docs=7 entity-pages=2" in text


def test_stamp_adds_the_lines_a_document_never_had(tmp_path: Path) -> None:
    root = tree(tmp_path)
    for rel in FLEET_DOCS:
        (root / rel).write_text("# doc\n\nno measurement anywhere\n", encoding="utf-8")
    # Given: a fleet document with no measurement line and no claim block
    # When: the renderer runs
    # Then: both are written, and the gate that flagged their absence now passes
    assert any("missing-measurement" in f for f in findings(root))
    stamp(root, sha="abc1234", when="2026-12-08")
    assert findings(root) == []
    for rel in FLEET_DOCS:
        text = (root / rel).read_text(encoding="utf-8")
        assert "Measured 2026-12-08" in text and "fleet-measure:" in text


def test_stamp_is_idempotent(tmp_path: Path) -> None:
    root = tree(tmp_path)
    stamp(root, sha="abc1234", when="2026-12-08")
    first = (root / FLEET_DOCS[0]).read_text(encoding="utf-8")
    stamp(root, sha="abc1234", when="2026-12-08")
    # Given: a document already stamped with the tree's numbers
    # When: the renderer runs again on the same tree
    # Then: the text is byte-identical — re-stamping never accumulates lines
    assert (root / FLEET_DOCS[0]).read_text(encoding="utf-8") == first
