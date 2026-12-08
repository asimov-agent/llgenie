#!/usr/bin/env python3
"""The fleet SOP gate proves itself both ways (issue #6212).

Given a fixture tree with a complete `docs/FLEET-SOP.md`, a manifest whose every lane has a row,
only real make targets cited, links that resolve, and reference documents that link the SOP.
When the gate runs on it, and on the same fixture with one part broken.
Then the clean fixture is green, each break is named by rule, and the report prints without failing.
"""
from __future__ import annotations

import json
from pathlib import Path

from scripts import ci_unit
from scripts import fleet_sop
from scripts import issue_bot_gates

TARGETS = {"lint", "check-docs", "check-fleet-roster", "check-architecture-census",
           "fleet-sop-report", "check-fleet-sop", "openspec-validate", "loop"}

GOOD_SOP = """# The fleet SOP

Measured 2026-12-06 against `a5cf9d606ba1e11093f1419504363fc6a897cbce`.

## The pipeline for one work item

Run `make openspec-validate` before the code, `make loop` before the push.

## The lanes

| Lane | Entry point | Artifact it lands | Never does | Reports to |
|---|---|---|---|---|
| `llgenie-alpha` | `make lint` | a lint report | merge | `llgenie-beta` |
| `llgenie-beta` | `make check-docs` | doc rows | merge | `llgenie-alpha` |

See also [`docs/ARCHITECTURE.md`](ARCHITECTURE.md).

## Handoffs

`make check-fleet-roster` proves the roster landed.

## Escalation

`do-not-merge` is the human hold.

## Where each rule is enforced

`make check-architecture-census`.

## Pacing

One lane at a time.
"""

PROFILES = ["llgenie-alpha", "llgenie-beta"]
ARCH = "See the procedure in [docs/FLEET-SOP.md](FLEET-SOP.md) and the census in docs/ARCHITECTURE.md.\n"
README = "| [`docs/FLEET-SOP.md`](docs/FLEET-SOP.md) | the procedure |\n"


