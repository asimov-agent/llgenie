#!/usr/bin/env python3
"""Negative control for #3044: Strata moved its map to terminal/setup.py.

The run-fixer's failing step (job 137929500185, `make engine-bump (pin + derive + apply + regen)`)
died with `FileNotFoundError: .../strata/setup.py` because `scripts/strata_models.py` assumed the
map lives at the checkout root. These tests build that newer upstream layout (root setup.py absent,
terminal/setup.py present, with a sibling import that only resolves from terminal/) and prove the
sync path reads, imports, vendors and re-checks the file it actually found.

Fail on the pre-fix tree with the logged error; pass after the fix. Stdlib + pytest only.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
from scripts import strata_models as SM  # noqa: E402

SIBLING = "strata_control"  # the real Strata sibling package load_setup() evicts between trees
HF_FAMILY = "https://huggingface.co/ISTA-DASLab/Fixture-GGUF/resolve/" \
            "ed59f92082b1e93c0e96d60a8b11aab089b52f09/{q}/"

SETUP_PY = f'''
from strata_control import SIBLING

FAMILIES = {{
    "qwen": {{"name": "Qwen", "tag": "qwen", "title": "Qwen Fix", "by": "ISTA-DASLab",
              "about": "fixture", "hf": "{HF_FAMILY}",
              "file": "fix-{{q}}-0000{{i}}-of-00002.gguf", "shards": 2}},
}}
MODELS = {{"IQ3_XXS": {{"download_gb": 9.5, "ram_gb": 16, "families": ["qwen"]}}}}
HF_REVISIONS = {{"ISTA-DASLab/Fixture-GGUF": "ed59f92082b1e93c0e96d60a8b11aab089b52f09"}}

CONTEXTS = [8192, 32768, 65536, 131072, 262144]

def derived_factor(ctx: int, trained: int = 262144) -> float:
    return max(1.0, float(ctx) / float(trained))
'''


def _terminal_tree(tmp_path, monkeypatch, decoy=True):
    """A Strata checkout whose model map lives under terminal/, not at its root."""
    src = tmp_path / "src"
    terminal = src / "terminal"
    terminal.mkdir(parents=True)
    (terminal / "setup.py").write_text(SETUP_PY)
    (terminal / "strata_control").mkdir()
    (terminal / "strata_control" / "__init__.py").write_text('SIBLING = "from-terminal"\n')
    if decoy:
        # A root-level lookalike would satisfy a wrong sys.path insertion silently.
        (src / "strata_control").mkdir()
        (src / "strata_control" / "__init__.py").write_text('SIBLING = "from-root"\n')
    for key in [k for k in sys.modules if k == SIBLING or k.startswith(SIBLING + ".")]:
        monkeypatch.delitem(sys.modules, key, raising=False)
    return src


def _no_fetch(monkeypatch):
    def _boom(*args, **kwargs):
        raise AssertionError("sync of an explicit --src must not fetch")
    monkeypatch.setattr(SM, "checkout", _boom)


def test_terminal_layout_extracts_and_imports_from_its_own_directory(tmp_path, monkeypatch):
    # Given a checkout with only terminal/setup.py (the logged CI layout),
    src = _terminal_tree(tmp_path, monkeypatch)
    assert not (src / "setup.py").exists()
    # When the map is extracted, Then the terminal/ file is read and its sibling import
    # resolves from terminal/, not from a decoy at the checkout root.
    mod = SM.load_setup(src)
    assert mod.SIBLING == "from-terminal"
    extracted = SM.extract(src)
    assert extracted["models"]["IQ3_XXS"]["download_gb"] == 9.5
    assert extracted["families"]["qwen"]["repo"] == "ISTA-DASLab/Fixture-GGUF"
    assert SM.setup_path(src).relative_to(src).as_posix() == "terminal/setup.py"


def test_sync_vendors_the_file_it_read_and_the_hermetic_check_agrees(tmp_path, monkeypatch):
    # Given the terminal/ layout, When sync runs on the source it was given,
    src = _terminal_tree(tmp_path, monkeypatch)
    _no_fetch(monkeypatch)
    out = tmp_path / "data" / "strata_models.json"
    vendor = tmp_path / "data" / "vendor" / "strata"
    assert SM.main(["sync", "--src", str(src), "--out", str(out), "--vendor", str(vendor)]) == 0
    # Then the vendored file, its import surface and its provenance all name what was read.
    assert (vendor / "setup.py").read_text() == SETUP_PY
    assert (vendor / "strata_control" / "__init__.py").read_text() == 'SIBLING = "from-terminal"\n'
    man = json.loads((vendor / "manifest.json").read_text())
    assert man["source_path"] == "terminal/setup.py"
    # And the hermetic check re-derives the same map from that vendor, with no fetch.
    assert SM.main(["check", "--out", str(out), "--vendor", str(vendor)]) == 0


def test_check_live_accepts_the_terminal_layout(tmp_path, monkeypatch):
    # Given an explicit upstream tree with the new layout, the live audit uses it too.
    src = _terminal_tree(tmp_path, monkeypatch, decoy=False)
    _no_fetch(monkeypatch)
    out = tmp_path / "data" / "strata_models.json"
    out.parent.mkdir(parents=True)
    out.write_text(json.dumps(SM.extract(src), indent=2) + "\n")
    assert SM.main(["check-live", "--src", str(src), "--out", str(out)]) == 0


def test_a_tree_with_neither_setup_path_names_both_candidates(tmp_path):
    # Given no map at all, Then the failure names BOTH paths instead of a bare missing file.
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(SystemExit) as exc:
        SM.setup_path(empty)
    msg = str(exc.value)
    assert "setup.py" in msg and "terminal/setup.py" in msg


def test_a_sibling_in_tools_is_vendored_not_borrowed_from_the_checkout(tmp_path, monkeypatch):
    # Given a pinned setup.py whose import surface sits in terminal/tools/ - v0.2.28's
    # `import download_source  # noqa: E402  tools/download_source.py`, the ModuleNotFoundError
    # that reddened `make check-strata-models` on the strata bump (issue #3543) - the file
    # puts its own tools/ on sys.path exactly as upstream does.
    src = _terminal_tree(tmp_path, monkeypatch)
    (src / "terminal" / "tools").mkdir()
    (src / "terminal" / "tools" / "download_source.py").write_text('SOURCE = "vendor"\n')
    (src / "terminal" / "setup.py").write_text(
        SETUP_PY + "\nimport sys\nfrom pathlib import Path\n"
        'sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))\n'
        "import download_source  # noqa: E402\n"
    )
    _no_fetch(monkeypatch)
    out = tmp_path / "data" / "strata_models.json"
    vendor = tmp_path / "data" / "vendor" / "strata"
    # When sync vendors the tree, Then the sibling is copied into the vendor and recorded,
    # instead of being satisfied by the checkout still sitting on sys.path.
    assert SM.main(["sync", "--src", str(src), "--out", str(out), "--vendor", str(vendor)]) == 0
    assert (vendor / "download_source.py").read_text() == 'SOURCE = "vendor"\n'
    man = json.loads((vendor / "manifest.json").read_text())
    assert "download_source.py" in man["files"]
    # And the hermetic check re-derives the map from the vendor ALONE, in a fresh interpreter.
    assert SM.main(["check", "--out", str(out), "--vendor", str(vendor)]) == 0
