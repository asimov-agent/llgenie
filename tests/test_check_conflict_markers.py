"""The conflict-marker gate (issue #5040): main must not carry a git marker in a tracked file.

`mk/bots.mk` landed on `main` (head `eb88b5ec7`) with
`>>>>>>> 1c88475ea (feat(bots): wire the verdict claim cycle to make targets)` wedged between the
`verify-closure:` target header and its recipe. No gate looked for it, so a squash's half-resolved
conflict became part of the shipped tree. These tests build a small tree and run the gate over it.
"""

from __future__ import annotations

import io
import contextlib
import json
from pathlib import Path

import pytest

from scripts import check_conflict_markers as gate

#: The gate's own coordinates, so a test that aims it at a temporary tree can hand them back.
REAL_REPO = gate.REPO
REAL_EXCEPTIONS = gate.EXCEPTIONS
REAL_TRACKED = gate.tracked_files


def build(tmp_path: Path, files: dict[str, str], exceptions: list[dict] | None = None):
    """Write a tree, point the gate at it, and return the tracked paths."""
    for rel, text in files.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    fixture = tmp_path / "tests" / "fixtures" / "conflict-marker-exceptions.json"
    fixture.parent.mkdir(parents=True, exist_ok=True)
    fixture.write_text(json.dumps({"exceptions": exceptions or []}))
    gate.REPO = tmp_path
    gate.EXCEPTIONS = fixture
    gate.tracked_files = lambda: sorted(files)


def run_check() -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = gate.check()
    return rc, buf.getvalue()


@pytest.fixture(autouse=True)
def _restore_gate_coordinates():
    """A test that aims the gate at a temporary tree must hand the real coordinates back."""
    yield
    gate.REPO = REAL_REPO
    gate.EXCEPTIONS = REAL_EXCEPTIONS
    gate.tracked_files = REAL_TRACKED


def test_the_marker_that_reached_main_is_a_finding(tmp_path):
    # The exact shape from mk/bots.mk:420 at head eb88b5ec7: a marker between a target header and
    # its recipe.
    build(tmp_path, {
        "mk/bots.mk": (
            "verify-closure: ## Prove a merged PR closed what its body claims\n"
            ">>>>>>> 1c88475ea (feat(bots): wire the verdict claim cycle to make targets)\n"
            "\t@test -n \"$(PR)\"\n"
        )
    })
    rc, out = run_check()
    assert rc == 1
    assert "mk/bots.mk" in out
    assert "line(s) 2" in out


def test_a_clean_tree_passes(tmp_path):
    build(tmp_path, {
        "Makefile": "all:\n\tmake test-unit\n",
        "docs/BOTS.md": "# Bots\n\nA target per bot.\n",
    })
    assert gate.check() == 0


def test_a_setext_heading_is_not_a_conflict(tmp_path):
    # A lone `=======` underlines a markdown heading; a real conflict brings a chevron.
    build(tmp_path, {"docs/BOTS.md": "Queued-run alarm\n===============\n\nReads every status.\n"})
    assert gate.check() == 0


def test_an_indented_marker_is_content_not_a_finding(tmp_path):
    build(tmp_path, {"tests/test_gate.py": "CASES = [\n    '<<<<<<< HEAD',\n    '>>>>>>> main',\n]\n"})
    assert gate.check() == 0


def test_a_dated_exception_exempts_its_file(tmp_path):
    build(
        tmp_path,
        {"tests/fixtures/marker_case.txt": "<<<<<<< HEAD\nours\n=======\ntheirs\n>>>>>>> branch\n"},
        [{"path": "tests/fixtures/marker_case.txt", "reason": "feeds a parser test",
          "date": "2026-12-03", "issue": "#5040"}],
    )
    assert gate.check() == 0


def test_a_stale_exception_fails(tmp_path, capsys):
    build(
        tmp_path,
        {"tests/fixtures/marker_case.txt": "no marker here anymore\n"},
        [{"path": "tests/fixtures/marker_case.txt", "reason": "feeds a parser test",
          "date": "2026-12-03", "issue": "#5040"}],
    )
    assert gate.check() == 1
    assert "stale" in capsys.readouterr().out


def test_the_shipped_tree_has_no_marker():
    # The gate against the real repository: mk/bots.mk's stray line is gone, and nothing else
    # tracked carries one.
    assert gate.check() == 0, "a tracked file carries a git conflict marker"


def test_the_gate_runs_in_ci_unit():
    from scripts import ci_unit
    assert "make check-conflict-markers" in ci_unit.MAKE_SEQUENCE
