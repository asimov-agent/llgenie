"""The gate tiers that stop a lane reddening on a denominator it did not touch (issue #6575).

Given the `ci-unit` roster, then: every gate is classified, the PR lane's sequence is the lane's own
gates plus the ambient gates its diff touches, the main lane keeps the whole roster, and the guard
reddens on an unclassified gate, a stale ambient entry or a missing tier wiring.
"""
from __future__ import annotations

from scripts import ci_unit, gate_tiers


def test_every_gate_in_the_roster_is_classified():
    # Given the ci-unit roster
    gates = [gate_tiers.gate_name(e) for e in gate_tiers.roster()]
    # Then each gate is in exactly one tier and the guard is green on the committed tree
    unclassified = [g for g in gates if g not in gate_tiers.PR_LOCAL and g not in gate_tiers.AMBIENT]
    assert not unclassified, f"unclassified gates: {unclassified}"
    assert gate_tiers.findings() == []


def test_the_roster_is_bigger_than_the_pr_lane():
    # Given a lane that changes nothing but a test
    seq = gate_tiers.sequence("pr", changed={"tests/test_gate_tiers.py"})
    # Then the lane runs fewer gates than main, and the corpus denominators are not among them
    assert len(seq) < len(gate_tiers.roster())
    assert "make check-trend-list-matrix" not in seq
    assert "make check-wiki-graph" not in seq
    assert "make test-unit" in seq
    assert "make check-wiring" in seq


def test_the_main_lane_keeps_the_full_battery():
    # Given the main tier
    # Then it is byte-for-byte the whole roster, denominators included
    assert gate_tiers.sequence("main") == gate_tiers.roster()
    assert gate_tiers.sequence("all") == gate_tiers.roster()


def test_an_ambient_gate_runs_when_the_lane_touches_its_denominator():
    # Given a lane that edits the committed trend snapshot
    seq = gate_tiers.sequence("pr", changed={"tests/fixtures/trend-list-matrix.json"})
    # Then the trend gate is in the lane's battery
    assert "make check-trend-list-matrix" in seq


def test_scope_is_derived_from_the_gate_not_hand_written():
    # Given the trend-matrix gate
    scope = gate_tiers.scope_of("check-trend-list-matrix")
    # Then it names the committed snapshot it compares against, from its recipe
    assert any(p.startswith("data/") or p.startswith("tests/fixtures") for p in scope)


def test_an_unclassified_gate_is_a_finding(monkeypatch):
    # Given a roster gate nobody classified
    monkeypatch.setattr(gate_tiers, "PR_LOCAL", tuple(g for g in gate_tiers.PR_LOCAL if g != "check-wiring"))
    # Then the guard names it
    problems = gate_tiers.findings()
    assert any("UNCLASSIFIED: check-wiring" in p for p in problems)


def test_a_stale_ambient_entry_is_a_finding(monkeypatch):
    # Given an ambient entry for a gate that is no longer in the roster
    ambient = dict(gate_tiers.AMBIENT)
    ambient["check-a-gate-that-went-away"] = "gone"
    monkeypatch.setattr(gate_tiers, "AMBIENT", ambient)
    # Then the guard says so
    assert any("STALE: check-a-gate-that-went-away" in p for p in gate_tiers.findings())


def test_the_tier_is_wired_into_the_unit_lane():
    # Given the unit lane and the make target
    workflow = (gate_tiers.REPO / gate_tiers.WORKFLOW).read_text()
    # Then the lane passes the tier and the entry point honours it
    assert "GATE_TIER" in workflow
    assert "GATE_TIER" in gate_tiers.recipe_of("ci-unit")
    assert "--tier" in gate_tiers.recipe_of("ci-unit") or "GATE_TIER" in gate_tiers.recipe_of("ci-unit")
    assert gate_tiers.recipe_of("main-freshness")  # the ambient set has a target of its own


def test_ci_unit_selects_the_sequence_the_tier_selects(monkeypatch):
    # Given a tier selector that reports a two-gate lane
    def fake_run(argv, **kw):
        return type("Proc", (), {"returncode": 0, "stdout": "make test-unit\nmake check-wiring\n"})()

    monkeypatch.setattr(ci_unit.subprocess, "run", fake_run)
    # When the pr tier is asked for its sequence, and the main tier is asked for nothing special
    assert ci_unit.tier_sequence("pr") == ("make test-unit", "make check-wiring")
    assert ci_unit.tier_sequence("main") == ci_unit.MAKE_SEQUENCE


def test_the_pr_tier_is_a_strict_subset_of_the_roster():
    # Given a lane whose diff is a single test file
    seq = gate_tiers.sequence("pr", changed={"tests/test_gate_tiers.py"})
    # Then it is a strict subset of the roster, never a superset
    assert set(seq) < set(gate_tiers.roster())
    assert len(seq) >= len(gate_tiers.PR_LOCAL)
