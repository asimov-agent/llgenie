#!/usr/bin/env python3
"""The instruction-corpus budget ratchets, it does not merely report (issue #6205).

Given a fixture corpus under, at, and over each ceiling, with a grandfathered
baseline row where a file is already over budget.
When the gate runs on each fixture, and on the real tree.
Then an under-budget file is green, a first-time breach is red, a grandfathered
file is green while it shrinks and red when it grows, the report never fails,
the Makefile and the unit battery both carry the target, and the committed
baseline is consistent with the tree it ships with.
"""
from __future__ import annotations

import json
from pathlib import Path

from scripts import agents_budget
from scripts import ci_unit
from scripts import issue_bot_gates


def _tree(root: Path, agents_bytes: int, soul_lines: int, skill_chars: int) -> None:
    (root / "AGENTS.md").write_text("x" * agents_bytes, encoding="utf-8")
    soul = root / "agents" / "llgenie-planner" / "SOUL.md"
    soul.parent.mkdir(parents=True, exist_ok=True)
    soul.write_text("\n".join(["persona"] * soul_lines) + "\n", encoding="utf-8")
    skill = root / "agents" / "llgenie-planner" / "skills" / "planner" / "SKILL.md"
    skill.parent.mkdir(parents=True, exist_ok=True)
    skill.write_text("y" * skill_chars, encoding="utf-8")


def _write_baseline(root: Path, entries: dict) -> None:
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / agents_budget.BASELINE).write_text(
        json.dumps({"measured_by": "scripts/agents_budget.py", "entries": entries}, indent=2),
        encoding="utf-8",
    )


def test_a_corpus_inside_every_ceiling_is_green(tmp_path: Path) -> None:
    _tree(tmp_path, agents_bytes=1_000, soul_lines=30, skill_chars=1_000)
    assert agents_budget.findings(tmp_path) == []
    assert agents_budget.main(["check", "--root", str(tmp_path)]) == 0


def test_a_first_time_breach_of_each_ceiling_is_red(tmp_path: Path) -> None:
    _tree(tmp_path, agents_bytes=agents_budget.AGENTS_MAX_BYTES + 1,
          soul_lines=agents_budget.SOUL_MAX_LINES + 1,
          skill_chars=agents_budget.SKILL_MAX_CHARS + 1)
    found = agents_budget.findings(tmp_path)
    assert len(found) == 3
    assert any("AGENTS.md is over budget" in line for line in found)
    assert any("SOUL.md is over budget" in line for line in found)
    assert any("SKILL.md is over budget" in line for line in found)
    assert agents_budget.main(["check", "--root", str(tmp_path)]) == 1


def test_a_grandfathered_file_stays_green_while_it_shrinks(tmp_path: Path) -> None:
    over = agents_budget.AGENTS_MAX_BYTES + 500
    _tree(tmp_path, agents_bytes=over, soul_lines=20, skill_chars=100)
    _write_baseline(tmp_path, {"AGENTS.md": over})
    assert agents_budget.findings(tmp_path) == []
    (tmp_path / "AGENTS.md").write_text("x" * (over - 100), encoding="utf-8")
    assert agents_budget.findings(tmp_path) == []


def test_growth_past_a_grandfathered_baseline_is_red(tmp_path: Path) -> None:
    _tree(tmp_path, agents_bytes=agents_budget.AGENTS_MAX_BYTES + 10,
          soul_lines=20, skill_chars=100)
    _write_baseline(tmp_path, {"AGENTS.md": agents_budget.AGENTS_MAX_BYTES + 10})
    (tmp_path / "AGENTS.md").write_text("x" * (agents_budget.AGENTS_MAX_BYTES + 11), encoding="utf-8")
    found = agents_budget.findings(tmp_path)
    assert len(found) == 1
    assert "grew past its grandfathered baseline" in found[0]


def test_a_file_brought_under_the_ceiling_needs_no_baseline_row(tmp_path: Path) -> None:
    _tree(tmp_path, agents_bytes=agents_budget.AGENTS_MAX_BYTES - 1,
          soul_lines=20, skill_chars=100)
    _write_baseline(tmp_path, {"AGENTS.md": agents_budget.AGENTS_MAX_BYTES + 100})
    assert agents_budget.findings(tmp_path) == []


def test_the_report_prints_the_census_without_failing(tmp_path: Path) -> None:
    _tree(tmp_path, agents_bytes=agents_budget.AGENTS_MAX_BYTES + 1,
          soul_lines=20, skill_chars=100)
    assert agents_budget.main(["report", "--root", str(tmp_path)]) == 0


def test_record_writes_only_the_files_over_their_ceiling(tmp_path: Path) -> None:
    _tree(tmp_path, agents_bytes=agents_budget.AGENTS_MAX_BYTES + 3,
          soul_lines=agents_budget.SOUL_MAX_LINES + 2, skill_chars=100)
    agents_budget.record(tmp_path)
    entries = agents_budget.load_baseline(tmp_path)
    assert entries == {"AGENTS.md": agents_budget.AGENTS_MAX_BYTES + 3,
                       "agents/llgenie-planner/SOUL.md": agents_budget.SOUL_MAX_LINES + 2}
    assert agents_budget.main(["check", "--root", str(tmp_path)]) == 0


def test_the_budget_gate_is_wired_into_the_make_contract_and_the_battery() -> None:
    root = Path(__file__).resolve().parent.parent
    gates = (root / "mk" / "gates.mk").read_text(encoding="utf-8")
    assert "check-agents-budget: ## CI" in gates
    assert "agents-budget-report: ## CI" in gates
    assert "agents-budget-report check-agents-budget" in gates
    assert "make check-agents-budget" in ci_unit.MAKE_SEQUENCE
    assert "check-agents-budget" in issue_bot_gates.DEFERRED, (
        "every ci-unit gate must be classified (issue #475)")
    layers = json.loads((root / "scripts" / "package-layers.json").read_text(encoding="utf-8"))
    modules = {m for group in layers["groups"].values() for m in group}
    assert "agents_budget" in modules, "scripts/agents_budget.py must belong to a layer (issue #795)"


def test_the_shipped_baseline_matches_the_shipped_corpus() -> None:
    root = Path(__file__).resolve().parent.parent
    entries = agents_budget.load_baseline(root)
    for item in agents_budget.measure(root):
        recorded = entries.get(item["file"])
        if recorded is None:
            continue
        assert recorded >= agents_budget.measured_of(item), (
            f"{item['file']}: baseline row {recorded} is below the measured "
            f"{agents_budget.measured_of(item)}, which the ratchet would read as growth")
        assert agents_budget.measured_of(item) > item["limit"], (
            f"{item['file']}: a baseline row for a file inside its ceiling is dead weight")
    assert agents_budget.main(["check", "--root", str(root)]) == 0
