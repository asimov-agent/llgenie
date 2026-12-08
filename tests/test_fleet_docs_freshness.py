"""The fleet documents' asserted numbers are re-derived from the tree, and the gate reddens a stale one (issue #6217).

Every case builds a fixture tree in a temp directory: the four fleet documents are the claims, and the
manifest, the workflow files, the docs tree and the entity pages are the denominators. A fake tree is
the only way to prove the gate can say "no" — CI has no live profiles (issue #928), so the committed
tree is the only source the gate may read.
"""
from __future__ import annotations

import json
from pathlib import Path

from scripts.fleet_docs_freshness import (DERIVED, FLEET_DOCS, claims, findings, installer_pin,
                           main, pin_age_days, report)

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


def pin_dockerfile(root: Path, sha: str, measured: str | None) -> None:
    """An agent Dockerfile whose installer pin carries (or lacks) its measurement stamp."""
    (root / "containers" / "agent").mkdir(parents=True, exist_ok=True)
    stamp = f"# Measured {measured} against https://hermes-agent.nousresearch.com/install.sh\n" if measured else ""
    (root / "containers" / "agent" / "Dockerfile").write_text(
        f"{stamp}ARG HERMES_INSTALL_SCRIPT_SHA=\"{sha}\"\n", encoding="utf-8",
    )


def test_a_stamped_pin_that_is_young_proves_nothing_wrong(tmp_path: Path) -> None:
    root = tree(tmp_path)
    claim(root)
    from datetime import date
    pin_dockerfile(root, "a" * 64, date.today().isoformat())
    # Given: an agent Dockerfile whose installer pin was measured today
    # When: the fleet census reads the pin
    # Then: the pin is reported, aged zero days, and produces no finding
    text = report(root)
    assert "installer pin: " in text and "0 day(s) ago" in text
    assert not any("installer-pin" in f for f in findings(root))
    assert installer_pin(root)["sha"] == "a" * 64


def test_an_unstamped_pin_is_a_blocking_finding(tmp_path: Path) -> None:
    root = tree(tmp_path)
    claim(root)
    pin_dockerfile(root, "b" * 64, None)
    # Given: a Dockerfile that pins installer bytes with no measurement date beside them
    # When: the gate reads the census
    # Then: the pin is named, with the re-measure verb, and the check reddens
    found = [f for f in findings(root) if "installer-pin" in f]
    assert len(found) == 1
    assert "installer-pin-unstamped" in found[0]
    assert "containers/agent/Dockerfile" in found[0]
    assert "make agent-image-installer-sha" in found[0]
    assert main(["check", "--root", str(root)]) == 1


def test_an_aged_pin_is_a_report_finding_that_never_blocks(tmp_path: Path) -> None:
    root = tree(tmp_path)
    claim(root)
    from datetime import date, timedelta
    pin_dockerfile(root, "c" * 64, (date.today() - timedelta(days=30)).isoformat())
    # Given: a pin whose last measurement is 30 days old
    # When: the report and the check both read it
    # Then: the report names the age and the re-measure command, and the check stays green
    text = report(root)
    assert "installer-pin-aged" in text and "30 days" in text
    assert "make agent-image-installer-sha" in text
    assert main(["check", "--root", str(root)]) == 0
    assert pin_age_days(root) == 30


def test_a_missing_pin_is_a_finding(tmp_path: Path) -> None:
    root = tree(tmp_path)
    claim(root)
    (root / "containers" / "agent").mkdir(parents=True, exist_ok=True)
    (root / "containers" / "agent" / "Dockerfile").write_text("FROM scratch\n", encoding="utf-8")
    # Given: an agent Dockerfile with no installer pin at all
    # When: the census reads it
    # Then: the missing pin is a blocking finding
    found = [f for f in findings(root) if "installer-pin-missing" in f]
    assert len(found) == 1
    assert main(["check", "--root", str(root)]) == 1
