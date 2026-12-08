"""The agent-wiki page contract (issue #6193): report, gate, baseline ratchet, stage runner.

`agent-wiki/SCHEMA.md` defines the page types; `scripts/wiki_schema.py` is the only reader of it.
These tests point that reader at a fixture corpus of the same shape, so every rule is exercised on
real files rather than a stub: a page with no title is named, a grandfathered page does not redden
the gate, a page added after the contract lands does, the baseline only shrinks, the report exits
green whatever the debt, and the maintenance runner fails closed. The wiring is checked too: the
gate must be a Makefile target with a help line, in the `ci-unit` sequence, and classified in the
bot-gate roster — a gate CI never reaches proves nothing.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
from conftest import makefiles_text  # noqa: E402  (the include-resolving Makefile reader, #2458)
from scripts import ci_unit, issue_bot_gates, wiki_schema

MAKEFILE = makefiles_text(REPO)

GOOD = "# Landing note\n\nFolded the landing of #1000 into the engine page.\n"
ENTITY = ("# llama.cpp\n\nSee [[llgenie-serve]] and the [[top-tier-fit-band]] rule (#6191).\n\n"
          "## Sources\n\n- 2026-12-01-fit-band-1000.md\n")
NOTITLE = "Note for the #1000 orchestrator slim: it was folded.\n"
NOREF = "# A note with no ticket\n\nNothing links it to a work item.\n"


def _corpus(tmp_path: Path, files: dict[str, str]) -> tuple[Path, Path, Path]:
    wiki = tmp_path / "agent-wiki"
    fragments = tmp_path / "docs" / "changes.d"
    wiki.mkdir(parents=True)
    fragments.mkdir(parents=True)
    for name, text in files.items():
        path = wiki / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        if name.endswith(".md") and "/" not in name:
            fragments.mkdir(parents=True, exist_ok=True)
            (fragments / name).write_text(f"| {name} | note |\n", encoding="utf-8")
    return wiki, fragments, tmp_path / "baseline.json"


def test_a_page_with_no_title_is_named(tmp_path):
    # Given a corpus whose only page opens with prose
    wiki, fragments, baseline = _corpus(tmp_path, {"2026-12-01-note.md": NOTITLE})
    # When the contract is read
    findings = wiki_schema.find_violations(wiki, fragments)
    # Then the page is reported against the title rule
    assert ("2026-12-01-note.md", "no-title") in findings


def test_a_titled_page_with_a_reference_passes(tmp_path):
    # Given a compliant record page
    wiki, fragments, _ = _corpus(tmp_path, {"2026-12-01-note.md": GOOD})
    # When the contract is read
    # Then there is nothing to report
    assert wiki_schema.find_violations(wiki, fragments) == []


def test_frontmatter_does_not_mask_the_title(tmp_path):
    # Given a page that opens with YAML frontmatter and then its H1
    wiki, fragments, _ = _corpus(
        tmp_path,
        {"2026-12-01-note.md": "---\ntype: record\nowner: docs\n---\n\n" + GOOD},
    )
    # When the contract is read
    # Then the title test sees the heading, not the frontmatter
    assert wiki_schema.find_violations(wiki, fragments) == []


def test_a_page_with_no_issue_reference_is_named(tmp_path):
    # Given a page that names no ticket
    wiki, fragments, _ = _corpus(tmp_path, {"2026-12-01-note.md": NOREF})
    # When the contract is read
    # Then the reference rule fires for it
    assert ("2026-12-01-note.md", "no-ref") in wiki_schema.find_violations(wiki, fragments)


def test_an_entity_page_with_one_link_and_no_sources_is_named(tmp_path):
    # Given an entity page under agent-wiki/entities/ with a single wikilink
    wiki, fragments, _ = _corpus(tmp_path, {"entities/llama.cpp.md": "# llama.cpp\n\n[[fit]]\n"})
    # When the contract is read
    findings = wiki_schema.find_violations(wiki, fragments)
    # Then both entity rules report it
    assert ("entities/llama.cpp.md", "entity-thin") in findings
    assert ("entities/llama.cpp.md", "entity-sources") in findings
    assert wiki_schema.page_kind(wiki / "entities" / "llama.cpp.md") == "entity"


def test_a_well_linked_entity_page_passes(tmp_path):
    # Given an entity page with two wikilinks and a Sources section
    wiki, fragments, _ = _corpus(tmp_path, {"entities/llama.cpp.md": ENTITY})
    # When the contract is read
    # Then it is clean
    assert wiki_schema.find_violations(wiki, fragments) == []


def test_an_archive_page_without_a_status_is_named(tmp_path):
    # Given a superseded record moved to the archive with no status line
    wiki, fragments, _ = _corpus(tmp_path, {"_archive/2026-09-01-old.md": "# Old note\n\n#900\n"})
    # When the contract is read
    # Then the archive rule names it
    assert ("_archive/2026-09-01-old.md", "archive-status") in wiki_schema.find_violations(wiki, fragments)


def test_a_note_without_its_index_fragment_is_named(tmp_path):
    # Given a record whose docs/changes.d/ fragment was never written
    wiki = tmp_path / "agent-wiki"
    fragments = tmp_path / "docs" / "changes.d"
    wiki.mkdir(parents=True)
    fragments.mkdir(parents=True)
    (wiki / "2026-12-01-orphan.md").write_text(GOOD, encoding="utf-8")
    # When the contract is read
    # Then the index coherence rule names it
    assert ("2026-12-01-orphan.md", "orphan-index") in wiki_schema.find_violations(wiki, fragments)


def test_check_passes_when_every_finding_is_grandfathered(tmp_path):
    # Given a corpus with legacy debt recorded in the baseline
    wiki, fragments, baseline = _corpus(tmp_path, {"2026-12-01-note.md": NOTITLE})
    assert wiki_schema.baseline(wiki, fragments, baseline) == 0
    # When the gate runs
    rc = wiki_schema.check(wiki, fragments, baseline)
    # Then it is green and says so
    assert rc == 0


def test_check_reds_a_page_added_after_the_baseline(tmp_path):
    # Given a grandfathered corpus plus one new untitled page
    wiki, fragments, baseline = _corpus(tmp_path, {"2026-12-01-note.md": NOTITLE})
    wiki_schema.baseline(wiki, fragments, baseline)
    (wiki / "2026-12-02-new.md").write_text(NOTITLE, encoding="utf-8")
    (fragments / "2026-12-02-new.md").write_text("| note |\n", encoding="utf-8")
    # When the gate runs
    rc = wiki_schema.check(wiki, fragments, baseline)
    # Then it fails: the new page and its rule are named
    assert rc == 1


def test_report_prints_the_census_and_exits_zero(tmp_path):
    # Given a corpus carrying debt
    wiki, fragments, baseline = _corpus(tmp_path, {"2026-12-01-note.md": NOTITLE})
    # When the report runs
    rc = wiki_schema.report(wiki, fragments, baseline)
    # Then it exits green and names the rule and the count
    assert rc == 0
    assert sum(1 for rule, _ in wiki_schema.find_violations(wiki, fragments)) == 1


def test_the_baseline_only_shrinks(tmp_path):
    # Given a baseline that records two untitled pages
    wiki, fragments, baseline = _corpus(
        tmp_path, {"2026-12-01-a.md": NOTITLE, "2026-12-02-b.md": NOTITLE}
    )
    wiki_schema.baseline(wiki, fragments, baseline)
    # And one of them is given a proper title
    (wiki / "2026-12-01-a.md").write_text(GOOD, encoding="utf-8")
    # When the census is re-recorded
    rc = wiki_schema.baseline(wiki, fragments, baseline)
    # Then the recorded debt is exactly the page still in breach
    assert rc == 0
    recorded = wiki_schema.load_baseline(baseline)
    assert recorded == {("2026-12-02-b.md", "no-title")}
    assert wiki_schema.check(wiki, fragments, baseline) == 0


def test_maintain_fails_closed_on_a_new_violation(tmp_path):
    # Given an empty baseline and a page that breaks the contract
    wiki, fragments, baseline = _corpus(tmp_path, {"2026-12-01-note.md": NOTITLE})
    # When every stage runs
    rc = wiki_schema.maintain(wiki, fragments, baseline, wiki_schema.date(2026, 12, 1))
    # Then the runner exits non-zero
    assert rc == 1


def test_maintain_reports_zero_archive_and_staleness_without_guessing(tmp_path):
    # Given a compliant corpus with no _archive directory
    wiki, fragments, baseline = _corpus(tmp_path, {"2026-12-01-note.md": GOOD})
    wiki_schema.baseline(wiki, fragments, baseline)
    # When every stage runs
    rc = wiki_schema.maintain(wiki, fragments, baseline, wiki_schema.date(2026, 12, 5))
    # Then it is green, and the archive stage counts zero rather than failing
    assert rc == 0
    assert wiki_schema.find_violations(wiki, fragments) == []
    assert wiki_schema._stale(wiki, wiki_schema.date(2026, 12, 5)) == []
    assert wiki_schema._stale(wiki, wiki_schema.date(2027, 6, 1)) == ["2026-12-01-note.md"]


def test_the_gate_is_a_documented_make_target_in_the_ci_sequence():
    # Given the flattened Makefile and the ci-unit sequence
    for target in ("wiki-schema-report", "check-wiki-schema", "wiki-schema-baseline", "wiki-maintain"):
        assert f"{target}: ##" in MAKEFILE, f"{target} has no ## help line (issue #6193)"
        assert f".PHONY: {target}" in MAKEFILE, f"{target} is not declared .PHONY"
    # Then the gate is in the CI sequence, after the docs gate it extends — with the docs link
    # graph gate (issue #6214) sitting between them.
    seq = list(ci_unit.MAKE_SEQUENCE)
    assert "make check-wiki-schema" in seq
    assert seq.index("make check-wiki-schema") == seq.index("make check-docs") + 2
    # And it is classified in the bot-gate roster, not silently uncategorized
    assert "check-wiki-schema" in issue_bot_gates.DEFERRED
    assert "check-wiki-schema" not in issue_bot_gates.FAST_GATES
