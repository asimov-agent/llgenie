#!/usr/bin/env python3
"""The recipe-interpreter gate (issue #6503): a make recipe that runs a scripts/ script with a bare
interpreter is only a finding when that interpreter cannot satisfy the script's imports.

Given: a tree whose make file runs a yaml-importing script with `python3`, and a probe that reports
the bare interpreter missing yaml while the resolved one has it.
When: the gate scans the tree.
Then: `check` names the recipe line and exits 1, `report` names it and exits 0.

Given: the same recipe written with `$(PY)`.
When: the gate scans the tree.
Then: `check` exits 0 — the interpreter named is the one the Makefile resolves.

Given: a recipe that runs a stdlib-only script with bare `python3`.
When: the gate scans the tree.
Then: there is no finding: nothing needs a wheel, so the interpreter choice is not a defect.
"""
from __future__ import annotations

import sys
from pathlib import Path

import scripts.check_recipe_interpreter as gate


def _tree(tmp_path: Path, recipe: str, script_body: str) -> Path:
    (tmp_path / "mk").mkdir(parents=True, exist_ok=True)
    (tmp_path / "scripts").mkdir(parents=True, exist_ok=True)
    (tmp_path / "mk" / "gates.mk").write_text(
        "check-example: ## example gate\n" + recipe + "\n", encoding="utf-8")
    (tmp_path / "scripts" / "example.py").write_text(script_body, encoding="utf-8")
    return tmp_path


def _probe(monkeypatch, bare_ok: bool, py_ok: bool) -> None:
    """Replace the subprocess probe with a deterministic verdict for `yaml`."""
    monkeypatch.setattr(gate, "interpreter_can",
                        lambda interp, module: (bare_ok if interp == gate.BARE_INTERPRETER else py_ok))


def test_a_bare_recipe_that_cannot_import_is_a_finding(tmp_path, monkeypatch):
    # Given
    tree = _tree(tmp_path, "\tpython3 scripts/example.py check", "import yaml\n")
    _probe(monkeypatch, bare_ok=False, py_ok=True)
    # When
    findings = gate.scan(tree)
    # Then
    assert findings == [{"file": "mk/gates.mk", "line": 2, "script": "scripts/example.py",
                         "imports": ["yaml"], "py_lines": []}]
    assert gate.check(tree) == 1


def test_the_resolved_interpreter_closes_the_finding(tmp_path, monkeypatch):
    # Given
    tree = _tree(tmp_path, "\t$(PY) scripts/example.py check", "import yaml\n")
    _probe(monkeypatch, bare_ok=False, py_ok=True)
    # When
    findings = gate.scan(tree)
    # Then
    assert findings == []
    assert gate.check(tree) == 0


def test_a_stdlib_only_script_is_never_a_finding(tmp_path, monkeypatch):
    # Given
    tree = _tree(tmp_path, "\tpython3 scripts/example.py check", "import json, sys\nfrom pathlib import Path\n")
    _probe(monkeypatch, bare_ok=False, py_ok=True)
    # When
    findings = gate.scan(tree)
    # Then
    assert findings == []
    assert gate.check(tree) == 0


def test_repository_code_is_not_a_dependency(tmp_path, monkeypatch):
    # Given: the script imports a sibling module that lives in the tree, not a wheel
    tree = _tree(tmp_path, "\tpython3 scripts/example.py check", "import sibling\n")
    (tmp_path / "scripts" / "sibling.py").write_text("", encoding="utf-8")
    _probe(monkeypatch, bare_ok=False, py_ok=True)
    # When
    findings = gate.scan(tree)
    # Then
    assert findings == []


def test_docstring_prose_is_not_read_as_an_import(tmp_path, monkeypatch):
    # Given
    tree = _tree(tmp_path, "\tpython3 scripts/example.py check",
                '"""This script does not import the gates; it imports nothing."""\n')
    _probe(monkeypatch, bare_ok=False, py_ok=True)
    # When
    assert gate.imported_modules(tree / "scripts" / "example.py") == set()
    # Then
    assert gate.scan(tree) == []


def test_the_report_prints_and_never_fails(tmp_path, monkeypatch, capsys):
    # Given
    tree = _tree(tmp_path, "\tpython3 scripts/example.py check", "import yaml\n")
    _probe(monkeypatch, bare_ok=False, py_ok=True)
    # When
    rc = gate.report(tree)
    # Then
    assert rc == 0
    out = capsys.readouterr().out
    assert "mk/gates.mk:2" in out and "yaml" in out


def test_the_probe_is_measured_not_assumed():
    # Given: the interpreter running this test can import a stdlib module
    # When: the probe is asked the same question about itself
    # Then: it answers by running it, and caches the answer
    assert gate.interpreter_can(sys.executable, "json") is True
    assert ("json" in [k[1] for k in gate._probe_cache if k[0] == sys.executable]) is True
