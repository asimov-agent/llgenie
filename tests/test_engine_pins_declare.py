"""A bump that moves a release-URL wheel moves its pin-exception record too (issue #6544)."""
from __future__ import annotations

import json

import pytest

from scripts import engine_pins

OLD = "uv pip install --system https://github.com/o/e/releases/download/v1/e-1-cp312.whl"
NEW = "uv pip install --system https://github.com/o/e/releases/download/v2/e-2-cp312.whl"


def _tree(tmp_path, monkeypatch, install, declared):
    params = tmp_path / "containers" / "engines" / "params"
    params.mkdir(parents=True)
    (params / "e.json").write_text(json.dumps({"variants": {"cuda": {"install": install}}}))
    decl = tmp_path / "containers" / "engines" / "pin_exceptions.json"
    decl.write_text(json.dumps({"exceptions": declared}))
    monkeypatch.setattr(engine_pins, "REPO", tmp_path)
    return decl


def _row(line, owner="e/cuda image", reason="kept reason"):
    return {"line": line, "owner": owner, "reason": reason,
            "source": "containers/engines/params/e.json", "variant": "cuda"}


def _gate_problems(decl):
    declared, err = engine_pins.load_declarations(decl)
    assert err == ""
    return declared


def test_a_moved_url_rewrites_the_record_and_keeps_owner_and_reason(tmp_path, monkeypatch):
    """The old declaration follows the URL; its owner and reason survive."""

    # Given params that moved from OLD to NEW and a record still naming OLD
    decl = _tree(tmp_path, monkeypatch, [NEW], [_row(OLD, owner="custom owner")])

    # When the bump declares the release-URL wheels
    written = engine_pins.declare_release_url_wheels("e", decl)

    # Then the record names NEW, with its owner and reason preserved, and nothing else changed
    rows = json.loads(decl.read_text())["exceptions"]
    assert written == [NEW]
    assert [r["line"] for r in rows] == [NEW]
    assert rows[0]["owner"] == "custom owner" and rows[0]["reason"] == "kept reason"
    assert ("containers/engines/params/e.json", "cuda", NEW) in _gate_problems(decl)


def test_a_new_url_line_with_no_record_gets_one(tmp_path, monkeypatch):
    """A release-URL line nobody declared is declared with the standard reason."""

    # Given params carrying a release-URL wheel and no record
    decl = _tree(tmp_path, monkeypatch, [NEW], [])

    # When the bump declares it
    engine_pins.declare_release_url_wheels("e", decl)

    # Then a record exists with the standard reason and owning image
    (row,) = json.loads(decl.read_text())["exceptions"]
    assert row["line"] == NEW and row["reason"] == engine_pins.RELEASE_URL_REASON
    assert row["owner"] == "e/cuda image"


def test_a_second_run_changes_nothing(tmp_path, monkeypatch):
    """The declaration step is idempotent and leaves other engines' records alone."""

    # Given a declared tree plus an unrelated record
    other = dict(_row("python3 -m pip install -r x.txt"), source="containers/engines/params/z.json")
    decl = _tree(tmp_path, monkeypatch, [NEW], [other])
    engine_pins.declare_release_url_wheels("e", decl)
    first = decl.read_text()

    # When it runs again
    written = engine_pins.declare_release_url_wheels("e", decl)

    # Then nothing is written and the unrelated record is intact
    assert written == [] and decl.read_text() == first
    assert other in json.loads(first)["exceptions"]


def test_the_real_tree_needs_no_declaration_change():
    """On the committed tree the step is a no-op, so a bump that moves nothing writes nothing."""

    # Given the committed params and declarations
    before = engine_pins.DECLARATIONS.read_bytes()

    # When every engine's release-URL wheels are declared
    for path in sorted(engine_pins.PARAMS.glob("*.json")):
        assert engine_pins.declare_release_url_wheels(path.stem) == []

    # Then the declaration file is byte-identical
    assert engine_pins.DECLARATIONS.read_bytes() == before