def fixture(tmp_path: Path, sop: str = GOOD_SOP, profiles: list[str] = PROFILES) -> Path:
    (tmp_path / "docs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "agents").mkdir(parents=True, exist_ok=True)
    (tmp_path / "docs" / "FLEET-SOP.md").write_text(sop, encoding="utf-8")
    (tmp_path / "docs" / "ARCHITECTURE.md").write_text(ARCH, encoding="utf-8")
    (tmp_path / "README.md").write_text(README, encoding="utf-8")
    (tmp_path / "agents" / "manifest.json").write_text(
        json.dumps({"profiles": [{"name": name} for name in profiles]}), encoding="utf-8")
    return tmp_path


def rules(root: Path) -> set[str]:
    return {item["rule"] for item in fleet_sop.find_violations(root, targets=TARGETS)}


def subjects(root: Path) -> list[str]:
    return [item["subject"] for item in fleet_sop.find_violations(root, targets=TARGETS)]


def test_the_clean_fixture_is_green(tmp_path):
    root = fixture(tmp_path)
    assert fleet_sop.check(root, TARGETS) == 0
    assert rules(root) == set()


def test_a_missing_section_is_named(tmp_path):
    root = fixture(tmp_path, sop=GOOD_SOP.replace("## Handoffs", "## Escalation"))
    assert fleet_sop.check(root, TARGETS) == 1
    assert "Handoffs" in subjects(root)


def test_a_section_out_of_pipeline_order_is_named(tmp_path):
    root = fixture(tmp_path, sop=GOOD_SOP.replace("## The lanes", "## The lanes\n\n## Pacing\n\nx\n"))
    assert fleet_sop.check(root, TARGETS) == 1
    assert "order" in subjects(root)


def test_a_manifest_lane_with_no_row_is_named(tmp_path):
    root = fixture(tmp_path, profiles=PROFILES + ["llgenie-gamma"])
    assert fleet_sop.check(root, TARGETS) == 1
    assert "llgenie-gamma" in subjects(root)


def test_an_extra_lane_row_is_not_a_defect(tmp_path):
    # SUBSET semantics, the same shape check-fleet-roster uses (issue #3106): rosters grow.
    # A row for a lane the manifest does not declare is not a finding; a manifest lane with
    # no row is.
    root = fixture(tmp_path, sop=GOOD_SOP.replace("| `llgenie-beta` |",
                                                 "| `llgenie-gamma` |\n| `llgenie-beta` |"))
    assert fleet_sop.check(root, TARGETS) == 0
    assert "llgenie-gamma" in fleet_sop.lane_rows(GOOD_SOP.replace(
        "| `llgenie-beta` |", "| `llgenie-gamma` |\n| `llgenie-beta` |"))


def test_a_cited_target_the_makefile_does_not_define_is_named(tmp_path):
    root = fixture(tmp_path, sop=GOOD_SOP.replace("`make lint`", "`make not-a-real-target`"))
    assert fleet_sop.check(root, TARGETS) == 1
    assert "not-a-real-target" in subjects(root)


def test_a_link_to_a_missing_file_is_named(tmp_path):
    root = fixture(tmp_path, sop=GOOD_SOP.replace("(ARCHITECTURE.md)", "(GONE.md)"))
    assert fleet_sop.check(root, TARGETS) == 1
    assert "GONE.md" in subjects(root)


def test_a_reference_document_that_stops_linking_the_sop_is_named(tmp_path):
    root = fixture(tmp_path)
    (root / "README.md").write_text("no procedure link here\n", encoding="utf-8")
    assert fleet_sop.check(root, TARGETS) == 1
    assert "README.md" in subjects(root)


def test_the_report_prints_and_never_fails(tmp_path):
    root = fixture(tmp_path, sop=GOOD_SOP.replace("## Handoffs", "## Escalation"))
    text, count = fleet_sop.report(root)
    assert count >= 1
    assert "[fleet-sop]" in text
    assert fleet_sop.main(["report"]) == 0


def test_a_stamp_that_names_the_branch_is_still_a_measurement():
    # Given the fleet-document stamp convention (issue #6217), which names the branch
    # before the sha it was measured on — `origin/main`, `HEAD`, or a lane branch
    # When the SOP gate looks for the measured reference
    # Then the sha is read out of every spelling, and a line naming no sha still is an assertion
    #: The writer and the reader must agree: `MEASURE_RE` in fleet_docs_freshness.py accepts any
    #: backticked ref, so a reader restricted to `origin/main` reddened nine lanes at once (#6362).
    for line in ("Measured 2026-12-07 against `origin/main` `c800cc4586aa9fc923369b7848c7d637fcbdfa6b`.",
                 "Measured 2026-12-07 against `HEAD` `7095ba8152080aedb264117c501a9002e9e35bbb`.",
                 "Measured 2026-12-07 against `c800cc4586aa9fc923369b7848c7d637fcbdfa6b`."):
        assert fleet_sop.MEASURED_RE.search(line), line
    assert not fleet_sop.MEASURED_RE.search("Measured 2026-12-07 against `origin/main`.")
    assert not fleet_sop.MEASURED_RE.search("Measured 2026-12-07 against `HEAD`.")


def test_the_shipped_sop_matches_the_shipped_tree():
    assert fleet_sop.check() == 0


def test_the_lane_is_wired_to_targets_ci_runs():
    root = Path(__file__).resolve().parents[1]
    gates = (root / "mk" / "gates.mk").read_text(encoding="utf-8")
    for target in ("fleet-sop-report", "check-fleet-sop"):
        assert f"{target}: ##" in gates, f"{target} has no ## help line"
    assert ".PHONY: fleet-sop-report check-fleet-sop" in gates
    assert "make fleet-sop-report" in ci_unit.MAKE_SEQUENCE
    assert "make check-fleet-sop" in ci_unit.MAKE_SEQUENCE
    assert "check-fleet-sop" in issue_bot_gates.DEFERRED
    assert "fleet-sop-report" in issue_bot_gates.DEFERRED
