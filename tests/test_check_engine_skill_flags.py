"""Issue #242: every launch flag an engine skill documents must be emitted or declared operator-only.

Hermetic: every case builds its own skills/ + containers/engines/params/ tree in a tmpdir, plus two
tests that read the REAL tree - one proving the drift is closed at this head, one proving the gate
is not vacuous by stripping a real declaration from a copy.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scripts.check_engine_skill_flags import check, census, findings  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent

SKILL = """---
name: engine-x
id: x
---

# X

## Hardware parameters

- **cuda:** big cards only. Placement: {flags}

## Launch

`x serve --model M --port 11434`
"""


def make_root(tmp_path: Path, flags: str, launch: str) -> Path:
    skill = tmp_path / "skills" / "engines" / "x" / "SKILL.md"
    skill.parent.mkdir(parents=True, exist_ok=True)
    skill.write_text(SKILL.format(flags=flags))
    params = tmp_path / "containers" / "engines" / "params"
    params.mkdir(parents=True, exist_ok=True)
    (params / "x.json").write_text(json.dumps({"variants": {"cuda": {"launch": launch}}}))
    return tmp_path


def test_documented_flag_that_is_emitted_passes(tmp_path):
    root = make_root(tmp_path, "`--resident-budget-gib 12`", "x serve --resident-budget-gib 12")
    assert findings(root) == []
    assert check(root) == 0


def test_documented_flag_that_is_never_emitted_fails(tmp_path):
    root = make_root(tmp_path, "`--resident-budget-gib 12`", "x serve")
    found = findings(root)
    assert len(found) == 1
    assert "x" in found[0] and "--resident-budget-gib" in found[0]
    assert check(root) == 1


def test_operator_only_declaration_on_the_bullet_exempts(tmp_path):
    root = make_root(tmp_path, "`--resident-budget-gib 12` (operator-only: the operator picks it)",
                    "x serve")
    assert findings(root) == []
    assert check(root) == 0


def test_operator_only_declaration_on_the_heading_exempts(tmp_path):
    root = make_root(tmp_path, "`--tp 2` for 2-rank", "x serve")
    skill = root / "skills" / "engines" / "x" / "SKILL.md"
    skill.write_text(skill.read_text().replace("## Hardware parameters",
                                              "## Hardware parameters (operator-only)"))
    assert findings(root) == []
    assert check(root) == 0


def test_a_flag_outside_the_documented_sections_is_not_claimed(tmp_path):
    root = make_root(tmp_path, "", "x serve")
    skill = root / "skills" / "engines" / "x" / "SKILL.md"
    skill.write_text(skill.read_text().replace("`x serve --model M --port 11434`",
                                              "`x serve --model M --port 11434 --tp 2`"))
    assert findings(root) == []


def test_a_continuation_line_of_the_same_bullet_still_belongs_to_it(tmp_path):
    root = make_root(tmp_path, "`--resident-budget-gib 12`,\n  `--kv int8`", "x serve")
    found = findings(root)
    assert len(found) == 2
    assert any("--kv" in line for line in found)
    assert check(root) == 1


def test_the_shipped_tree_has_no_drift():
    """Every flag the shipped skills document is emitted or marked operator-only at this head."""
    found = findings(REPO_ROOT)
    if found:
        pytest.fail("documented launch flags the params never emit:\n" + "\n".join(found))
    rows = census(REPO_ROOT)
    assert rows, "the census found no documented launch flags at all"
    assert all(state in ("emitted", "operator-only") for _, _, state in rows)


def test_the_gate_is_not_vacuous(tmp_path):
    """Stripping the declaration from a copy of a real skill re-opens the drift it closed."""
    root = tmp_path / "repo"
    (root / "skills" / "engines" / "strata").mkdir(parents=True)
    (root / "containers" / "engines" / "params").mkdir(parents=True)
    original = (REPO_ROOT / "skills" / "engines" / "strata" / "SKILL.md").read_text()
    assert "(operator-only)" in original, "the Strata skill carries the declaration the gate reads"
    (root / "skills" / "engines" / "strata" / "SKILL.md").write_text(
        original.replace("(operator-only)", "(derived from free RAM)"))
    (root / "containers" / "engines" / "params" / "strata.json").write_text(
        (REPO_ROOT / "containers" / "engines" / "params" / "strata.json").read_text())
    found = findings(root)
    assert found, "removing the declaration must re-open the drift"
    assert any("--resident-budget-gib" in line for line in found)
    assert check(root) == 1
