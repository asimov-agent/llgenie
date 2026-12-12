"""Coverage / ownership gaps of issue #3319: no-fix advisories, aborted scan steps, orphaned findings.

Every test drives the REAL product code and the workflow file it enforces. The `gh` calls use a
real executable on PATH that records its argv and answers with fixture JSON — the decisions and the
text under test are the product's, not a mock of them. Each test is a negative control: it FAILS on
the pre-fix tree at fc04919b1 and PASSES only with #3319 implemented.
"""
from __future__ import annotations
import json
import os
import stat
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
from scripts import security_bot as sb  # noqa: E402
from scripts import security_issues as si  # noqa: E402
from scripts import issue_batch  # noqa: E402  (issue #6549: the rollup rows are umbrella rows)

POLICY = {"fail_on": ["critical", "high"], "pr_fail_on": [],
          "enforce_events": ["schedule", "workflow_dispatch"],
          "require_fix": True, "issue_severities": ["critical", "high"]}
IMAGE = "ghcr.io/asimov-agent/llgenie/agent:latest@sha256:" + "ab" * 32
NOFIX = {"Results": [{"Vulnerabilities": [
    {"VulnerabilityID": "CVE-2025-52881", "PkgName": "runc", "InstalledVersion": "1.1.0",
     "Severity": "HIGH"},
    {"VulnerabilityID": "CVE-2026-105437", "PkgName": "git", "InstalledVersion": "2.40",
     "Severity": "HIGH"},
    {"VulnerabilityID": "CVE-1", "PkgName": "numpy", "InstalledVersion": "1.0",
     "FixedVersion": "1.1", "Severity": "HIGH"},
]}]}


def _reports(tmp_path: Path) -> Path:
    d = tmp_path / "reports"
    d.mkdir()
    (d / "image-agent.trivy.json").write_text(json.dumps(NOFIX), encoding="utf-8")
    (d / "image-agent.meta.json").write_text(json.dumps({"ref": IMAGE}), encoding="utf-8")
    return d


def _gh_stub(tmp_path: Path, monkeypatch, search: dict, comments: list[dict]) -> Path:
    """A real gh: search/issues + comments reads, issue comment writes, all argv logged."""
    stub = tmp_path / "gh"
    log = tmp_path / "gh-calls.log"
    search_file = tmp_path / "search.json"
    comments_file = tmp_path / "comments.json"
    search_file.write_text(json.dumps(search), encoding="utf-8")
    comments_file.write_text(json.dumps(comments), encoding="utf-8")
    stub.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        "open(os.environ['GH_LOG'], 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
        "if 'search/issues' in ' '.join(sys.argv):\n"
        "    print(json.dumps(json.load(open(os.environ['GH_SEARCH']))))\n"
        "elif any('/comments' in a for a in sys.argv) and '-X' not in sys.argv:\n"
        "    print(json.dumps(json.load(open(os.environ['GH_COMMENTS']))))\n"
        "else:\n"
        "    print('ok')\n", encoding="utf-8")
    stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    monkeypatch.setenv("GH_LOG", str(log))
    monkeypatch.setenv("GH_SEARCH", str(search_file))
    monkeypatch.setenv("GH_COMMENTS", str(comments_file))
    return log


def test_no_fix_high_advisories_are_tracked_but_never_auto_fixable(tmp_path):
    """#3319 AC1: a no-fix HIGH advisory gets a non-gating tracker presence, not silence."""

    # Given a published-image report with two no-fix HIGH advisories and one fixable HIGH
    reports = _reports(tmp_path)

    # When  the tracker's finding selection runs under the unchanged require_fix=true policy
    findings = si.issue_findings(reports, POLICY)
    nofix = [f for f in findings if f.advisory.startswith("CVE-2025") or f.advisory.startswith("CVE-2026")]

    # Then  both no-fix advisories are present, tagged no-fix-available, never auto-fixable
    assert {f.advisory for f in nofix} == {"CVE-2025-52881", "CVE-2026-105437"}
    for finding in nofix:
        assert si.NOFIX_LABEL in finding.labels, finding.labels
        assert "auto-fixable" not in finding.labels, finding.labels
        assert finding.image == IMAGE
    assert "auto-fixable" in next(f for f in findings if f.advisory == "CVE-1").labels


