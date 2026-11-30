"""E6: the docs Servable/Backends table must name every capability-mapper engine (#3444).

The tests run the real parser and CLI against the real tree, plus a synthetic doc in a temp
file for the sabotage verdict. No business logic is mocked; only the input path is redirected.
"""
from __future__ import annotations

from pathlib import Path

from conftest import makefiles_text  # noqa: E402
from scripts import check_engine_capabilities as cap  # noqa: E402
from scripts import ci_unit  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
DOC = (REPO / "docs" / "ENGINES.md").read_text()


def _without_row(engine_cell: str) -> str:
    return "\n".join(line for line in DOC.splitlines()
                     if not line.startswith(f"| {engine_cell} |"))


def test_every_mapper_engine_has_a_docs_row():
    """The fixing head's docs table covers the whole mapper, without an exact-list rule."""

    # Given the real docs table and the real capability mapper
    mapper = cap.load_mapper()
    rows = cap.docs_table_rows(DOC)
    # When the E6 check is measured
    findings = cap.check_docs(DOC, mapper)
    total_mapper, total_docs, missing, named = cap.docs_census(DOC, mapper)

    # Then every mapper engine resolves from a docs row and no finding remains
    assert len(rows) >= 15
    assert missing == []
    assert findings == []
    assert total_mapper == len(mapper) == total_docs
    assert set(mapper) <= set(named)


def test_missing_mapper_engine_is_a_finding():
    """A mapper engine without a docs row REDs; an extra docs row does not."""

    # Given a docs table with the edge0 row removed and a doc-only engine added
    sabotaged = _without_row("edge0") + "\n| DocOnlyEngine | yes | cpu |\n"
    mapper = cap.load_mapper()
    # When the subset check runs
    findings = cap.check_docs(sabotaged, mapper)

    # Then edge0 is named and the doc-only row is not a finding (subset, not equality)
    assert len(findings) == 1
    assert "'edge0'" in findings[0]
    assert "DocOnlyEngine" not in " ".join(findings)


def test_edge0_and_surogate_rows_match_their_skills():
    """The two restored rows carry the measured servable/backends values and special cases."""

    # Given the docs rows resolved through the mapper's reg_names
    mapper = cap.load_mapper()
    named = cap.docs_engine_ids(cap.docs_table_rows(DOC), cap.docs_aliases(mapper))
    cells = {(name.lower(), servable, backends)
             for row in cap.docs_table_rows(DOC)
             for name in (p.strip() for p in row[0].split(","))
             for servable, backends in [(row[1], row[2])]}
    # When the edge0 and surogate rows are read
    edge = [c for c in cells if c[0] == "edge0"]
    suro = [c for c in cells if c[0] == "surogate"]

    # Then both are servable on cuda, with the pack / cu130 special cases named
    assert len(edge) == len(suro) == 1
    assert "yes" in edge[0][1].lower() and "cuda" in edge[0][2].lower()
    assert "yes" in suro[0][1].lower() and "cuda" in suro[0][2].lower()
    assert "pack" in " ".join(edge[0]).lower()
    assert "cu130" in " ".join(suro[0]).lower()
    assert named["edge0"] == ["edge0"] and named["surogate"] == ["Surogate"]


def test_clean_report_counts_mapper_and_docs(capsys):
    """The green verdict prints both measured counts and exits zero."""

    # Given the real tree at the fixing head
    mapper = cap.load_mapper()
    # When the CLI report and gate are invoked
    rc_report = cap.main(["report-docs"])
    report = capsys.readouterr().out
    rc_gate = cap.main(["check-docs"])
    gate = capsys.readouterr().out

    # Then the census names 18 mapper engines and a matching docs count, and the gate is green
    assert rc_report == rc_gate == 0
    assert f"mapper engines={len(mapper)}" in report
    assert "missing=(none)" in report
    assert f"every mapper engine ({len(mapper)}) has a docs row" in gate


def test_cli_gate_exits_nonzero_on_a_missing_row(tmp_path, monkeypatch, capsys):
    """The make-driven gate's own exit code tracks the docs row, not a test-side verdict."""

    # Given a temp ENGINES.md with the surogate row removed
    sabotaged = tmp_path / "ENGINES.md"
    sabotaged.write_text(_without_row("Surogate"))
    monkeypatch.setattr(cap, "ENGINES_DOC", sabotaged)
    # When the CLI gate runs against it
    rc = cap.main(["check-docs"])

    # Then it fails and names the missing engine
    assert rc == 1
    assert "surogate" in capsys.readouterr().out


def test_gate_is_phony_wired_into_ci_and_documented():
    """The gate is make-reachable, in ci-unit, and named in a README-linked docs page."""

    # Given the flattened Makefile, the ci-unit sequence and the engine doc
    mk = makefiles_text(REPO)
    targets = ci_unit.sequence_targets()
    # When their wiring is inspected
    recipe = [line for line in mk.splitlines()
              if line.startswith("\tpython3 scripts/check_engine_capabilities.py check-docs")]

    # Then a .PHONY target with a help line calls the gate after check-engine-capabilities
    assert "check-engine-docs" in mk
    assert "check-engine-docs" in mk.split(".PHONY:", 1)[1]
    assert recipe and "## CI:" in mk
    assert targets[targets.index("check-engine-capabilities") + 1] == "check-engine-docs"
    assert "make check-engine-docs" in DOC
