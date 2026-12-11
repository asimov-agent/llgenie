"""The error ledger gate: rows are complete, their guards exist, and the entity page carries them (issue #6551).

The contract being tested is the repo's report/checked pair: `make error-ledger-report` prints and
exits 0 whatever the data says, `make check-error-ledger` fails RED on a defect in it.
"""
from __future__ import annotations

import json
from pathlib import Path

from scripts import error_ledger

ORIGINAL = (error_ledger.REPO, error_ledger.LEDGER, error_ledger.PAGE)

GOOD = [
    {
        "id": "row-one",
        "gate": "check-docs",
        "symptom": "the generated table was hand-edited",
        "root_cause": "the generator only counts targets named in prose",
        "guard": "check-docs",
        "status": "resolved",
        "observed": "2026-12-08",
        "rule": "run the generator, never write the table",
    }
]


def _write(tmp: Path, rows: list[dict], page: str) -> None:
    tmp.mkdir(parents=True, exist_ok=True)
    (tmp / "mk").mkdir(exist_ok=True)
    (tmp / "mk" / "gates.mk").write_text("check-docs:\n\tpython3 scripts/check_docs.py check\n")
    (tmp / "Makefile").write_text("test-unit:\n\tpytest\n")
    (tmp / "data").mkdir(exist_ok=True)
    (tmp / "data" / "error-ledger.json").write_text(json.dumps(rows))
    (tmp / "agent-wiki").mkdir(exist_ok=True)
    (tmp / "agent-wiki" / "entities").mkdir(exist_ok=True)
    (tmp / "agent-wiki" / "entities" / "error-ledger.md").write_text(page)
    _point(tmp)


def _point(tmp: Path) -> None:
    error_ledger.REPO = tmp
    error_ledger.LEDGER = tmp / "data" / "error-ledger.json"
    error_ledger.PAGE = tmp / "agent-wiki" / "entities" / "error-ledger.md"


def test_report_prints_and_never_fails(tmp_path: Path) -> None:
    _write(tmp_path, GOOD, "# error-ledger\n\n- row-one\n")
    assert error_ledger.report() == 0


def test_check_passes_on_a_complete_row(tmp_path: Path) -> None:
    _write(tmp_path, GOOD, "# error-ledger\n\n- row-one\n")
    assert error_ledger.check() == 0


def test_check_fails_on_a_guard_that_is_not_a_target(tmp_path: Path) -> None:
    rows = [dict(GOOD[0], guard="nonexistent-target")]
    _write(tmp_path, rows, "# error-ledger\n\n- row-one\n")
    assert error_ledger.check() == 1


def test_check_fails_on_a_missing_field(tmp_path: Path) -> None:
    rows = [{k: v for k, v in GOOD[0].items() if k != "root_cause"}]
    _write(tmp_path, rows, "# error-ledger\n\n- row-one\n")
    assert error_ledger.check() == 1


def test_check_fails_on_an_unknown_status(tmp_path: Path) -> None:
    _write(tmp_path, [dict(GOOD[0], status="wontfix")], "# error-ledger\n\n- row-one\n")
    assert error_ledger.check() == 1


def test_check_fails_when_an_open_row_outlives_the_grace_window(tmp_path: Path) -> None:
    _write(tmp_path, [dict(GOOD[0], status="open", observed="2020-01-01")],
           "# error-ledger\n\n- row-one\n")
    assert error_ledger.check() == 1


def test_check_fails_when_the_entity_page_omits_a_row(tmp_path: Path) -> None:
    _write(tmp_path, GOOD, "# error-ledger\n\nnothing here\n")
    assert error_ledger.check() == 1


def test_check_fails_on_unreadable_json(tmp_path: Path) -> None:
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "mk").mkdir(exist_ok=True)
    (tmp_path / "mk" / "gates.mk").write_text("check-docs:\n\tx\n")
    (tmp_path / "Makefile").write_text("test-unit:\n\tpytest\n")
    (tmp_path / "data").mkdir(exist_ok=True)
    (tmp_path / "data" / "error-ledger.json").write_text("{not json")
    (tmp_path / "agent-wiki").mkdir(exist_ok=True)
    (tmp_path / "agent-wiki" / "entities").mkdir(exist_ok=True)
    (tmp_path / "agent-wiki" / "entities" / "error-ledger.md").write_text("# error-ledger\n")
    _point(tmp_path)
    assert error_ledger.check() == 1


def test_the_committed_ledger_is_valid() -> None:
    error_ledger.REPO, error_ledger.LEDGER, error_ledger.PAGE = ORIGINAL
    assert error_ledger.check() == 0