def test_no_fix_rollup_names_every_advisory_and_its_owning_file(tmp_path):
    """#3319 AC1: the backfill rollup lists every no-fix advisory with the file that owns it."""

    # Given the same image report and a named run/sha
    findings = si.nofix_findings(_reports(tmp_path), POLICY)

    # When  the rollup body is rendered
    body = si.rollup_body(findings, "https://github.com/o/r/actions/runs/46265048503",
                          "a708c909c6fb4546dd028b6fc319fcb6a1a71d6e")

    # Then  every no-fix advisory is counted, the image and its owner file are named, and the
    #       fixed-version advisory is absent (bump floors stay fixed-version-only)
    assert si.ROLLUP_CLASS_MARKER in body
    assert si.ROLLUP_MARKER.format(sha="a708c909c6fb4546dd028b6fc319fcb6a1a71d6e") in issue_batch.row_line(si.scan_row(findings, "a708c909c6fb4546dd028b6fc319fcb6a1a71d6e"))
    assert "2 no-fix" in body
    assert "CVE-2025-52881" in body and "CVE-2026-105437" in body
    assert "CVE-1" not in body
    assert IMAGE in body
    assert "containers/agent/Dockerfile" in body
    assert "46265048503" in body


def test_a_no_fix_issue_loses_a_stale_auto_fixable_label(tmp_path, monkeypatch):
    """#3319 AC3: a finding the bot cannot fix must never keep the label that promises a fix."""
    from importlib.util import spec_from_file_location, module_from_spec

    # Given gh's label endpoint with an issue that already carries auto-fixable (#724 shape)
    mod_path = REPO / "tests" / "test_security_issues.py"
    spec = spec_from_file_location("_si_fixture", mod_path)
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod._gh_stub(tmp_path, monkeypatch)
    monkeypatch.setenv("GH_STUB_LABELS", "security,vulnerability,severity:high,component:container,auto-fixable")
    state = tmp_path / "gh-label-state.json"
    state.write_text(json.dumps({"9": ["security", "vulnerability", "severity:high",
                                       "component:container", "auto-fixable"]}), encoding="utf-8")

    # When  the issuer reconciles a no-fix finding's labels
    si.set_labels("o/r", 9, ["security", "vulnerability", "severity:high",
                             "component:container", si.NOFIX_LABEL])

    # Then  auto-fixable is gone and the no-fix label is present on the read-back
    have = json.loads(state.read_text(encoding="utf-8"))["9"]
    assert "auto-fixable" not in have, have
    assert si.NOFIX_LABEL in have, have


def test_bot_skips_an_uneditable_container_finding_at_the_head(tmp_path, monkeypatch, capsys):
    """#3319 AC3: the oldest eligible issue must not be an uneditable container finding."""
    from importlib.util import spec_from_file_location, module_from_spec

    # Given an older container issue and a newer editable python issue, both auto-fixable
    mod_path = REPO / "tests" / "test_security_bot.py"
    spec = spec_from_file_location("_sb_fixture", mod_path)
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    issues = [
        {"number": 3189, "body": mod.BODY_OK, "createdAt": "2026-11-29T01:00:00Z",
         "labels": [{"name": "security"}, {"name": "vulnerability"}, {"name": "auto-fixable"},
                    {"name": "component:container"}]},
        {"number": 2829, "body": mod.BODY_OK.replace("numpy", "urllib3"),
         "createdAt": "2026-11-16T01:49:35Z",
         "labels": [{"name": "security"}, {"name": "vulnerability"}, {"name": "auto-fixable"},
                    {"name": "component:python"}]},
    ]
    log = mod._gh_stub(tmp_path, monkeypatch, json.dumps(issues))

    # When  the bot picks the next issue
    picked = sb.select("o/r")
    out = capsys.readouterr().out

    # Then  it takes the editable one, not the container one it cannot place
    assert picked is not None and picked["number"] == 2829, picked
    assert "3189" in out, "the skipped container finding must be named in the pick output"


