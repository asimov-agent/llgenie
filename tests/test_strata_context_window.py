"""The context window the Strata map carries (#243).

Given: Strata's pinned `setup.py`, which states the model's trained length (262,144) and the
ladder of contexts it offers. When `make sync-strata-models` regenerates `data/strata_models.json`,
Then every family entry carries that window, the shape check refuses a map that lost it, and a
consumer reads it from the committed map alone — no Hub call, no GGUF read.

Every number asserted here comes from a fixture source or the committed map, never from a literal
llgenie believes Strata uses.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

from scripts import model_engine_pick as MP
from scripts import strata_models as SM

HF_FAMILY = "https://huggingface.co/ISTA-DASLab/Fixture-GGUF/resolve/" \
            "ed59f92082b1e93c0e96d60a8b11aab089b52f09/{q}/"


def _checkout(tmp_path: Path, trained: int = 262144, ladder: tuple[int, ...] = (8192, 262144)) -> Path:
    """A Strata checkout whose setup.py names a trained window in the shape the reader expects."""
    src = tmp_path / "src"
    src.mkdir()
    (src / "setup.py").write_text(
        f'FAMILIES = {{\n    "qwen": {{"title": "Qwen Fix", "hf": "{HF_FAMILY}", '
        '"file": "fix-{q}-0000{i}-of-00002.gguf", "shards": 2},\n}\n\n'
        'MODELS = {"IQ3_XXS": {"download_gb": 9.5, "ram_gb": 16, "families": ["qwen"]}}\n\n'
        'HF_REVISIONS = {"ISTA-DASLab/Fixture-GGUF": "ed59f92082b1e93c0e96d60a8b11aab089b52f09"}\n\n'
        f"CONTEXTS = {list(ladder)}\n\n"
        f"def derived_factor(ctx: int, trained: int = {trained}) -> float:\n"
        "    return max(1.0, float(ctx) / float(trained))\n\n\n"
        "def main():\n    raise SystemExit('setup.py must not run its installer when imported')\n"
    )
    return src


def test_the_committed_map_carries_a_window_for_every_family():
    # Given the committed map, When its families are read, Then each names a positive window
    # and the ladder, at whatever pin the skill declares (#243).
    m = json.loads((ROOT / "data" / "strata_models.json").read_text())
    assert SM.family_window_problems(m["families"]) == []
    assert all(fam["context"] > 0 for fam in m["families"].values())
    # The window is the ceiling of the engine's own ladder: the trained length cannot exceed
    # the largest context the source offers, and every family's window is in that set.
    for fam in m["families"].values():
        assert fam["context"] in fam["context_options"], fam["title"]
    qwen = m["families"]["qwen"]
    assert qwen["context"] == 262144, "read from setup.py's derived_factor(trained=...)"


def test_the_shape_rule_requires_a_positive_window():
    # Given a map whose family lost the field or carries a nonsense one,
    # When the window rule is checked, Then the defect is named by family.
    problems = SM.family_window_problems({"qwen": {"title": "Qwen", "repo": "x/y"}})
    assert problems == ["qwen: carries no `context` (the trained window the source names)"]
    bad = {"qwen": {"title": "Qwen", "repo": "x/y", "context": 0},
           "swift": {"title": "Swift", "repo": "x/z", "context": True},
           "coder": {"title": "Coder", "repo": "x/w", "context": "262144"}}
    named = SM.family_window_problems(bad)
    assert any("qwen" in p for p in named) and any("swift" in p for p in named)
    assert any("coder" in p for p in named)
    good = {"qwen": {"title": "Qwen", "repo": "x/y", "context": 262144,
                     "context_options": [8192, 262144]}}
    assert SM.family_window_problems(good) == []


def test_a_consumer_reads_the_window_from_the_map_alone(tmp_path, monkeypatch):
    # Given only a map file, When a consumer asks what a family can serve,
    # Then the answer is the trained window, read from that file and nothing else.
    out = tmp_path / "strata_models.json"
    out.write_text(json.dumps({"families": {"qwen": {"title": "Qwen", "repo": "x/y",
                                                      "context": 131072, "context_options": [8192, 131072]}}}))
    monkeypatch.setattr(MP, "STRATA_MODELS", out)
    assert MP.strata_context("qwen") == 131072
    try:
        MP.strata_context("nosuch")
    except ValueError as exc:
        assert "not in the Strata map" in str(exc)
    else:
        raise AssertionError("an unknown family must be named, not answered")
    # A map that lost the window raises rather than serving a guessed ceiling.
    out.write_text(json.dumps({"families": {"qwen": {"title": "Qwen", "repo": "x/y"}}}))
    try:
        MP.strata_context("qwen")
    except ValueError as exc:
        assert "no context window" in str(exc)
    else:
        raise AssertionError("a family without a window must raise, not default")


def test_the_window_comes_from_the_source_not_from_a_literal(tmp_path):
    # Given a fixture source that names a different trained length, When sync extracts from it,
    # Then the map carries THAT number — llgenie holds no literal to fall back on.
    src = _checkout(tmp_path, trained=131072, ladder=(8192, 131072))
    fam = SM.extract(src)["families"]["qwen"]
    assert fam["context"] == 131072
    assert fam["context_options"] == [8192, 131072]
    # A family whose own table states a window keeps its own.
    src2 = tmp_path / "src2"
    src2.mkdir()
    (src2 / "setup.py").write_text(
        'FAMILIES = {"qwen": {"title": "Qwen", "hf": "' + HF_FAMILY + '", "context": 32768, '
        '"file": "fix-{q}.gguf", "shards": 1}}\n\n'
        'MODELS = {"IQ3_XXS": {"download_gb": 9.5, "ram_gb": 16, "families": ["qwen"]}}\n\n'
        "HF_REVISIONS = {}\nCONTEXTS = [8192, 32768, 262144]\n"
        "def derived_factor(ctx: int, trained: int = 262144) -> float:\n"
        "    return max(1.0, float(ctx) / float(trained))\n\n"
        "def main():\n    raise SystemExit('no installer')\n"
    )
    fam2 = SM.extract(src2)["families"]["qwen"]
    assert fam2["context"] == 32768, "the family's own entry wins over the module default"


def test_a_source_with_no_named_window_is_refused(tmp_path):
    # Given a setup.py that names no trained length anywhere,
    # When extract() runs, Then it fails loudly and names the file, rather than guessing.
    src = tmp_path / "src"
    src.mkdir()
    (src / "setup.py").write_text(
        f'FAMILIES = {{\n    "qwen": {{"title": "Qwen", "hf": "{HF_FAMILY}", '
        '"file": "fix-{q}.gguf", "shards": 1},\n}\n\n'
        'MODELS = {"IQ3_XXS": {"download_gb": 9.5, "ram_gb": 16, "families": ["qwen"]}}\n\n'
        "HF_REVISIONS = {}\nCONTEXTS = [8192, 65536]\n\n\n"
        "def main():\n    raise SystemExit('no installer')\n"
    )
    try:
        SM.extract(src)
    except SystemExit as exc:
        assert "no trained context window" in str(exc) and "setup.py" in str(exc)
    else:
        raise AssertionError("a source with no trained length must not yield a map")


def test_sync_writes_the_window_and_check_accepts_it(tmp_path, monkeypatch):
    # Given a checkout, When sync runs and check runs against the map it wrote,
    # Then both pass — the window is part of the map the hermetic check verifies.
    src = _checkout(tmp_path)
    out = tmp_path / "data" / "strata_models.json"
    vendor = tmp_path / "data" / "vendor" / "strata"
    monkeypatch.setattr(SM, "checkout", lambda *a, **k: (_ for _ in ()).throw(AssertionError("sync --src must not fetch")))
    assert SM.main(["sync", "--src", str(src), "--out", str(out), "--vendor", str(vendor)]) == 0
    assert SM.main(["check", "--out", str(out), "--vendor", str(vendor)]) == 0
    map_text = json.loads(out.read_text())
    assert map_text["families"]["qwen"]["context"] == 262144
    # A hand-edited map that drops the window is red, not merely different.
    stripped = json.loads(out.read_text())
    del stripped["families"]["qwen"]["context"]
    out.write_text(json.dumps(stripped))
    assert SM.main(["check", "--out", str(out), "--vendor", str(vendor)]) == 1


def test_check_strata_models_is_still_the_ci_gate():
    # The window rule is enforced by the gate CI already runs — no new lane, no new job.
    assert "make check-strata-models" in (ROOT / "scripts" / "ci_unit.py").read_text()
    target = (ROOT / "mk" / "engines.mk").read_text()
    assert "check-strata-models:" in target
