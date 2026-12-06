"""The fleet map is derived from the tree, and the gate reddens on a lane that owns nothing (issue #6213).

Every case builds a fixture tree in a temp directory: CI has no live profiles (issue #928), so the
committed tree is the only source the gate may read, and a fake tree is the only way to prove the gate
can say "no".
"""
from __future__ import annotations

import json
from pathlib import Path

from scripts.fleet_map import (census, check, dispatch_legs, findings, handoffs, print_report,
                              render_entry_points, sync_lane_table, workflow_legs)


def tree(root: Path, profiles: list[str], souls: dict[str, list[str]], docs: str,
         workflows: dict[str, str]) -> Path:
    """Write a minimal repository whose only truth is the manifest, the lane instructions and the Makefile."""
    manifest = {
        "profiles": [{"name": name, "rules": ["never-merge"] if i % 2 else []}
                     for i, name in enumerate(profiles)]
    }
    (root / "agents").mkdir(parents=True, exist_ok=True)
    (root / "agents" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    for profile, targets in souls.items():
        lane = root / "agents" / profile
        lane.mkdir(parents=True, exist_ok=True)
        body = "\n".join(f"- run `make {target}` to prove it" for target in targets)
        (lane / "SOUL.md").write_text(f"# {profile}\n\n{body}\n", encoding="utf-8")
    (root / "docs").mkdir(parents=True, exist_ok=True)
    (root / "docs" / "FLEET-SOP.md").write_text(docs, encoding="utf-8")
    (root / "mk").mkdir(parents=True, exist_ok=True)
    (root / "mk" / "gates.mk").write_text("", encoding="utf-8")
    workflows_dir = root / ".github" / "workflows"
    workflows_dir.mkdir(parents=True, exist_ok=True)
    for name, text in workflows.items():
        (workflows_dir / name).write_text(text, encoding="utf-8")
    defined = sorted({target for targets in souls.values() for target in targets})
    (root / "Makefile").write_text(
        "\n".join(f"{target}: ## CI: the gate\n\techo ok\n" for target in defined),
        encoding="utf-8",
    )
    return root


def test_a_lane_that_owns_no_target_is_a_finding(tmp_path: Path) -> None:
    root = tree(tmp_path, ["llgenie-planner", "llgenie-analyst"],
                {"llgenie-planner": ["check-docs"], "llgenie-analyst": []},
                "## Handoffs\n\nnothing here\n", {})
    problems = findings(root)
    assert any(p["rule"] == "no-entry-point" and p["subject"] == "llgenie-analyst" for p in problems)
    assert check(root) == 1


def test_a_clean_tree_passes(tmp_path: Path) -> None:
    root = tree(tmp_path, ["llgenie-planner", "llgenie-analyst"],
                {"llgenie-planner": ["check-docs"], "llgenie-analyst": ["issue-bodies-report"]},
                "## Handoffs\n\nnothing here\n", {"planner.yml": "hermes -p llgenie-planner\n"})
    assert findings(root) == []
    assert check(root) == 0
    census_data = census(root)
    assert census_data["lanes"]["llgenie-planner"]["dispatched_by"] == ["planner.yml"]
    assert census_data["lanes"]["llgenie-analyst"]["ci_legs"] == []


def test_a_doc_citing_a_target_the_makefile_does_not_define_reddens(tmp_path: Path) -> None:
    root = tree(tmp_path, ["llgenie-planner", "llgenie-analyst"],
                {"llgenie-planner": ["check-docs"], "llgenie-analyst": ["check-docs"]},
                "The SOP asserts `make check-fleet-map` proves the map, but nothing defines it.\n", {})
    problems = findings(root)
    assert any(p["rule"] == "target-not-defined" and "check-fleet-map" in p["subject"] for p in problems)
    assert check(root) == 1


def test_a_workflow_dispatching_an_unmanifested_lane_reddens(tmp_path: Path) -> None:
    root = tree(tmp_path, ["llgenie-planner", "llgenie-analyst"],
                {"llgenie-planner": ["check-docs"], "llgenie-analyst": ["check-docs"]},
                "## Handoffs\n\nnothing\n", {"ghost.yml": "hermes -p llgenie-ghost-lane\n"})
    assert "llgenie-ghost-lane" in dispatch_legs(root)
    assert any(p["rule"] == "unknown-profile" for p in findings(root))
    assert check(root) == 1


def test_a_prose_mention_is_not_a_dispatch(tmp_path: Path) -> None:
    root = tree(tmp_path, ["llgenie-planner", "llgenie-analyst"],
                {"llgenie-planner": ["check-docs"], "llgenie-analyst": ["check-docs"]},
                "## Handoffs\n\nnothing\n",
                {"runner.yml": "# the host clock llgenie-fleet-sync-tick is one clock\n"})
    assert dispatch_legs(root) == {}
    assert workflow_legs(root) == {"llgenie-fleet-sync-tick": ["runner.yml"]}
    assert check(root) == 0


def test_the_handoff_table_resolves_prose_lane_names(tmp_path: Path) -> None:
    root = tree(tmp_path, ["llgenie-planner", "llgenie-analyst"],
                {"llgenie-planner": ["check-docs"], "llgenie-analyst": ["check-docs"]},
                "## Handoffs\n\n"
                "| From | To | The artifact | The gate |\n"
                "|---|---|---|---|\n"
                "| planner | the analyst lane | an issue body | `make check-issue-bodies` |\n"
                "\n## Escalation\n", {})
    assert handoffs(root) == [("llgenie-planner", "an issue body", "llgenie-analyst")]


def test_the_report_never_blocks_a_merge(tmp_path: Path) -> None:
    root = tree(tmp_path, ["llgenie-planner", "llgenie-analyst"],
                {"llgenie-planner": [], "llgenie-analyst": []}, "## Handoffs\n\nnothing\n", {})
    assert findings(root)
    assert print_report(root) == 0
    assert len(census(root)["lanes"]) == 2


def test_a_hand_written_lane_column_is_a_drift(tmp_path: Path) -> None:
    # Given a SOP lane table whose Entry point column was written by hand and names a target
    # the lane's own instructions never mention
    root = tree(tmp_path, ["llgenie-planner", "llgenie-analyst"],
                {"llgenie-planner": ["check-docs"], "llgenie-analyst": ["check-docs"]},
                "## The lanes\n\n"
                "| Lane | Entry point | Artifact it lands |\n"
                "|---|---|---|\n"
                "| `llgenie-planner` | `make loop`, `make openspec-new` | a plan |\n"
                "| `llgenie-analyst` | `make check-docs` | an issue |\n\n"
                "## Handoffs\n\nnothing\n", {})
    # When the gate reads it
    problems = findings(root)
    # Then the planner's claimed entry points are named as drift, the analyst's are not
    assert any(p["rule"] == "entry-point-drift" and "llgenie-planner" in p["subject"] for p in problems)
    assert not any(p["rule"] == "entry-point-drift" and "llgenie-analyst" in p["subject"] for p in problems)
    assert check(root) == 1


def test_syncing_the_table_rewrites_only_the_entry_point_column(tmp_path: Path) -> None:
    root = tree(tmp_path, ["llgenie-planner", "llgenie-analyst"],
                {"llgenie-planner": ["check-docs", "lint"], "llgenie-analyst": ["check-docs"]},
                "## The lanes\n\n"
                "| Lane | Entry point | Artifact it lands |\n"
                "|---|---|---|\n"
                "| `llgenie-planner` | `make loop` | a plan |\n"
                "| `llgenie-analyst` | `make check-docs` | an issue |\n\n"
                "## Handoffs\n\nnothing\n", {})
    assert sync_lane_table(root) == 0
    sop = (root / "docs" / "FLEET-SOP.md").read_text(encoding="utf-8")
    # The generated column is the derived set, in order, and the prose columns survive
    assert "| `llgenie-planner` | `make check-docs`, `make lint` | a plan |" in sop
    assert "| `llgenie-analyst` | `make check-docs` | an issue |" in sop
    assert findings(root) == []
    assert check(root) == 0


def test_render_collapses_more_than_four_entry_points() -> None:
    assert render_entry_points({"lint", "test-unit"}) == "`make lint`, `make test-unit`"
    many = {f"gate{i}" for i in range(9)}
    rendered = render_entry_points(many)
    assert rendered.endswith("(+5 more)")
    assert rendered.count("`make ") == 4