def _scan_steps() -> list[dict]:
    wf = yaml.safe_load((REPO / ".github" / "workflows" / "security-scan.yml").read_text(encoding="utf-8"))
    return list(wf["jobs"]["scan"]["steps"])


def test_an_aborted_image_scan_defers_the_red_and_names_the_cause():
    """#3319 AC2: an images-step failure still reaches coverage+verdict, and LAST names the cause."""

    # Given the real daily workflow
    steps = _scan_steps()
    images = [s for s in steps if str(s.get("run") or "").strip() == "make security-scan-images"]

    # When  the image step fails
    # Then  it is captured, not an early job exit
    assert len(images) == 1
    assert images[0].get("id") == "images", "the step outcome must be capturable"
    assert images[0].get("continue-on-error") is True, (
        "a failing image scan must not skip coverage, verdict and the LAST step")

    # And   the LAST step runs on that failure, names both causes and the run/job id
    last = steps[-1]
    assert "steps.images.outcome == 'failure'" in str(last.get("if") or "")
    run = str(last.get("run") or "")
    assert "::error::scan-step-failed:" in run
    assert "finding-red" in run
    assert "${{ github.run_id }}" in run and "${{ github.job }}" in run
    assert "exit 1" in run

    # And   simulating that failure still reaches every reporting step: LAST is the sole red
    from importlib.util import module_from_spec, spec_from_file_location

    spec = spec_from_file_location("_gate_fixture", REPO / "tests" / "test_security_scan_admission_gate.py")
    assert spec is not None and spec.loader is not None
    gate = module_from_spec(spec)
    spec.loader.exec_module(gate)
    reached, red = gate._simulate(steps, gate._outcomes(images="failure"))
    for needle in gate._reporting_steps():
        assert any(needle in name for name in reached), (
            f"an aborted image scan skipped {needle!r}: {reached}")
    assert red == last.get("name"), f"the sole red must be LAST, got {red!r}"


def test_ownership_observation_lists_orphans_and_claims_them(tmp_path, monkeypatch):
    """#3319 AC4: zero-comment/PR/milestone HIGH findings are observed and claimed with a vehicle."""

    # Given three OPEN severity:high findings, two of them orphaned
    search = {"total_count": 3, "items": [
        {"number": 2829, "title": "CVE-2026-97031/stdlib", "comments": 0,
         "milestone": None, "pull_request": None},
        {"number": 3189, "title": "CVE-2025-31133/runc", "comments": 0,
         "milestone": None, "pull_request": None},
        {"number": 2836, "title": "closed umbrella", "comments": 2,
         "milestone": {"title": "v1"}, "pull_request": None},
    ]}
    comments = [{"body": "No earlier claim"}]
    log = _gh_stub(tmp_path, monkeypatch, search, comments)

    # When  the observation runs in claim mode with a named republish vehicle
    found, claimed = si.ownership(
        "o/r", vehicle="https://github.com/o/r/issues/3333",
        sha="fc04919b1a871115fed5d74dfab367609c4a5d37", dry=False)

    # Then  only the two orphans are claimed, each with the vehicle and a stable marker
    assert [f["number"] for f in found] == [2829, 3189], found
    assert claimed == 2
    calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line]
    comment_calls = [c for c in calls if c[:2] == ["issue", "comment"]]
    claimed_numbers = {int(c[2]) for c in comment_calls}
    assert claimed_numbers == {2829, 3189}, claimed_numbers
    assert "<!-- security-ownership-claim:" in json.dumps(comment_calls) and "3333" in json.dumps(comment_calls)
