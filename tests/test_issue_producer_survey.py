"""The producer survey: measured cardinality, and the storm gate (issue #6549).

Given/When/Then per scenario, matching openspec/changes/issue-producer-batch/specs.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import issue_producer_survey as survey  # noqa: E402


def test_the_survey_records_every_producer_with_its_measured_shape():
    """Given  the producer list in scripts/issue_body.py
    When    the survey runs
    Then    every producer is recorded, with a shape of per-scan or per-class

    Measured on `origin/main`: three producers key their marker on a value that changes every scan
    (a sha, a `generated_utc`, a date stamp); the rest key on a class.
    """
    rows = survey.survey()

    assert len(rows) == len(survey.issue_body.PRODUCERS)
    assert {r["shape"] for r in rows} <= {"per-scan", "per-class"}
    per_scan = {r["producer"] for r in rows if r["shape"] == "per-scan"}
    assert {"scripts/registry_change_issue.py", "scripts/architecture_bot.py",
            "scripts/security_issues.py"} <= per_scan


def test_the_report_prints_and_never_fails(capsys):
    """Given  a repository whose producers include per-scan debt
    When    `report` runs
    Then    it exits 0 and names every producer"""
    rc = survey.report(ROOT)
    out = capsys.readouterr().out

    assert rc == 0
    assert "per-scan" in out
    assert len(out.splitlines()) >= len(survey.issue_body.PRODUCERS)


def test_a_new_per_scan_producer_that_does_not_use_the_umbrella_is_a_finding():
    """Given  a producer keyed on a per-scan value, not baselined and not using the umbrella
    When    findings runs over that row
    Then    it is reported as a storm"""
    row = {"producer": "scripts/new_leg.py", "function": "issue_body", "shape": "per-scan",
           "keys": ["<!-- new-leg: {run} -->"], "umbrella": False, "baselined": False,
           "follow_up": ""}
    found = survey.findings([row])
    assert found
    assert "files a new issue" in found[0]


def test_a_baselined_producer_that_has_moved_to_the_umbrella_is_reported_as_paid_off():
    """Given  a per-scan producer that now routes through issue_batch but is still in the baseline
    When    findings runs
    Then    the stale baseline entry is a finding - the debt count only falls"""
    row = {"producer": "scripts/registry_change_issue.py", "function": "render",
           "shape": "per-scan", "keys": ["<!-- x: {utc} -->"], "umbrella": True,
           "baselined": True, "follow_up": "#6549"}
    found = survey.findings([row])
    assert found and "still listed as debt" in found[0]


def test_the_baseline_file_exists_and_names_the_grandfathered_debt():
    """Then  the grandfathered debt is recorded with the issue that will pay it off"""
    known = survey.baseline()
    assert isinstance(known, dict)
    for producer, follow_up in known.items():
        assert follow_up.startswith("#") or follow_up.startswith("https://"), (
            f"{producer} baselined without a follow-up issue")


def test_registry_leg_uses_the_umbrella_helper():
    """Given  the registry leg
    When    the survey classifies it
    Then    it is credited with the umbrella, so its scan rows go to one issue"""
    assert survey.uses_umbrella("scripts/registry_change_issue.py")
