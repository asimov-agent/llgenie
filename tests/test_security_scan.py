"""The scan pipeline (issue #715): one invocation seam, one policy, pinned scanner images.

Every rule is proven on a fixture, then the real tree is asserted sane: the policy decides what
fails (full vs pull-request mode), a finding without a fix never blocks, a report that cannot be
parsed is never a pass, and the workflow references the scanner images from `digests.json` rather
than a tag. No Docker and no network: the scanners themselves are exercised by the
`security-scan` CI job (`make security-scan-all`).

NO-SKIP POLICY: a missing prerequisite is a LOUD FAILURE, never a skip.
"""
from __future__ import annotations

import json
import datetime
import hashlib
import os
import re
import stat
import sys
import time

import pytest

from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
from scripts import security_scan as ss

TRIVY_OK = {"Results": [{"Vulnerabilities": [
    {"VulnerabilityID": "CVE-1", "PkgName": "numpy", "InstalledVersion": "1.0",
     "FixedVersion": "1.1", "Severity": "CRITICAL"},
]}]}
TRIVY_NO_FIX = {"Results": [{"Vulnerabilities": [
    {"VulnerabilityID": "CVE-2", "PkgName": "gguf", "InstalledVersion": "0.1",
     "FixedVersion": "", "Severity": "CRITICAL"},
]}]}
TRIVY_HIGH = {"Results": [{"Vulnerabilities": [
    {"VulnerabilityID": "CVE-3", "PkgName": "numpy", "InstalledVersion": "1.0",
     "FixedVersion": "1.2", "Severity": "HIGH"},
]}]}
# A committed credential (issue #1283): trivy's `secret` scanner writes a `Secrets` array under the
# result, carrying a RuleID, a Severity and a redacted Match — no package and no fixed version.
TRIVY_SECRET = {"Results": [{"Target": "tools/api_key.py", "Secrets": [
    {"RuleID": "github-pat", "Category": "GitHub", "Severity": "CRITICAL",
     "Title": "GitHub Personal Access Token", "Match": "ghp_****************************"},
]}]}
TRIVY_SECRET_MEDIUM = {"Results": [{"Target": "tools/timeout.py", "Secrets": [
    {"RuleID": "generic-api-key", "Category": "Generic", "Severity": "MEDIUM",
     "Match": "sk-*******************************"},
]}]}
# An IaC misconfiguration (issue #2234): trivy's `misconfig` scanner writes a `Misconfigurations`
# array under a result whose `Class` is `config` (the vuln/secret results carry `Class`
# `os-pkgs`/`lang-pkgs`/absent). The shape is the real JSON the pinned trivy image emits for a
# planted bad Dockerfile (a missing non-root `USER` → `DS-0002`), measured 2026-11-08: ID, Title,
# Severity, Message — no package version and no fixed version.
TRIVY_MISCONFIG = {"Results": [{
    "Target": "containers/example/Dockerfile", "Class": "config", "Type": "dockerfile",
    "Misconfigurations": [{
        "ID": "DS-0002", "Title": "Image user should not be 'root'", "Severity": "HIGH",
        "Message": "Specify at least 1 USER command in Dockerfile with non-root user as argument",
        "Namespace": "builtin.dockerfile.DS002", "Query": "data.builtin.dockerfile.DS002.deny",
        "PrimaryURL": "https://avd.aquasec.com/misconfig/ds-0002", "Status": "FAIL",
    }],
}]}
TRIVY_MISCONFIG_MEDIUM = {"Results": [{
    "Target": ".github/workflows/deploy.yml", "Class": "config", "Type": "github actions",
    "Misconfigurations": [{
        "ID": "AVD-EXAMPLE-1", "Title": "workflow drift", "Severity": "MEDIUM",
        "Message": "a workflow gift", "Status": "FAIL",
    }],
}]}
GRYPE_ONE = {"matches": [{
    "vulnerability": {"id": "GHSA-1", "severity": "Critical"},
    "artifact": {"name": "openssl", "version": "3.0"},
    "fix": {"versions": ["3.1"]},
}]}
# A Semgrep SAST block (issue #1554): the real `semgrep.json` shape a committed-pack run writes — one
# result per fired rule, each with a check_id, a path, a start line and the matched region in
# `extra.lines`, and a rule severity of ERROR/WARNING/INFO (NOT the policy's critical/high/…).
SEMGREP_ONE = {"results": [{
    "check_id": "python.sqlalchemy.security.sqlalchemy-execute-raw-query",
    "path": "app.sql.py", "start": {"line": 5, "col": 12},
    "extra": {"severity": "ERROR", "lines": "    engine.execute(text(query))"},
}]}
SEMGREP_WARNING = {"results": [{
    "check_id": "python.lang.security.audit.formatted-sql-query",
    "path": "app.sql.py", "start": {"line": 8, "col": 12},
    "extra": {"severity": "WARNING", "lines": "    cursor.execute(f\"SELECT * FROM t WHERE a = {x}\")"},
}]}

POLICY = {"fail_on": ["critical", "high"], "pr_fail_on": ["critical"],
          "require_fix": True, "issue_severities": ["critical", "high"]}


def _reports(tmp_path: Path, **files) -> Path:
    d = tmp_path / "reports"
    d.mkdir(parents=True, exist_ok=True)
    for name, payload in files.items():
        (d / f"{name}.json").write_text(json.dumps(payload), encoding="utf-8")
    return d


def test_trivy_findings_are_normalised():
    """A trivy report becomes one shape with id, package, current, fixed and severity."""

    # Given a trivy report with one CRITICAL that has a fix
    # When  it is normalised
    items = ss._trivy_findings(TRIVY_OK)

    # Then  every field a remediation needs is present
    assert items == [{"id": "CVE-1", "package": "numpy", "current": "1.0",
                      "fixed": "1.1", "severity": "critical", "source": "trivy"}]


def test_trivy_secret_findings_are_normalised():
    """A committed credential (a trivy `secret`-class match) is a first-class finding (issue #1283)."""

    # Given a trivy report with one CRITICAL committed secret against a file
    # When  it is normalised
    items = ss._trivy_secret_findings(TRIVY_SECRET)

    # Then  the finding names the file (not a package), has no fixed version, and carries the
    #       distinct `trivy-secret` source so the issue path labels it `component:code`
    assert items == [{"id": "github-pat", "package": "tools/api_key.py", "current": "ghp_****************************",
                      "fixed": "", "severity": "critical", "source": "trivy-secret"}]


def test_a_committed_secret_flows_through_findings(tmp_path, monkeypatch):
    """The dedicated secret classifier is read by the same `findings()` gate as the scanners."""

    # Given a trivy report that also carries a committed secret
    report = {"Results": [
        {"Target": "tools/requirements.txt", "Vulnerabilities": [
            {"VulnerabilityID": "CVE-1", "PkgName": "numpy", "InstalledVersion": "1.0",
             "FixedVersion": "1.1", "Severity": "CRITICAL"}]},
        {"Target": "tools/api_key.py", "Secrets": [
            {"RuleID": "github-pat", "Severity": "CRITICAL", "Match": "ghp_x"}]},
    ]}
    monkeypatch.setattr(ss, "REPORTS", _reports(tmp_path, trivy=report))

    # When  findings are read
    items = ss.findings()

    # Then  both the advisory and the committed secret are present, in the fixed finding shape
    assert any(i["source"] == "trivy" and i["id"] == "CVE-1" for i in items)
    assert any(i["source"] == "trivy-secret" and i["id"] == "github-pat" for i in items)


def test_a_critical_committed_secret_blocks_even_with_require_fix(tmp_path, monkeypatch):
    """A committed credential has no 'fixed version' to wait for — `require_fix` must not the
    daily gate ignore it: removal is the remediation, so it blocks at `fail_on` (issue #1283)."""

    # Given a CRITICAL committed secret in the report (no package, no fixed version)
    items = ss._trivy_secret_findings(TRIVY_SECRET)

    # When  the FULL (gating) policy is applied with require_fix on (the shipped default)
    bad = ss.blocking(items, POLICY, "full")

    # Then  it blocks — a committed secret is always actionable (remove and rotate, never wait)
    assert [i["id"] for i in bad] == ["github-pat"]
    assert ss.blocking(items, dict(POLICY, require_fix=True), "full") != []


def test_a_medium_committed_secret_is_recorded_never_blocking():
    """`fail_on` still gates a committed secret: MEDIUM is recorded, never a red (issue #1283)."""

    # Given a MEDIUM committed secret
    items = ss._trivy_secret_findings(TRIVY_SECRET_MEDIUM)

    # When  the full policy is applied
    bad = ss.blocking(items, POLICY, "full")

    # Then  it is not blocking (only critical/high gate), and the report-only PR mode is empty too
    assert bad == []
    assert ss.blocking(items, POLICY, "pr") == []


def test_semgrep_findings_are_normalised():
    """A Semgrep result becomes one finding with the policy's severity vocabulary (issue #1554)."""

    # Given a Semgrep report with one ERROR and one WARNING result
    # When  it is normalised
    items = ss._semgrep_findings(SEMGREP_ONE) + ss._semgrep_findings(SEMGREP_WARNING)

    # Then  the ERROR maps to `high` (in `fail_on`), the WARNING to `medium`, both carry the SAST
    #       source, name the file path:line and hold the matched region with no fixed version
    error, warning = items[0], items[1]
    assert error == {"id": "python.sqlalchemy.security.sqlalchemy-execute-raw-query",
                     "package": "app.sql.py:5", "current": "    engine.execute(text(query))",
                     "fixed": "", "severity": "high", "source": "semgrep"}
    assert warning["severity"] == "medium"
    assert warning["package"] == "app.sql.py:8"
    assert {i["source"] for i in items} == {ss.SEMGREP_SOURCE}


def test_a_semgrep_finding_flows_through_findings(tmp_path, monkeypatch):
    """The SAST report is read by the same `findings()` gate as the CVE scanners (issue #1554)."""

    # Given a reports dir with one advisory and one ERROR-severity semgrep finding
    report = {"results": [SEMGREP_ONE["results"][0]]}
    monkeypatch.setattr(ss, "REPORTS", _reports(tmp_path, trivy=TRIVY_OK,
                                                **{"semgrep": report}))

    # When  findings are read
    items = ss.findings()

    # Then  both the advisory and the SAST finding are present, in the fixed finding shape
    assert any(i["source"] == "trivy" and i["id"] == "CVE-1" for i in items)
    assert any(i["source"] == "semgrep"
               and i["id"] == "python.sqlalchemy.security.sqlalchemy-execute-raw-query"
               for i in items)


def test_an_error_semgrep_finding_blocks_even_with_require_fix():
    """A SAST finding has no 'fixed version' to wait for — `require_fix` must not let the daily gate
    ignore it: editing the matched code is the remediation, so an ERROR blocks at `fail_on`
    (issue #1554)."""

    # Given an ERROR-severity semgrep finding at the gated severity (mapped to `high`)
    items = ss._semgrep_findings(SEMGREP_ONE)

    # When  the FULL (gating) policy is applied with require_fix on (the shipped default)
    bad = ss.blocking(items, POLICY, "full")

    # Then  it blocks — editing the code is always actionable, never "await a patched version"
    assert [i["id"] for i in bad] == ["python.sqlalchemy.security.sqlalchemy-execute-raw-query"]
    assert ss.blocking(items, dict(POLICY, require_fix=True), "full") != []


def test_a_semgrep_warning_is_recorded_never_blocking():
    """`fail_on` still gates a SAST finding: WARNING (→ medium) is recorded, never a red (#1554)."""

    # Given a WARNING-severity semgrep finding (a likely-but-not-definite pattern)
    items = ss._semgrep_findings(SEMGREP_WARNING)

    # When  the full policy is applied
    bad = ss.blocking(items, POLICY, "full")

    # Then  it is not blocking (only critical/high gate), and the report-only PR mode is empty too
    assert bad == []
    assert ss.blocking(items, POLICY, "pr") == []


def test_trivy_runs_all_three_scanners(tmp_path, monkeypatch):
    """The daily scan asks the SAME pinned trivy image for its `secret` and `misconfig` rulesets
    too (issues #1283, #2234)."""

    # Given a docker stub that records its argv
    log = _docker_stub(tmp_path, monkeypatch, pull_ok=True, inspect_ok=True)

    # When  a trivy scan is launched
    ss.scan("trivy")

    # Then  both runs carry `--scanners vuln,secret,misconfig` — a committed secret and an IaC
    #       misconfiguration are in scope, always
    runs = [json.loads(l) for l in log.read_text().splitlines() if json.loads(l)[0] == "run"]
    assert len(runs) == 2  # JSON verdict + SARIF
    for argv in runs:
        scanners = argv[argv.index("--scanners") + 1]
        assert set(scanners.split(",")) == {"vuln", "secret", "misconfig"}, scanners
        for req in ("vuln", "secret", "misconfig"):
            assert req in scanners


def test_trivy_misconfig_findings_are_normalised():
    """An IaC misconfiguration (a trivy `misconfig`-class match) is a first-class finding (issue
    #2234)."""

    # Given a trivy report with one HIGH misconfiguration against a Dockerfile
    # When  it is normalised
    items = ss._trivy_misconfig_findings(TRIVY_MISCONFIG)

    # Then  it is one finding with the misconfig source, no package or fixed version — its fix is
    #       editing the matched IaC, so the issue path labels it `component:code`
    assert items == [{
        "id": "DS-0002", "package": "containers/example/Dockerfile",
        "current": "Specify at least 1 USER command in Dockerfile with non-root user as argument",
        "fixed": "", "severity": "high", "source": ss.MISCONFIG_SOURCE}]


def test_a_misconfig_flows_through_findings(tmp_path, monkeypatch):
    """The dedicated misconfig classifier is read by the same `findings()` gate as the scanners."""

    # Given a trivy report that also carries an IaC misconfiguration and a vuln advisory
    report = {"Results": [
        {"Class": "os-pkgs", "Vulnerabilities": [
            {"VulnerabilityID": "CVE-1", "PkgName": "numpy", "InstalledVersion": "1.0",
             "FixedVersion": "1.1", "Severity": "CRITICAL"}]},
        {"Target": "containers/example/Dockerfile", "Class": "config", "Type": "dockerfile",
         "Misconfigurations": TRIVY_MISCONFIG["Results"][0]["Misconfigurations"]},
    ]}
    monkeypatch.setattr(ss, "REPORTS", _reports(tmp_path, trivy=report))

    # When  every finding is read
    items = ss.findings()

    # Then  both the advisory and the IaC misconfiguration are present, in the fixed finding shape
    assert any(i["source"] == "trivy" and i["id"] == "CVE-1" for i in items)
    assert any(i["source"] == ss.MISCONFIG_SOURCE and i["id"] == "DS-0002" for i in items)


def test_a_critical_misconfig_blocks_even_with_require_fix(tmp_path, monkeypatch):
    """A HIGH IaC misconfiguration blocks — a misconfig is always actionable (edit the IaC, never
    wait for a patched version), so `require_fix` must not suppress it (issue #2234)."""

    # Given a HIGH misconfiguration in the report (no package, no fixed version)
    items = ss._trivy_misconfig_findings(TRIVY_MISCONFIG)

    # When  the full policy is applied
    bad = ss.blocking(items, POLICY, "full")

    # Then  it blocks even with `require_fix` on — a misconfiguration's fix is editing the file
    assert [i["id"] for i in bad] == ["DS-0002"]
    assert ss.blocking(items, dict(POLICY, require_fix=True), "full") != []


def test_a_medium_misconfig_is_recorded_never_blocking():
    """`fail_on` still gates an IaC misconfiguration: MEDIUM is recorded, never a red (issue
    #2234)."""

    # Given a MEDIUM misconfiguration
    items = ss._trivy_misconfig_findings(TRIVY_MISCONFIG_MEDIUM)

    # When  the full policy is applied
    bad = ss.blocking(items, POLICY, "full")

    # Then  it is not blocking (only critical/high gate), and the report-only PR mode is empty too
    assert bad == []
    assert ss.blocking(items, POLICY, "pr") == []


def test_grype_findings_are_normalised():
    """A grype match carries its fixed versions in `fix.versions`, not one string."""

    # Given a grype report
    # When  it is normalised
    items = ss._grype_findings(GRYPE_ONE)

    # Then  the fixed version is joined from the list
    assert items[0]["fixed"] == "3.1"
    assert items[0]["severity"] == "critical"


def test_full_mode_fails_on_a_high_with_a_fix(tmp_path, monkeypatch):
    """The scheduled/manual policy is critical+high with a fix available."""

    # Given a report with a HIGH that has a fix
    items = ss._trivy_findings(TRIVY_HIGH)

    # When  the full policy is applied
    bad = ss.blocking(items, POLICY, "full")

    # Then  it blocks
    assert [i["id"] for i in bad] == ["CVE-3"]


def test_pr_mode_only_fails_on_critical(tmp_path, monkeypatch):
    """A pre-existing High must not red every PR; the daily run still enforces it."""

    # Given a HIGH with a fix
    items = ss._trivy_findings(TRIVY_HIGH)

    # When  a pull-request policy that names critical only is applied
    bad = ss.blocking(items, POLICY, "pr")

    # Then  it does not block, and the full mode still does
    assert bad == []
    assert ss.blocking(items, POLICY, "full") != []


def test_the_shipped_pr_policy_is_report_only(tmp_path, monkeypatch):
    """The shipped policy does not gate a report-only run at all — it reports and files."""

    # Given this repository's policy
    pol = ss.policy()

    # Then  a report-only run is report-only, and a blocking critical still fails the full mode
    assert pol["pr_fail_on"] == []
    assert ss.blocking(ss._trivy_findings(TRIVY_OK), pol, "pr") == []
    assert ss.blocking(ss._trivy_findings(TRIVY_OK), pol, "full") != []


def test_an_event_outside_enforce_events_is_report_only(tmp_path, monkeypatch):
    """A push or a PR may never gate: the reports that failed run 40525155122 exit 0."""

    # Given the reports that failed run 40525155122 (one critical, two highs, all with a fix)
    items = ss._trivy_findings({"Results": [{"Vulnerabilities": [
        {"VulnerabilityID": "GHSA-6q48-6c7w-9gw2", "PkgName": "certifi",
         "InstalledVersion": "2026.7.22", "FixedVersion": "2026.10.18", "Severity": "CRITICAL"},
        {"VulnerabilityID": "CVE-2026-112940", "PkgName": "filelock",
         "InstalledVersion": "3.32.5", "FixedVersion": "4.2.1", "Severity": "HIGH"},
        {"VulnerabilityID": "CVE-2026-97687", "PkgName": "urllib3",
         "InstalledVersion": "2.7.0", "FixedVersion": "2.8.0", "Severity": "HIGH"},
    ]}]})
    pol = ss.policy()
    d = _reports(tmp_path, trivy={"Results": [{"Vulnerabilities": [
        {"VulnerabilityID": "GHSA-6q48-6c7w-9gw2", "PkgName": "certifi",
         "InstalledVersion": "2026.7.22", "FixedVersion": "2026.10.18", "Severity": "CRITICAL"},
        {"VulnerabilityID": "CVE-2026-112940", "PkgName": "filelock",
         "InstalledVersion": "3.32.5", "FixedVersion": "4.2.1", "Severity": "HIGH"},
        {"VulnerabilityID": "CVE-2026-97687", "PkgName": "urllib3",
         "InstalledVersion": "2.7.0", "FixedVersion": "2.8.0", "Severity": "HIGH"},
    ]}]})
    monkeypatch.setattr(ss, "REPORTS", d)

    # When  the verdict runs for a push and for a pull request
    # Then  both are report-only and exit 0, while the mode resolver still says they may not gate
    assert ss.verdict("", "push") == 0
    assert ss.verdict("", "pull_request") == 0
    assert ss.mode_for("push", pol) == "pr"
    assert items and len(items) == 3


def test_the_scheduled_run_still_gates(tmp_path, monkeypatch):
    """The daily run is where a fixable critical DOES fail — that is the gate."""

    # Given a report with a critical that has a fix
    monkeypatch.setattr(ss, "REPORTS", _reports(tmp_path, trivy=TRIVY_OK))

    # When  the verdict runs for the schedule
    # Then  it exits 1 under the shipped policy
    assert ss.mode_for("schedule") == "full"
    assert ss.verdict("", "schedule") == 1


def test_check_refuses_a_policy_that_gates_a_push(tmp_path, monkeypatch):
    """`enforce_events` may never name an event that carries main CI (#738)."""

    # Given a policy that would gate a push
    bad = {"fail_on": ["critical"], "pr_fail_on": [], "issue_severities": ["critical"],
           "enforce_events": ["push"]}
    path = tmp_path / "security-policy.json"
    path.write_text(ss.json.dumps(bad), encoding="utf-8")
    monkeypatch.setattr(ss, "POLICY", path)

    # When  the gate runs
    # Then  it fails
    assert ss.check() == 1


def test_check_refuses_an_empty_or_unknown_enforce_events(tmp_path, monkeypatch):
    """An empty list can never gate; an unknown event is a typo; a known-but-unadmitted event reds."""

    # Given an empty list, an unknown event, and a known event that is not admitted
    for enforce in ([], ["scheduel"], ["schedule", "issues"]):
        bad = {"fail_on": ["critical"], "pr_fail_on": [], "issue_severities": ["critical"],
               "enforce_events": enforce}
        path = tmp_path / f"policy-{len(enforce)}-{'-'.join(enforce) if enforce else 'none'}.json"
        path.write_text(ss.json.dumps(bad), encoding="utf-8")
        monkeypatch.setattr(ss, "POLICY", path)

        # When  the gate runs
        # Then  it fails: a policy that cannot gate, a typo, and a non-admitted event (#738)
        assert ss.check() == 1, enforce


def test_the_scan_is_never_a_pr_or_push_check(tmp_path, monkeypatch):
    """A trigger the scan must never carry is refused by the gate that reads the workflow."""

    # Given a workflow with a `push:` and a `pull_request:` trigger
    workflow = tmp_path / "security-scan.yml"
    workflow.write_text("name: x\non:\n  push:\n    branches: [\"main\"]\n"
                        "  pull_request:\n    branches: [\"main\"]\n  schedule:\n"
                        "    - cron: \"5 4 * * *\"\n", encoding="utf-8")
    monkeypatch.setattr(ss, "WORKFLOW", workflow)

    # When  the gate runs
    # Then  it fails, and the triggers it read are the ones it complains about
    assert ss.triggers(workflow.read_text()) == {"push", "pull_request", "schedule"}
    assert ss.check() == 1


@pytest.mark.parametrize("event", (
    "pull_request_target", "pull_request_review", "merge_group", "workflow_run", "issue_comment",
))
def test_a_new_gating_trigger_is_refused_fail_closed(tmp_path, monkeypatch, capsys, event):
    """A newly wired gating event reds the gate; the old two-name deny list let it through (#3441)."""

    # Given the real workflow with one non-admitted event injected into its `on:` block
    text = (REPO / ".github/workflows/security-scan.yml").read_text(encoding="utf-8")
    assert event not in ss.triggers(text)
    path = tmp_path / f"security-scan-{event}.yml"
    path.write_text(text.replace("on:\n", f"on:\n  {event}:\n", 1), encoding="utf-8")
    monkeypatch.setattr(ss, "WORKFLOW", path)

    # When  the gate reads that workflow
    rc = ss.check()
    out = capsys.readouterr().out

    # Then  it fails fail-closed, naming the injected event and the own-pipeline rule
    assert rc == 1
    assert event in ss.triggers(path.read_text(encoding="utf-8"))
    assert f"`{event}:` trigger must not exist" in out
    assert "issue #738" in out
    assert "OK:" not in out


def test_the_real_workflow_stays_inside_the_admitted_trigger_set(tmp_path, monkeypatch, capsys):
    """Green baseline: admitted triggers pass; the OK line certifies no rejected trigger."""

    # Given an unmodified copy of the real workflow
    text = (REPO / ".github/workflows/security-scan.yml").read_text(encoding="utf-8")
    path = tmp_path / "security-scan.yml"
    path.write_text(text, encoding="utf-8")
    monkeypatch.setattr(ss, "WORKFLOW", path)

    # When  the gate reads it
    rc = ss.check()
    out = capsys.readouterr().out

    # Then  it passes, the triggers are a SUBSET of the admitted set (#3441),
    # And   the success line no longer names the read triggers as expected
    assert rc == 0
    assert ss.triggers(text) <= ss.ADMISSIBLE_TRIGGERS
    assert "the workflow triggers only on" not in out
    assert "admitted events" in out


def test_the_scanner_runs_as_the_invoking_user(tmp_path, monkeypatch):
    """The mounted checkout belongs to the runner user; the scanner must write its report as them."""

    # Given a docker stub that records its argv
    log = _docker_stub(tmp_path, monkeypatch, pull_ok=True, inspect_ok=True)

    # When  a scan is launched
    ss._run(["version"], ss.image_ref("trivy"))

    # Then  `--user <uid>:<gid>` is on the command line (issues #433 and the CI permission denial)
    runs = [json.loads(l) for l in log.read_text().splitlines() if json.loads(l)[0] == "run"]
    assert len(runs) == 1
    argv = runs[0]
    assert "--user" in argv
    assert argv[argv.index("--user") + 1] == f"{os.getuid()}:{os.getgid()}"


def test_a_finding_without_a_fix_never_blocks():
    """`require_fix` is why an unfixable advisory cannot stall the repository."""

    # Given a CRITICAL with no fixed version
    items = ss._trivy_findings(TRIVY_NO_FIX)

    # When  the policy requires a fix
    bad = ss.blocking(items, POLICY, "full")

    # Then  it is recorded but not blocking
    assert bad == []
    assert ss.blocking(items, dict(POLICY, require_fix=False), "full") != []


def test_verdict_fails_and_passes_from_the_reports(tmp_path, monkeypatch):
    """`make security-verdict` is the run's exit code, driven only by the reports on disk."""

    # Given a reports directory with a blocking finding
    monkeypatch.setattr(ss, "REPORTS", _reports(tmp_path, trivy=TRIVY_OK))

    # When  the verdict runs
    rc_bad = ss.verdict("full")

    # Then  it fails, and an empty directory passes with nothing recorded
    assert rc_bad == 1
    monkeypatch.setattr(ss, "REPORTS", _reports(tmp_path / "empty", trivy={"Results": []}))
    assert ss.verdict("full") == 0


def test_an_unparseable_report_is_not_a_pass(tmp_path, monkeypatch):
    """A truncated report must fail loudly; treating it as clean is the defect this prevents."""

    # Given a corrupt trivy report
    d = tmp_path / "reports"
    d.mkdir()
    (d / "trivy.json").write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(ss, "REPORTS", d)

    # When  findings are read
    try:
        ss.findings()
    except SystemExit as exc:
        # Then  the run refuses rather than reporting zero findings
        assert "does not parse" in str(exc)
    else:
        raise AssertionError("a corrupt report was treated as clean")


def test_the_policy_and_digests_are_sane():
    """The real tree: a non-empty policy, pr_fail_on ⊆ fail_on, every scanner ref recorded."""

    # Given this repository
    # When  the gate runs
    rc = ss.check()

    # Then  it passes
    assert rc == 0


def test_the_workflow_uses_the_digests_and_a_manual_form():
    """The workflow must name the pinned refs, keep the manual trigger, and never install a scanner."""

    # Given the scan workflow
    text = (REPO / ".github/workflows/security-scan.yml").read_text(encoding="utf-8")

    # When  it is read for the pipeline's hard requirements
    # Then  the manual trigger, the guard, the make seam and the pinned upload actions are present
    assert "workflow_dispatch:" in text
    assert "  schedule:" in text
    assert "make security-scan-all" in text and "make security-verdict" in text
    assert "guard:" in text
    # And   it is its OWN pipeline: no pull_request and no push trigger may gate it (issue #738)
    assert "  pull_request:" not in text
    assert "  push:" not in text
    # And nothing floats: every `uses:` is a 40-hex SHA
    import re
    refs = re.findall(r"uses:\s+(\S+)", text)
    assert refs, "the workflow uses no action at all"
    assert all(re.fullmatch(r"[^@]+@[0-9a-f]{40}", ref) for ref in refs), refs


def _manifest_json(index: str, child: str) -> str:
    """What `docker buildx imagetools inspect --format {{json .Manifest}}` prints: the index
    digest plus the per-platform children the host actually runs (issue #2609)."""
    return json.dumps({
        "mediaType": "application/vnd.oci.image.index.v1+json",
        "digest": index,
        "manifests": [{"digest": child,
                       "mediaType": "application/vnd.oci.image.manifest.v1+json",
                       "platform": {"architecture": "amd64", "os": "linux"}}],
    })


def _digest_pair(tool: str, index: str | None = None) -> dict:
    """A manifest/index pair consistent with `digests.json`'s pinned digest for `tool` — or,
    with an explicit `index`, one for a tag whose published image has moved off the record.
    Also carries the child manifest digest AND that child's config-blob digest plus the child
    manifest json (issue #2727: a classic daemon reports a pulled image's id as THAT config
    digest). All deterministic."""
    recorded = str(ss.digests()[tool]["image_digest"])
    index = index or recorded
    child = "sha256:" + "".join(reversed(index[7:]))  # deterministic synthetic child manifest
    child_config = "sha256:" + hashlib.sha256(child.encode()).hexdigest()  # its config blob
    return {"manifest": _manifest_json(index, child), "child": child, "recorded": recorded,
            "child_config": child_config,
            "child_manifest": json.dumps({
                "mediaType": "application/vnd.oci.image.manifest.v1+json",
                "digest": child,
                "config": {"digest": child_config}})}


def _docker_stub(tmp_path: Path, monkeypatch, *, pull_ok: bool, build_ok: bool = True,
                 inspect_ok: bool = False, image: dict | None = None) -> Path:
    """A real executable standing in for `docker`, so which branch the code takes is observable.
    `buildx inspect` answers with a manifest index consistent with `digests.json` (issue #2609:
    `ensure_image` verifies the executed digest); `image` overrides one tool with
    `{"manifest": ..., "id": ...}` — the id makes the LOCAL copy report that image id, which is
    how a stale-copy or moved-tag scenario is constructed."""
    log = tmp_path / "docker.log"
    stub = tmp_path / "docker"
    stub.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        "open(os.environ['DOCKER_STUB_LOG'], 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
        "which = sys.argv[1]\n"
        "ok = os.environ.get('DOCKER_STUB_' + which.upper(), '0') == '1'\n"
        "man = json.loads(os.environ.get('DOCKER_STUB_MANIFESTS', '{}'))\n"
        "ref = next((a for a in sys.argv if a.startswith('ghcr.io/')), '')\n"
        "tool = ref.rsplit('/', 1)[-1].split(':')[0].split('@')[0]\n"
        "rec = man.get(tool) or {}\n"
        "if which == 'buildx' and rec.get('manifest'):\n"
        "    at = [a.rsplit('@', 1)[1] for a in sys.argv if '@sha256:' in a]\n"
        "    kids = rec.get('children') or {}\n"
        "    if at and at[0] in kids:\n"
        "        kid = json.loads(kids[at[0]])\n"
        "        if '--raw' not in sys.argv:\n"
        "            kid.pop('config', None)  # faithful buildx: --format .Manifest on a single-manifest ref drops config (run 43784224774)\n"
        "        sys.stdout.write(json.dumps(kid))\n"
        "    else:\n"
        "        sys.stdout.write(rec['manifest'])\n"
        "if which == 'image' and rec.get('id'):\n"
        "    sys.stdout.write(rec['id'] + '\\n')\n"
        "sys.exit(0 if ok else 1)\n",
        encoding="utf-8")
    stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("DOCKER_STUB_LOG", str(log))
    ss._DEFERRAL_BUILT.clear()  # a stub is a fresh run: no ref built in an earlier test is real here
    monkeypatch.setattr(ss, "RUN_STATE_DIR", tmp_path / "security-reports")  # issues #5063, #5893: the record belongs to the run
    monkeypatch.setenv("DOCKER_STUB_INSPECT", "1" if inspect_ok else "0")
    monkeypatch.setenv("DOCKER_STUB_PULL", "1" if pull_ok else "0")
    monkeypatch.setenv("DOCKER_STUB_BUILD", "1" if build_ok else "0")
    monkeypatch.setenv("DOCKER_STUB_BUILDX", "1")
    pinned = {t: {"manifest": _digest_pair(t)["manifest"]} for t in ss.ALL_TOOLS}
    for tool, spec in (image or {}).items():
        pinned[tool] = dict(spec)
        if spec.get("id"):
            monkeypatch.setenv("DOCKER_STUB_IMAGE", "1")
    monkeypatch.setenv("DOCKER_STUB_MANIFESTS", json.dumps(pinned))
    monkeypatch.setattr(ss, "RUNTIME", str(stub))
    # The deferral build now runs through the shared seam (scanner_image.build, issue #744), whose
    # own RUNTIME the stub must also answer — one build path, one stub.
    monkeypatch.setattr(ss._scanner_image, "RUNTIME", str(stub))
    return log


def test_a_published_image_is_pulled_and_used(tmp_path, monkeypatch):
    """The normal path: the ref is inspectable, so nothing is built."""

    # Given a docker whose inspect and pull succeed
    log = _docker_stub(tmp_path, monkeypatch, pull_ok=True, inspect_ok=True)

    # When  the image is resolved
    ref = ss.ensure_image("trivy")

    # Then  the ref is the digests file's and no build ran
    assert ref == ss.image_ref("trivy")
    assert not [l for l in log.read_text().splitlines() if '"build"' in l]


def test_a_deferral_built_ref_is_not_re_verified_against_the_registry(tmp_path, monkeypatch):
    """A ref built locally in this run is not in the registry, so a second resolution of it must
    take the deferral path (issue #2518 + #2609), never the registry check.

    Measured on run 46444723557: the Syft SBOM stage built `syft:1844da087d23` locally because the
    tag is unpublished, the image-scan stage then found that same ref in the daemon and re-ran the
    registry verification on it — `[security-scan] syft: the registry cannot answer for
    ghcr.io/asimov-agent/llgenie/syft:1844da087d23` — which exited the lane before any published
    image was scanned (mk/security.mk:62, Error 1).
    """

    # Given a docker whose pull fails, so the first resolution is a deferral build
    log = _docker_stub(tmp_path, monkeypatch, pull_ok=False)
    # ... and a registry that serves no index for syft (the unpublished-tag case)
    monkeypatch.setenv("DOCKER_STUB_MANIFESTS", json.dumps({"syft": {}}))
    ss._DEFERRAL_BUILT.clear()

    # When  the same tool is resolved twice in one run
    first = ss.ensure_image("syft")
    monkeypatch.setenv("DOCKER_STUB_INSPECT", "1")  # the deferral put it in the daemon
    second = ss.ensure_image("syft")

    # Then  both resolutions return the pinned ref, and the second asks the registry nothing
    assert first == second == ss.image_ref("syft")
    lines = log.read_text().splitlines()
    assert any('"build"' in line for line in lines)
    assert not [line for line in lines if "buildx" in line and "syft" in line]


def test_a_deferral_built_in_one_step_is_honoured_in_the_next(tmp_path, monkeypatch):
    r"""The deferral must survive the step that made it: every `make` step of the lane is its own
    process, so the in-process set cannot cross the step boundary (issue #5063).

    Measured 2026-12-03 on run 47028079534: step `structure` built
    `ghcr.io/asimov-agent/llgenie/syft:1844da087d23` locally at digest
    sha256:4d9631d189ab9ae10276d5b890fa097a012e4f9f0ff46c65f5a958113da9df0, and step `images` asked
    the registry for that same ref, got nothing, and exited 2 on "the registry cannot answer for ..."
    before any published image was scanned.
    """
    digest = "sha256:4d9631d189ab9ae10276d5b890fa097a012e4f9f0ff46c65f5a958113da9df0"
    log = _docker_stub(tmp_path, monkeypatch, pull_ok=False)
    ss._DEFERRAL_BUILT.clear()

    # When  step 1 builds the deferral and step 2 — a fresh process — resolves the same ref
    first = ss.ensure_image("syft")
    # the runner's daemon now holds the image step 1 built, and reports its digest
    monkeypatch.setenv("DOCKER_STUB_IMAGE", "1")
    monkeypatch.setenv("DOCKER_STUB_MANIFESTS", json.dumps(
        {tool: {"manifest": _digest_pair(tool)["manifest"]} for tool in ss.ALL_TOOLS}
        | {"syft": {"manifest": _digest_pair("syft")["manifest"], "id": digest}}))
    ss._DEFERRAL_BUILT.clear()  # a new process: the set is gone, the run's record file is not
    second = ss.ensure_image("syft")

    # Then  the second resolution takes the deferral path: no registry index is queried for it
    assert first == second == ss.image_ref("syft")
    assert not [line for line in log.read_text().splitlines() if "buildx" in line and "syft" in line]
    assert json.loads(ss.deferral_state().read_text())[ss.image_ref("syft")] == digest


def test_a_local_copy_that_differs_from_the_deferral_it_recorded_is_refused(tmp_path, monkeypatch):
    r"""Honouring a deferral cannot mean trusting whatever the daemon happens to hold (issue #2609):
    the digest this run built is the proof, and a local copy that no longer matches it exits non-zero.
    """
    built = "sha256:4d9631d189ab9ae10276d5b890fa097a012e4f9f0ff46c65f5a958113da9df0"
    ref = ss.image_ref("syft")
    _docker_stub(tmp_path, monkeypatch, pull_ok=False,
                 image={"syft": {"manifest": _digest_pair("syft")["manifest"],
                                 "id": "sha256:" + "b" * 64}})
    ss.deferral_state().parent.mkdir(parents=True, exist_ok=True)
    ss.deferral_state().write_text(json.dumps({ref: built}), encoding="utf-8")  # step 1's record
    ss._DEFERRAL_BUILT.clear()

    with pytest.raises(SystemExit) as exc:
        ss.ensure_image("syft")
    assert "not the" in str(exc.value) and built in str(exc.value)


def test_a_step_that_reports_elsewhere_still_reads_the_runs_deferral_record(tmp_path, monkeypatch):
    r"""A step's report directory is not its memory (issue #5893, measured on run 47270596227,
    step 10): `make security-scan-fixture` sends its reports to `security-reports-fixture/`, and when
    the deferral record was keyed to that directory it could not see the syft deferral an earlier
    step had recorded, asked the registry for a ref that was never published, and aborted the lane.

    Given step `structure` built syft as a deferral and wrote the record beside its own reports,
    When  a later step runs with SECURITY_REPORTS pointing at `security-reports-fixture/`,
    Then  the deferral is honoured and the fixture directory holds no record of its own.
    """
    built = "sha256:4d9631d189ab9ae10276d5b890fa097a012e4f9f0ff46c65f5a958113da9df0"
    ref = ss.image_ref("syft")
    run_reports = tmp_path / "security-reports"
    fixture_reports = tmp_path / "security-reports-fixture"
    run_reports.mkdir()
    fixture_reports.mkdir()
    (run_reports / ".scanner-deferrals.json").write_text(json.dumps({ref: built}), encoding="utf-8")
    _docker_stub(tmp_path, monkeypatch, pull_ok=False,
                 image={"syft": {"manifest": _digest_pair("syft")["manifest"], "id": built}})
    monkeypatch.setattr(ss, "RUN_STATE_DIR", run_reports)  # the lane's report directory, not this step's
    monkeypatch.setenv("SECURITY_REPORTS", str(fixture_reports))
    ss._DEFERRAL_BUILT.clear()  # a later step is its own process

    assert ss.ensure_image("syft") == ref
    assert ss.deferral_state() == run_reports / ".scanner-deferrals.json"
    assert not (fixture_reports / ".scanner-deferrals.json").exists()


def test_a_deferral_recorded_elsewhere_is_the_failure_the_record_fixes(tmp_path, monkeypatch):
    r"""The negative control (issue #5893): a step whose record lives only in its own report
    directory sees no deferral, so the registry is asked for a ref that was never pushed and the
    step exits naming the missing index — the exact line run 47270596227 printed at 05:11:06Z.

    Given a deferral written into a step-private directory and a registry with no index for the ref,
    When  that step resolves the same ref with the record pointed at its own directory,
    Then  it exits with "the registry cannot answer", never a silent pass.
    """
    built = "sha256:4d9631d189ab9ae10276d5b890fa097a012e4f9f0ff46c65f5a958113da9df0"
    ref = ss.image_ref("syft")
    fixture_reports = tmp_path / "security-reports-fixture"
    fixture_reports.mkdir()
    # the record the OLD keying wrote: inside the step's own report directory, invisible to the run
    (fixture_reports / ".scanner-deferrals.json").write_text(json.dumps({ref: built}), encoding="utf-8")
    _docker_stub(tmp_path, monkeypatch, pull_ok=False,
                 image={"syft": {"manifest": _digest_pair("syft")["manifest"], "id": built}})
    monkeypatch.setenv("DOCKER_STUB_BUILDX", "0")  # the registry answers nothing for an unpublished deferral
    monkeypatch.setenv("SCANNER_DEFERRAL_STATE", str(tmp_path / "security-reports" / ".scanner-deferrals.json"))
    ss._DEFERRAL_BUILT.clear()

    with pytest.raises(SystemExit) as exc:
        ss.ensure_image("syft")
    assert "registry cannot answer" in str(exc.value) and ref in str(exc.value)


def test_a_pull_miss_delegates_the_build_to_scanner_image_build(tmp_path, monkeypatch):
    """Before the first publish (and on a fork run) the image is obtained through the ONE builder:
    `security_scan.ensure_image` stops carrying its own `docker build` and delegates to
    `scanner_image.build` for that scanner (issue #745 item 4 — a deferral NEVER pushes, so it
    calls the builder, not `ensure`).
    """

    # Given a docker whose pull fails, so the scan must get the image another way
    log = _docker_stub(tmp_path, monkeypatch, pull_ok=False)
    # ... and a recorder standing in for the ONE builder it must delegate to
    calls: list[tuple[str, str]] = []

    class _BuildRecorder:
        @staticmethod
        def build(scanner: str, tag: str | None = None) -> str:
            calls.append((scanner, tag or ""))
            return tag or ""

    monkeypatch.setattr(ss, "_scanner_image", _BuildRecorder)

    # When  the image is resolved
    ref = ss.ensure_image("trivy")

    # Then  it returned the digests ref and delegated to scanner_image.build for that scanner,
    #       tagging it with the exact ref the scan asked for, and hand-rolled no `docker build`
    #       of its own (the delegation is the ONE code path)
    assert ref == ss.image_ref("trivy")
    assert calls == [("trivy", ss.image_ref("trivy"))]
    assert not [l for l in log.read_text().splitlines() if '"build"' in l]


def test_a_build_failure_is_loud(tmp_path, monkeypatch):
    """A scanner that cannot be obtained at all fails the run; it is never a silent skip."""

    # Given a docker whose pull fails, and a builder that cannot build the image either
    _docker_stub(tmp_path, monkeypatch, pull_ok=False)

    class _FailingBuilder:
        @staticmethod
        def build(scanner: str, tag: str | None = None) -> str:
            raise SystemExit(f"[scanner-image] build failed: {scanner}")

    monkeypatch.setattr(ss, "_scanner_image", _FailingBuilder)

    # When  the image is resolved
    try:
        ss.ensure_image("trivy")
    except SystemExit as exc:
        # Then  the run refuses, naming the scanner
        assert "build failed: trivy" in str(exc)
    else:
        raise AssertionError("a scanner that could not be obtained was accepted")


# --- the executed image digest is verified (issue #2609) ---


def test_every_scanner_digest_entry_carries_an_image_digest():
    """The real tree: every scanner entry pins the published image's manifest digest, so a scan
    can prove WHICH bytes it ran — not just which tag it asked for."""

    # Given this repository
    # When  the scan module reads its pinned scanner records
    for tool in ss.TOOLS:
        digest = str(ss.digests()[tool].get("image_digest") or "")

        # Then  each carries a manifest digest in sha256:<64 hex> form
        assert ss.DIGEST_RE.fullmatch(digest), (tool, digest)


def test_a_scan_names_the_executed_image_digest(tmp_path, monkeypatch, capsys):
    """Every resolved image prints the digest it will actually run (issue #2609 criterion 2)."""

    # Given a registry that answers with the pinned image's manifest
    _docker_stub(tmp_path, monkeypatch, pull_ok=True)
    recorded = _digest_pair("trivy")["recorded"]

    # When  the image is resolved
    ss.ensure_image("trivy")

    # Then  the run names that digest
    assert recorded in capsys.readouterr().out


def test_a_moved_tag_stops_the_scan(tmp_path, monkeypatch):
    """A tag that has been re-pushed under a different digest is the exact drift issue #2609
    measured live (semgrep:5954e2aad609 served two different digests): the scan refuses, naming
    both digests."""

    # Given a local copy from the pinned build and a registry whose tag now serves a new digest
    recorded_pair = _digest_pair("trivy")
    moved = _digest_pair("trivy", index="sha256:" + "e" * 64)
    _docker_stub(tmp_path, monkeypatch, pull_ok=True,
                 image={"trivy": {"manifest": moved["manifest"], "id": recorded_pair["child"]}})

    # When  the image is resolved
    try:
        ss.ensure_image("trivy")
    except SystemExit as exc:
        # Then  it refuses, naming the registry's new digest AND the pinned record it no longer
        # matches — the exact drift issue #2609 measured live
        message = str(exc)
        assert "the tag moved" in message
        assert "sha256:" + "e" * 64 in message
        assert recorded_pair["recorded"] in message
    else:
        raise AssertionError("a scanner image that differs from the pinned digest was accepted")


def test_a_stale_local_copy_is_refused(tmp_path, monkeypatch):
    """`docker run <ref>` picks whatever the daemon last pulled under that tag. If that copy is
    not the pinned image, the scan must say so instead of scanning on the stale bytes."""

    # Given a registry that answers with the pinned manifest but a local copy with a foreign id
    pinned = _digest_pair("trivy")
    _docker_stub(tmp_path, monkeypatch, pull_ok=True,
                 image={"trivy": {"manifest": pinned["manifest"], "id": "sha256:" + "f" * 64}})

    # When  the image is resolved
    try:
        ss.ensure_image("trivy")
    except SystemExit as exc:
        # Then  the stale copy is named, together with the digest it should have had
        message = str(exc)
        assert "stale local scanner" in message
        assert "sha256:" + "f" * 64 in message
        assert pinned["recorded"] in message
    else:
        raise AssertionError("a stale local scanner copy was accepted")


def test_the_daemon_reported_child_config_digest_is_accepted(tmp_path, monkeypatch, capsys):
    """A classic (non-containerd) daemon — the one on `ubuntu-latest` — reports a pulled image's
    id as the CONFIG digest of the platform child it ran. Measured 2026-11-15 in run 43710607827:
    `grype:a607057cfd07` reported `sha256:c585d524…`, the config digest of child `sha256:ccff82ef…`
    of the pinned index `sha256:12ef938b…`, and the lane called that fresh, correct pull a stale
    copy (issue #2727). A config digest named by a child of the PINNED index is a legitimate
    identity of the pinned image."""

    # Given a registry serving the pinned index whose child manifest names a config digest, and a
    # daemon reporting exactly that config digest as the local image id. The stub answers a child
    # inspect with faithful buildx semantics — only --raw carries `config` — so this acceptance
    # proves the helper reads the child at --raw (the second measured chain, run 43784224774:
    # grype:c52ac5da0f5c index sha256:806d7ac2… -> child sha256:022b1f83… -> config
    # sha256:8b0f527c…, is why --format {{json .Manifest}} is not enough for children).
    pinned = _digest_pair("trivy")
    log = _docker_stub(tmp_path, monkeypatch, pull_ok=True,
                       image={"trivy": {"manifest": pinned["manifest"], "id": pinned["child_config"],
                                        "children": {pinned["child"]: pinned["child_manifest"]}}})

    # When  the image is resolved
    ref = ss.ensure_image("trivy")

    # Then  the pull is accepted and the run names the daemon-reported id as the executed digest
    out = capsys.readouterr().out
    assert ref == ss.image_ref("trivy")
    assert pinned["child_config"] in out
    assert "stale local scanner" not in out
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    assert any(pinned["child"] in " ".join(argv) and "--raw" in argv for argv in calls)


def test_a_config_digest_of_a_foreign_manifest_is_still_refused(tmp_path, monkeypatch):
    """Accepting config digests must not launder a substituted image: the accepted set is only
    the configs named by the PINNED index's own children."""

    # Given the pinned family (with the child manifest readable) and a local id that is a valid
    # config-shaped digest of NO manifest the pinned index names
    pinned = _digest_pair("trivy")
    foreign_config = "sha256:" + hashlib.sha256(b"foreign-image-config").hexdigest()
    _docker_stub(tmp_path, monkeypatch, pull_ok=True,
                 image={"trivy": {"manifest": pinned["manifest"], "id": foreign_config,
                                  "children": {pinned["child"]: pinned["child_manifest"]}}})

    # When  the image is resolved
    try:
        ss.ensure_image("trivy")
    except SystemExit as exc:
        # Then  it is refused as stale, naming the foreign id and the recorded pin
        message = str(exc)
        assert "stale local scanner" in message
        assert foreign_config in message
        assert pinned["recorded"] in message
    else:
        raise AssertionError("a config digest outside the pinned index's family was accepted")


def test_the_deferred_build_names_its_digest(tmp_path, monkeypatch, capsys):
    """A fork run builds the deferral locally; the digest it prints is the pinned one, from the
    built manifest — not a claim about a registry it cannot read."""

    # Given no registry access (pull fails, local build succeeds)
    _docker_stub(tmp_path, monkeypatch, pull_ok=False, build_ok=True)
    recorded = _digest_pair("trivy")["recorded"]

    # When  the image is resolved
    ss.ensure_image("trivy")

    # Then  the built locally, at the recorded digest
    out = capsys.readouterr().out
    assert "built locally" in out
    assert recorded in out


def test_a_digest_entry_without_image_digest_refuses_to_run(tmp_path, monkeypatch):
    """A record missing the image pin cannot certify anything: the scan refuses to launch."""

    # Given the stub first (it needs the real digests), then a record stripped of image_digest
    _docker_stub(tmp_path, monkeypatch, pull_ok=True)
    original = ss.digests()
    monkeypatch.setattr(ss, "digests", lambda: {
        tool: {k: v for k, v in entry.items() if k != "image_digest"}
        for tool, entry in original.items()})

    # When  the image is resolved
    try:
        ss.ensure_image("trivy")
    except SystemExit as exc:
        # Then  the refusal names the missing field and the command that fills it
        assert "image_digest" in str(exc)
    else:
        raise AssertionError("a scanner record without an image digest was accepted")


def test_semgrep_uses_the_committed_content_addressed_pack(tmp_path, monkeypatch):
    """Semgrep runs the COMMITTED, content-pinned rules pack, not a floating registry alias, and
    keeps metrics off (issue #1284): `--config <repo>/rules/default.yml` — the same immutable rule
    set for the same tree, with no registry fetch at scan time."""

    # Given a docker stub that records the argv
    log = _docker_stub(tmp_path, monkeypatch, pull_ok=True, inspect_ok=True)

    # When  a semgrep scan is launched
    ss.scan("semgrep")

    # Then  the argv names the committed pack file (not `p/default`, not `auto`) and keeps metrics off
    runs = [json.loads(l) for l in log.read_text().splitlines() if json.loads(l)[0] == "run"]
    argv = runs[-1]
    flag = argv[argv.index("--config") + 1]
    assert flag.endswith("containers/scanners/semgrep/rules/default.yml"), flag
    assert "p/default" not in argv and "auto" not in argv
    assert "--metrics" in argv and "off" in argv


def test_semgrep_scan_excludes_the_report_directory(tmp_path, monkeypatch):
    """The scan must not scan its own output: `security-reports/` is excluded from the semgrep run,
    or the second of two scans at the same tree sha reports `paths.scanned` with one more entry
    (issue #1284's byte-identical criterion; measured in the review of PR #2082). The committed rule
    pack is excluded too (issue #2105): the pack lives inside the scan root and its own bytes are
    detector patterns, so scanning them reports a self-finding whose only "fix" would weaken the
    scanner — the exclusion removes the self-reference and nothing else."""

    # Given a docker stub that records the argv
    log = _docker_stub(tmp_path, monkeypatch, pull_ok=True, inspect_ok=True)

    # When  a semgrep scan is launched
    ss.scan("semgrep")

    # Then  the argv excludes the report directory it writes into AND its own rule pack
    runs = [json.loads(l) for l in log.read_text().splitlines() if json.loads(l)[0] == "run"]
    argv = runs[-1]
    pair = [argv[i + 1] for i, a in enumerate(argv) if a == "--exclude"]
    assert "security-reports" in pair, argv
    assert "containers/scanners/semgrep/rules" in pair, argv


def test_semgrep_strips_wallclock_so_output_is_reproducible(tmp_path, monkeypatch):
    """Two scans of the same tree / pack must be byte-identical (issue #1284): the `time` and
    `profiling_results` wall-clock blocks semgrep embeds every run are removed from semgrep.json."""

    # Given a report with a timing block that differs between runs
    report = tmp_path / "reports"
    report.mkdir()
    out = report / "semgrep.json"
    out.write_text(json.dumps({"results": [{"rule": "x"}], "time": {"total_time": 1.0},
                               "profiling_results": [{"x": 2.0}]}), encoding="utf-8")
    monkeypatch.setattr(ss, "REPORTS", report)

    # When  the timing is stripped
    ss._strip_semgrep_timing(out)

    # Then  the report has no wall-clock and the findings/structure are unchanged
    data = json.loads(out.read_text(encoding="utf-8"))
    assert "time" not in data and "profiling_results" not in data
    assert data["results"] == [{"rule": "x"}]


def test_semgrep_rule_pack_is_not_itself_a_credential_shape():
    """The committed semgrep pack is a set of DETECTION rules, so its own bytes must not look like
    the credential it detects (issue #1284, measured on PR #2082): `make secret-scan` red at
    `containers/scanners/semgrep/rules/default.yml:1465` with gitleaks' `private-key` rule, which
    reads any `-----BEGIN … PRIVATE KEY-----` header in a committable file as a leaked key. Each
    header writes the `KEY` with a YAML `\\x59` escape, so the pattern semgrep LOADS is unchanged
    while the file's bytes carry no header.
    """

    import yaml

    # Given the committed pack, parsed the way semgrep parses it
    raw = (REPO / "containers" / "scanners" / "semgrep" / "rules" / "default.yml").read_text(
        encoding="utf-8")
    rules = yaml.safe_load(raw)

    # Then  no PEM private-key header is present in the file's bytes (that shape is the finding)
    assert not re.search(r"-----BEGIN[ A-Z0-9_-]{0,100}PRIVATE KEY( BLOCK)?-----", raw)

    # And   the escape resolved: a loaded rule still names a key header, so the pack still detects
    #       one, and no loaded string kept a literal escape (which would silently neuter the rule)
    def strings(node):
        if isinstance(node, dict):
            for value in node.values():
                yield from strings(value)
        elif isinstance(node, list):
            for value in node:
                yield from strings(value)
        elif isinstance(node, str):
            yield node

    loaded = list(strings(rules))
    assert any("PRIVATE KEY-----" in s for s in loaded), "no loaded rule names a private-key header"
    assert not any("\\x59" in s for s in loaded), "an escape is unresolved in the loaded rule set"


def test_check_fails_when_digests_omits_the_semgrep_rules_sha(tmp_path, monkeypatch):
    """A scan whose SAST rule set is not content-pinned cannot be trusted (issue #1284):
    `make check-security-scan` fails when digests.json's semgrep entry has no `rules_sha`."""

    # Given a digests.json without the semgrep rules_sha the committed pack requires
    recorded = json.loads(ss.DIGESTS.read_text(encoding="utf-8"))
    recorded["semgrep"] = {k: v for k, v in recorded["semgrep"].items() if k != "rules_sha"}
    fake = tmp_path / "digests.json"
    fake.write_text(json.dumps(recorded), encoding="utf-8")
    monkeypatch.setattr(ss, "DIGESTS", fake)

    # When  the gate runs, it must fail naming the missing content-pin
    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ss.check()
    assert rc == 1
    assert "rules_sha" in buf.getvalue()


def test_check_fails_when_a_scanner_version_lags_the_declared_baseline(tmp_path, monkeypatch):
    """A pinned engine that silently lags the declared current-release baseline is a freshness
    finding (issue #1284): the gate fails until the Dockerfile + make scanner-digests catch up."""

    # Given a digests.json with an older semgrep than the declared baseline
    recorded = json.loads(ss.DIGESTS.read_text(encoding="utf-8"))
    recorded["semgrep"]["version"] = "0.9.0-r0"
    fake = tmp_path / "digests.json"
    fake.write_text(json.dumps(recorded), encoding="utf-8")
    monkeypatch.setattr(ss, "DIGESTS", fake)

    # When  the gate runs
    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ss.check()
    # Then  it fails naming the lagging engine and the baseline
    assert rc == 1
    assert "semgrep" in buf.getvalue() and "baseline" in buf.getvalue()


def test_check_fails_when_the_sbom_tool_image_lags_its_baseline(tmp_path, monkeypatch):
    """The SBOM tool has its own image entry since issue #746, so it gets the freshness gate the
    same way every CVE scanner does: `syft.version` older than `SCANNER_BASELINE["syft"]` reds the
    gate — a lagging cataloger silently narrows what the SBOM contains, so grype never matches it."""

    # Given a digests.json whose syft entry lags the declared baseline
    recorded = json.loads(ss.DIGESTS.read_text(encoding="utf-8"))
    assert recorded["syft"].get("version"), "digests.json must carry the syft image entry"
    recorded["syft"]["version"] = "1.50.0-r0"
    fake = tmp_path / "digests.json"
    fake.write_text(json.dumps(recorded), encoding="utf-8")
    monkeypatch.setattr(ss, "DIGESTS", fake)

    # When  the gate runs
    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ss.check()

    # Then  it fails naming the lagging tool and the baseline it lags
    assert rc == 1
    assert "syft" in buf.getvalue() and "baseline" in buf.getvalue()


def test_check_fails_when_the_sbom_tool_has_no_digest_entry(tmp_path, monkeypatch):
    """There is no carve-out any more (issue #746): dropping the whole `syft` entry reds the gate
    naming the missing roster entry — a tool without an entry cannot be run or freshness-checked."""

    # Given a digests.json whose syft entry was dropped
    recorded = json.loads(ss.DIGESTS.read_text(encoding="utf-8"))
    del recorded["syft"]
    fake = tmp_path / "digests.json"
    fake.write_text(json.dumps(recorded), encoding="utf-8")
    monkeypatch.setattr(ss, "DIGESTS", fake)

    # When  the gate runs
    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ss.check()

    # Then  it fails naming the missing entry
    assert rc == 1
    assert "syft" in buf.getvalue()


def test_committed_baseline_entries_sit_on_the_declared_baseline():
    """Every declared baseline passes the freshness gate it enforces (#746, #3291): each tool in
    `SCANNER_BASELINE` has a digests.json version and a Dockerfile ARG at that exact version.
    The roster is a SUBSET check — adding a scanner never requires editing this test."""

    recorded = json.loads(ss.DIGESTS.read_text(encoding="utf-8"))
    tested: set[str] = set()
    for tool, baseline in ss.SCANNER_BASELINE.items():
        tested.add(tool)
        assert baseline, f"SCANNER_BASELINE must carry a {tool} entry (issue #746)"
        assert recorded[tool].get("version") == baseline, (
            f"digests.json {tool}.version must equal the declared baseline {baseline!r} "
            "— bump both together (issue #3291)")
        dockerfile = REPO / "containers" / "scanners" / tool / "Dockerfile"
        text = dockerfile.read_text(encoding="utf-8")
        arg = f"ARG {tool.upper()}_VERSION={baseline}"
        assert arg in text, (
            f"the {tool} Dockerfile must pin {arg} — the version it declares (issue #3291)")
    # Subset, not equality: a new tool added to the baseline is tested automatically.
    assert set(ss.SCANNER_BASELINE) <= tested


def test_check_reds_a_grype_pin_one_release_below_the_baseline(monkeypatch):
    """A grype pin reported one release back reds the REAL gate and names the tool and version
    (issue #3291) — the stale 0.121.3-r2 baseline used to let that regression pass green."""

    regression = "0.121.3-r2"
    assert ss._version_sort_key(regression) < ss._version_sort_key(
        ss.SCANNER_BASELINE["grype"]), "the regression must be below the declared grype baseline"
    original_digests = ss.digests

    def regressed():
        data = original_digests()
        data["grype"]["version"] = regression
        return data

    monkeypatch.setattr(ss, "digests", regressed)
    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ss.check()
    assert rc == 1, f"a grype pin at {regression} must red the gate"
    assert "grype" in buf.getvalue() and regression in buf.getvalue(), buf.getvalue()


def test_check_reds_a_pin_older_than_the_rules_recency_baseline(tmp_path, monkeypatch):
    """Negative control (issue #2283): a committed rules pack whose rules_captured_at is older than
    the recency baseline must RED `make check-security-scan` — a frozen rule set must not pass green
    while upstream adds rules it never sees."""

    # Given a digests.json whose committed pack is many days old (older than RULES_BASELINE_DAYS)
    recorded = json.loads(ss.DIGESTS.read_text(encoding="utf-8"))
    recorded["semgrep"]["rules_captured_at"] = "2020-01-01"
    fake = tmp_path / "digests.json"
    fake.write_text(json.dumps(recorded), encoding="utf-8")
    monkeypatch.setattr(ss, "DIGESTS", fake)

    # When  the gate runs
    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ss.check()

    # Then  it fails naming the stale pack and the recency baseline
    assert rc == 1
    out = buf.getvalue()
    assert "rules_captured_at" in out and "2020-01-01" in out
    assert str(ss.RULES_BASELINE_DAYS) in out


def test_check_reds_a_pin_with_no_rules_count(tmp_path, monkeypatch):
    """The rules recency floor needs a parity target (issue #2283): a digests.json with no
    rules_count cannot claim the committed pack is compared against upstream p/default."""

    recorded = json.loads(ss.DIGESTS.read_text(encoding="utf-8"))
    recorded["semgrep"] = {k: v for k, v in recorded["semgrep"].items() if k != "rules_count"}
    fake = tmp_path / "digests.json"
    fake.write_text(json.dumps(recorded), encoding="utf-8")
    monkeypatch.setattr(ss, "DIGESTS", fake)

    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ss.check()
    assert rc == 1
    assert "rules_count" in buf.getvalue()


def _parity_tree(tmp_path, monkeypatch, *, pack_mutator=None, recorded_count=None):
    """Point the real `check()` at a copied pack + digests with a re-stamped sha (#3485).

    Only the pack and digests are relocated; the policy, workflows and scanned-image
    manifest still come from the shipped tree. The real counting helper and the real
    `check()` run unchanged.
    """
    text = ss.SEMGREP_RULES.read_text(encoding="utf-8")
    if pack_mutator is not None:
        text = pack_mutator(text)
    pack = tmp_path / "default.yml"
    pack.write_text(text, encoding="utf-8")
    recorded = json.loads(ss.DIGESTS.read_text(encoding="utf-8"))
    recorded["semgrep"]["rules_sha"] = hashlib.sha256(pack.read_bytes()).hexdigest()
    if recorded_count is not None:
        recorded["semgrep"]["rules_count"] = recorded_count
    digests_file = tmp_path / "digests.json"
    digests_file.write_text(json.dumps(recorded), encoding="utf-8")
    monkeypatch.setattr(ss, "SEMGREP_RULES", pack)
    monkeypatch.setattr(ss, "DIGESTS", digests_file)
    return pack, recorded["semgrep"]["rules_count"]


def _drop_one_rule(text):
    """Remove one whole `- id:` rule block, leaving the rest of the pack untouched."""
    lines = text.splitlines(keepends=True)
    start = next(i for i, line in enumerate(lines) if line.startswith("- id: "))
    end = start + 1
    while end < len(lines) and (lines[end].startswith(" ") or not lines[end].strip()):
        end += 1
    return "".join(lines[:start] + lines[end:])


def _add_one_rule(text):
    """Append one well-formed `- id:` rule — the shape a legitimate refresh would add."""
    return (text + "- id: test.local.parity.extension\n"
            "  pattern: parity_probe(...)\n"
            "  message: parity extension probe\n")


def test_check_reds_a_shrunk_pack_with_restamped_sha(tmp_path, monkeypatch):
    """A rule block removed with the sha re-stamped but the count left stale must RED (#3485)."""

    # Given a copied pack with one rule block removed and `rules_sha` re-stamped to its bytes
    before = ss.semgrep_rule_count(ss.SEMGREP_RULES)
    _pack, recorded_count = _parity_tree(tmp_path, monkeypatch, pack_mutator=_drop_one_rule)
    assert int(recorded_count) == before

    # When  the admission gate runs
    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ss.check()

    # Then  it fails and names both the recorded and the actual rule count
    assert rc == 1
    out = buf.getvalue()
    assert "rules_count" in out, out
    assert str(recorded_count) in out and str(before - 1) in out, out


def test_check_reds_a_non_integer_rules_count(tmp_path, monkeypatch):
    """A non-empty but non-numeric `rules_count` is not a parity target and must RED (#3485)."""

    # Given a copied digests.json whose `rules_count` cannot be parsed as an integer
    _parity_tree(tmp_path, monkeypatch, recorded_count="not-a-number")

    # When  the admission gate runs
    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ss.check()

    # Then  it fails naming the offending value
    assert rc == 1
    out = buf.getvalue()
    assert "rules_count" in out and "not-a-number" in out, out


def test_check_green_on_a_restamped_extension(tmp_path, monkeypatch):
    """A legitimate added rule with BOTH sha and count re-stamped must stay GREEN (#3485)."""

    # Given a copied pack with one extra rule and both `rules_sha` and `rules_count` re-stamped
    before = ss.semgrep_rule_count(ss.SEMGREP_RULES)
    _parity_tree(tmp_path, monkeypatch, pack_mutator=_add_one_rule,
                 recorded_count=str(before + 1))

    # When  the admission gate runs
    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ss.check()

    # Then  parity holds and no problem is named (parity, not a fixed roster)
    assert rc == 0, buf.getvalue()
    assert "rules_count" not in buf.getvalue(), buf.getvalue()


def test_check_green_on_unmodified_parity_tree(tmp_path, monkeypatch):
    """The shipped pack and count agree, so the new assertion leaves the tree green (#3485)."""

    # Given a copied pack + digests with the shipped sha and count (no mutation at all)
    _parity_tree(tmp_path, monkeypatch)

    # When  the admission gate runs
    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ss.check()

    # Then  the parity assertion does not red
    assert rc == 0, buf.getvalue()
    assert "rules_count" not in buf.getvalue(), buf.getvalue()


def test_check_green_when_pack_within_recency_baseline(tmp_path, monkeypatch):
    """The committed pack is within the recency floor (issue #2283): the current digests.json
    records a recent rules_captured_at, so the gate stays green without a stale-pack red."""

    recorded = json.loads(ss.DIGESTS.read_text(encoding="utf-8"))
    captured = recorded["semgrep"].get("rules_captured_at")
    assert captured, "digests.json must record rules_captured_at for the freshness floor"
    fake = tmp_path / "digests.json"
    fake.write_text(json.dumps(recorded), encoding="utf-8")
    monkeypatch.setattr(ss, "DIGESTS", fake)

    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ss.check()
    # The only reds we tolerate here are the ones that pre-date this check (no policy empty etc.)
    out = buf.getvalue()
    assert "rules_captured_at" not in out, out


def test_the_stack_needs_no_account_and_no_secret(tmp_path, monkeypatch):
    """The whole stack is local: Trivy, Syft, Grype and Semgrep run from pinned images, and no
    scanner is behind a token — so no run is ever skipped for a missing credential."""

    # Given the shipped tool set
    # Then  every tool is one of the local scanners, and there is no opt-in SaaS set
    assert ss.TOOLS == ("trivy", "grype", "semgrep"), ss.TOOLS
    assert ss.ALL_TOOLS == ("syft",) + ss.TOOLS
    assert not hasattr(ss, "OPTIONAL_TOOLS")

    # And   the whole stack's images are recorded by digest-verified entries — one per tool,
    # Syft's own included (issue #746 closed the no-image carve-out)
    assert set(ss.digests()) == {"trivy", "grype", "semgrep", "syft"}

    # And   Syft runs from its OWN image: no --entrypoint override on another tool's image
    monkeypatch.setattr(ss, "ensure_image_for", lambda ref: ref)
    calls = []
    monkeypatch.setattr(ss.subprocess, "run", lambda cmd, **kw: calls.append(cmd) or type("R", (), {"returncode": 0})())
    assert ss.scan("syft") == 0
    assert "--entrypoint" not in calls[-1]
    assert any("llgenie/syft:" in item for item in calls[-1]), calls[-1]


def test_an_unknown_tool_is_refused():
    """An unknown tool id fails by name instead of silently scanning nothing."""

    # Given an id that is not in the stack
    # When  a scan is asked for it
    try:
        ss.scan("gitleaks")
    except SystemExit as exc:
        # Then  it exits non-zero naming what IS known, and never runs a scanner
        assert "unknown tool" in str(exc) and "grype" in str(exc), str(exc)
    else:
        raise AssertionError("an unknown tool was accepted")


# ---------------------------------------------------------------------------
# Live freshness (issue #2709): pins are compared against what the Wolfi x86_64 index publishes
# TODAY, not against the frozen SCANNER_BASELINE dict. Hermetic: every test below calls the pure
# `_evaluate_freshness`/`_index_from_snapshot` seam with fixture text and cannot be traced to the
# fetch (issue #1067). The dispatcher's live reach sits behind `@pytest.mark.network` tests.
# ---------------------------------------------------------------------------

FRESHNESS_PINS = {"trivy": "0.70.0-r5", "grype": "0.121.2-r1", "semgrep": "1.165.0-r0",
                  "syft": "1.57.0-r1"}


def _stanza(name: str, version: str, age_days: int) -> str:
    """One APKINDEX stanza for `name` built `age_days` ago."""
    epoch = int(time.time() - age_days * 86400)
    return (f"C:Q1234=\nP:{name}\nV:{version}\nA:x86_64\nT:\nS:1\nI:1\nO:1\nc:abc123\n"
            f"d:dep\nF:\nn:{name}\nt:{epoch} 1000")


def _freshness_env(tmp_path, monkeypatch, index_text: str) -> None:
    """Point the comparison at fixture digests (every compared package, Syft included — its pin
    comes from its own entry since issue #746) and a local index."""
    digests = {tool: {"version": ver, "tag": ver, "ref": f"img:{ver}",
                      "image_digest": "sha256:" + "0" * 64}
               for tool, ver in FRESHNESS_PINS.items()}
    monkeypatch.setattr(ss, "digests", lambda: digests)
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    monkeypatch.setattr(ss, "REPO", repo)
    snapshot = tmp_path / "APKINDEX"
    snapshot.write_text(index_text, encoding="utf-8")
    monkeypatch.setenv("WOLFI_APKINDEX", str(snapshot))


def test_the_grace_window_is_declared_and_pinned_by_a_test(tmp_path):
    """The grace is a named constant with a value a reader can defend (issue #2709)."""

    # Given  the live comparison's published knobs
    # When   a test reads them
    # Then   the grace is 7 days and the index is Wolfi's official x86_64 one
    assert ss.FRESHNESS_GRACE_DAYS == 7
    assert ss.WOLFI_INDEX_URL.startswith("https://packages.wolfi.dev/os/x86_64/")
    assert "syft" in ss.FRESHNESS_PACKAGES  # syft is compared from its own image entry


def test_fresh_pins_pass_and_name_the_index_they_measured(tmp_path, monkeypatch, capsys):
    """Every pin equals the newest published build: green, printing the index source."""

    # Given an index whose newest build per package equals each pin
    index = "\n\n".join(_stanza(t, v, 1) for t, v in FRESHNESS_PINS.items())
    _freshness_env(tmp_path, monkeypatch, index)

    # When  the live comparison runs on the pure evaluation seam
    rc = ss._evaluate_freshness(index, "committed fixture")
    out = capsys.readouterr().out

    # Then  it passes and prints the source it measured against
    assert rc == 0, out
    assert "measured against committed fixture" in out and "OK" in out


def test_a_pin_lagging_past_the_grace_window_fails_naming_the_delta(tmp_path, monkeypatch, capsys):
    """A lag that predates the grace window is a failure, naming package/pin/live-newest."""

    # Given grype and syft have published newer builds 30 days ago while the pins lag
    index = "\n\n".join([
        _stanza("trivy", "0.70.0-r5", 1),
        _stanza("semgrep", "1.165.0-r0", 1),
        _stanza("grype", "0.121.2-r1", 1),
        _stanza("grype", "0.121.3-r2", 30),
        _stanza("syft", "1.57.0-r1", 1),
        _stanza("syft", "1.57.1-r2", 30),
    ])
    _freshness_env(tmp_path, monkeypatch, index)

    # When  the live comparison runs on the pure evaluation seam
    rc = ss._evaluate_freshness(index, "committed fixture")
    out = capsys.readouterr().out

    # Then  it fails, and each delta names package, pinned version and the live newest
    assert rc == 1, out
    assert "grype: pinned 0.121.2-r1 but Wolfi published 0.121.3-r2" in out
    assert "syft: pinned 1.57.0-r1 but Wolfi published 1.57.1-r2" in out


def test_a_lag_inside_the_grace_window_passes_and_is_reported(tmp_path, monkeypatch, capsys):
    """Wolfi republishes faster than the repo chases: a fresh lag is printed, not red."""

    # Given grype's newer build was published 2 days ago (inside the 7d grace)
    index = "\n\n".join([
        _stanza("trivy", "0.70.0-r5", 1),
        _stanza("semgrep", "1.165.0-r0", 1),
        _stanza("grype", "0.121.2-r1", 1),
        _stanza("grype", "0.121.3-r2", 2),
        _stanza("syft", "1.57.0-r1", 1),
    ])
    _freshness_env(tmp_path, monkeypatch, index)

    # When  the live comparison runs on the pure evaluation seam
    rc = ss._evaluate_freshness(index, "committed fixture")
    out = capsys.readouterr().out

    # Then  the run passes and the lag is visible in the output
    assert rc == 0, out
    assert "grype: pinned 0.121.2-r1 lags 0.121.3-r2" in out and "grace" in out


def test_a_pinned_package_absent_from_the_index_fails_loudly(tmp_path, monkeypatch, capsys):
    """An unresolvable pin is never a silent pass."""

    # Given the index carries no grype package at all
    index = "\n\n".join([_stanza(t, v, 1) for t, v in FRESHNESS_PINS.items() if t != "grype"])
    _freshness_env(tmp_path, monkeypatch, index)

    # When  the live comparison runs on the pure evaluation seam
    rc = ss._evaluate_freshness(index, "committed fixture")
    out = capsys.readouterr().out

    # Then  it fails naming the package and the reason
    assert rc == 1, out
    assert "grype" in out and "never a silent pass" in out


def test_an_unreadable_index_snapshot_is_not_a_verdict(tmp_path):
    """A named-but-missing snapshot file is a loud failure, never a green by default."""

    # Given a snapshot path that does not exist
    missing = tmp_path / "APKINDEX.missing"

    # When  the snapshot seam is asked for it
    # Then  it refuses (SystemExit) rather than passing
    with pytest.raises(SystemExit) as got:
        ss._index_from_snapshot(missing)
    assert "does not exist" in str(got.value)


@pytest.mark.network
def test_scanner_freshness_prefers_the_named_snapshot_and_never_fetches(tmp_path, monkeypatch,
                                                                         capsys):
    """The CLI dispatcher honours `WOLFI_APKINDEX`: with a snapshot present the comparison runs
    with no network at all. Marked `network` because the dispatcher's code graph contains the
    live fetch (issue #1067), even though this test never reaches it."""

    # Given a named snapshot whose builds match every pin
    index = "\n\n".join(_stanza(t, v, 1) for t, v in FRESHNESS_PINS.items())
    _freshness_env(tmp_path, monkeypatch, index)  # sets WOLFI_APKINDEX to a written snapshot

    # When  the CLI dispatcher runs
    rc = ss.scanner_freshness()
    out = capsys.readouterr().out

    # Then  it measured against the snapshot, not the wire
    assert rc == 0, out
    assert "measured against local snapshot" in out


@pytest.mark.network
def test_the_live_wolfi_index_carries_every_compared_package():
    """One real fetch proves the live lane is grounded: the index parses and carries every
    package the comparison pins against. No verdict is asserted — pins may legitimately lag."""

    # Given Wolfi's live x86_64 index, fetched once
    text = ss._fetch_wolfi_index()

    # When  it is parsed with the same parser the gate uses
    index = ss._wolfi_stanzas(text)

    # Then  every compared package resolves to at least one dated build
    for package in ss.FRESHNESS_PACKAGES:
        assert index.get(package), f"live Wolfi index carries no `{package}` package"
        _, epoch = max(index[package], key=lambda b: b[0])
        assert epoch, f"live build for {package} carries no publish timestamp"


def test_the_offline_check_gate_stays_network_free(tmp_path):
    """`check` is hermetic: the live Wolfi fetch lives ONLY in the freshness step (issue #2709)."""

    # Given the shipped script source
    source = (REPO / "scripts" / "security_scan.py").read_text(encoding="utf-8")
    start = source.index("def check() -> int:")
    end = source.index("def main(argv")
    check_body = source[start:end]

    # When  the offline check's body is read
    # Then  it contains no Wolfi fetch and no freshness call
    assert "wolfi" not in check_body.lower()
    assert "urlopen" not in check_body and "scanner_freshness" not in check_body


def test_the_scan_lane_wires_the_live_comparison_after_the_scans_never_before_the_uploads(tmp_path):
    """security-scan.yml runs the comparison, captures it, and raises it only as the LAST step."""

    # Given the lane's workflow and the Makefile seam
    workflow = (REPO / ".github" / "workflows" / "security-scan.yml").read_text(encoding="utf-8")
    mk = (REPO / "mk" / "security.mk").read_text(encoding="utf-8")

    # When  they are read
    # Then  the step exists with an id and capture, the last step raises its outcome too,
    #       and the Makefile routes it through the script
    assert "id: freshness" in workflow and "continue-on-error: true" in workflow
    assert "run: make scanner-freshness" in workflow
    assert "steps.freshness.outcome == 'failure'" in workflow
    assert "python3 scripts/security_scan.py freshness" in mk
# Published-image scans (issue #2706): the runtime package set the product SHIPS
# ---------------------------------------------------------------------------

IMAGE_REF = "ghcr.io/asimov-agent/llgenie/llama-cpp:deadbeef-cuda@sha256:" + "ab" * 32


def test_an_image_scan_target_without_a_digest_is_refused(monkeypatch):
    """A target named only by a tag is refused: a scan must be able to name the manifest it judged
    (issue #2609's rule, turned onto the scan target — issue #2706)."""

    # Given a recorder standing in for the container runs
    calls = []
    monkeypatch.setattr(ss, "_run", lambda *a, **k: calls.append(a) or 0)

    # When  an undigested image ref is asked for
    try:
        ss.scan_image("ghcr.io/asimov-agent/llgenie/agent:latest", slug="agent")
    except SystemExit as exc:
        # Then  it is refused by name and no scanner ever ran
        assert "digest" in str(exc), str(exc)
        assert calls == []
    else:
        raise AssertionError("an undigested image target was accepted")


def test_an_image_scan_runs_the_three_stage_shape_against_the_digest(tmp_path, monkeypatch):
    """Trivy image + Syft SBOM + Grype-on-that-SBOM, all three addressed by digest, all writing
    into the reports dir mounted for the scan (issue #2706)."""

    # Given the docker stub answering the pinned scanner images, and a reports dir to mount
    log = _docker_stub(tmp_path, monkeypatch, pull_ok=True, inspect_ok=True)
    monkeypatch.setenv("DOCKER_STUB_RUN", "1")  # the `docker run` of each scanner exits 0
    reports = tmp_path / "reports"
    monkeypatch.setattr(ss, "REPORTS", reports)

    # When  the published image is scanned
    rc = ss.scan_image(IMAGE_REF, slug="agent")

    # Then  all three scanner runs ran, each carrying the exact digest-pinned target
    assert rc == 0
    runs = [json.loads(l) for l in log.read_text().splitlines() if json.loads(l)[0] == "run"]
    assert len(runs) == 3, runs
    for argv in runs:
        # the mount is the reports dir (writable), not the checkout: the target is a registry ref
        assert f"{reports.resolve()}:/reports:rw" in argv
        assert ":/work" not in " ".join(argv)
    # trivy and Syft carry the digest-pinned target itself; Grype reads the SBOM Syft wrote
    target_runs = [a for a in runs if IMAGE_REF in a]
    assert len(target_runs) == 2, runs
    kinds = {" ".join(a) for a in runs}
    assert any("image --severity" in k and " --scanners vuln " in f" {k} " for k in kinds), kinds
    assert any("cyclonedx-json=/reports/image-agent.cdx.json" in k for k in kinds), kinds
    assert any("sbom:/reports/image-agent.cdx.json" in k for k in kinds), kinds

    # And   the exact ref scanned is recorded so `findings()` can name the image
    meta = json.loads((reports / "image-agent.meta.json").read_text(encoding="utf-8"))
    assert meta["ref"] == IMAGE_REF


def test_scan_targets_are_pinned_to_the_digest_the_registry_serves(tmp_path, monkeypatch):
    """An engine entry resolves to its CURRENT pinned tag and every target gets the index digest
    the registry serves for it — the allow-list never carries a stale digest literal (issue #2706)."""

    # Given a manifest with one engine entry and one plain ref, and stubs for both resolution seams
    manifest = {"images": [
        {"name": "llama-cpp-cuda", "engine": "llama.cpp", "variant": "cuda"},
        {"name": "agent", "ref": "ghcr.io/asimov-agent/llgenie/agent:latest"},
    ]}
    monkeypatch.setattr(ss, "_resolve_engine_ref",
                        lambda engine, variant: f"ghcr.io/x/llama-cpp:hash1234-{variant}")
    monkeypatch.setattr(ss, "registry_manifest_digests",
                        lambda ref: {"index": "sha256:" + "cd" * 32})

    # When  the targets are resolved
    targets = ss.resolve_scan_targets(manifest)

    # Then  each slug maps to its ref@sha256:<64 hex> — no target leaves undigested
    assert [slug for slug, _ in targets] == ["llama-cpp-cuda", "agent"]
    for _, ref in targets:
        assert re.fullmatch(r".*@sha256:[0-9a-f]{64}", ref), ref


def test_an_unpublished_image_fails_the_lane_instead_of_being_skipped(tmp_path, monkeypatch):
    """An allow-list entry the registry has no digest for is a hard failure, never a silent skip
    (issue #2706): a scan lane that quietly skipped unpublished cells proves nothing."""

    # Given a manifest entry whose image the registry does not serve
    manifest = {"images": [{"name": "ghost", "ref": "ghcr.io/x/ghost:latest"}]}
    monkeypatch.setattr(ss, "registry_manifest_digests", lambda ref: {})

    # When  the lane resolves its targets
    try:
        ss.resolve_scan_targets(manifest)
    except SystemExit as exc:
        # Then  the lane says so, naming the ref
        assert "no index digest" in str(exc) and "ghost" in str(exc), str(exc)
    else:
        raise AssertionError("an unpublished image was skipped instead of failing the lane")


def test_image_reports_flow_through_findings_tagged_with_the_exact_image(tmp_path):
    """`image-*.trivy.json` / `image-*.grype.json` are read by the SAME normalisers and every
    finding names the `ref@digest` recorded in its meta file (issue #2706)."""

    # Given image reports and their meta companion, but no tree reports
    d = _reports(tmp_path, **{"image-agent.trivy": TRIVY_HIGH, "image-agent.grype": GRYPE_ONE})
    (d / "image-agent.meta.json").write_text(json.dumps({"ref": IMAGE_REF}), encoding="utf-8")

    # When  findings are normalized
    items = ss.findings(d)

    # Then  both sources flow through, each tagged with the exact image it was seen in
    assert len(items) == 2, items
    assert {i["source"] for i in items} == {"trivy", "grype"}
    for item in items:
        assert item.get("image") == IMAGE_REF, item


def test_an_image_finding_is_gated_by_the_same_policy(tmp_path):
    """A HIGH finding inside a published image gates a full-mode run and stays report-only for a
    PR event — the pipeline does not distinguish an image finding from a tree finding (issue #2706)."""

    # Given only an image report with a HIGH vulnerability that has a fix
    d = _reports(tmp_path, **{"image-agent.trivy": TRIVY_HIGH})
    (d / "image-agent.meta.json").write_text(json.dumps({"ref": IMAGE_REF}), encoding="utf-8")
    items = ss.findings(d)

    # When  the policy modes decide
    # Then  full mode gates on it, pr mode records it
    assert ss.blocking(items, POLICY, "full") != []
    assert ss.blocking(items, POLICY, "pr") == []


def test_image_meta_survives_a_mid_scan_failure(tmp_path, monkeypatch):
    """The record of WHICH image is being scanned exists before any scanner runs, so a stage that
    dies mid-scan cannot leave its reports unattributed (issue #3036, measured on run 45190665275:
    trivy wrote `image-agent.trivy.json`, Syft refused its digest, and the finding reached the
    tracker as a Python dependency issue, #3025)."""

    # Given a reports dir, and a container runner that dies at the SECOND stage after the first
    # one wrote its report
    reports = tmp_path / "reports"
    monkeypatch.setattr(ss, "REPORTS", reports)
    calls = []

    def fake_run(argv, image, volumes=None):
        calls.append(image)
        if "syft" in image:
            raise SystemExit("[security-scan] ghcr.io/asimov-agent/llgenie/syft:1844da087d23 "
                             "names no digest the registry serves")  # the #2609 refusal shape
        if "trivy" in image:
            (reports / "image-agent.trivy.json").write_text(json.dumps(TRIVY_HIGH), encoding="utf-8")
        return 0

    monkeypatch.setattr(ss, "_run", fake_run)

    # When  the published image is scanned
    try:
        ss.scan_image(IMAGE_REF, slug="agent")
    except SystemExit as exc:
        assert "syft" in str(exc), str(exc)
    else:
        raise AssertionError("the scan did not die at the Syft stage")

    # Then  the image record is there anyway, naming the exact ref that was being scanned
    meta = json.loads((reports / "image-agent.meta.json").read_text(encoding="utf-8"))
    assert meta["ref"] == IMAGE_REF
    assert len(calls) == 2, calls  # trivy ran, Syft is where it died
    assert not any("grype" in c for c in calls), calls  # the third stage never ran

    # And   the report the dead scan left behind is still attributed to that image
    items = ss.findings(reports)
    assert items, (reports / "image-agent.trivy.json").read_text()
    for item in items:
        assert item.get("image") == IMAGE_REF, item


def test_an_image_report_without_its_meta_fails_the_run(tmp_path):
    """An image report whose meta companion is gone is a hard failure, never an untagged finding:
    unattributed is what made an agent-image Go module read as a Python dependency (issue #3036)."""

    # Given an image trivy report with no `image-<slug>.meta.json` beside it
    d = _reports(tmp_path, **{"image-agent.trivy": TRIVY_HIGH})

    # When  the lane reads its reports
    try:
        items = ss.findings(d)
    except SystemExit as exc:
        # Then  the run refuses, naming the report and the missing record
        assert "image-agent.meta.json" in str(exc) and "attributed" in str(exc), str(exc)
        assert "#3036" in str(exc), str(exc)
    else:
        raise AssertionError(f"an unattributed image report was read as findings: {items}")


def test_an_image_record_that_names_no_ref_fails_the_lane(tmp_path):
    """A meta file that exists but names no ref attributes nothing (issue #3036)."""

    # Given the report plus a meta companion with an empty ref
    d = _reports(tmp_path, **{"image-agent.grype": GRYPE_ONE})
    (d / "image-agent.meta.json").write_text(json.dumps({"ref": ""}), encoding="utf-8")

    # When  the lane reads its reports
    try:
        ss.findings(d)
    except SystemExit as exc:
        assert "names no ref" in str(exc), str(exc)
    else:
        raise AssertionError("an image record without a ref was accepted")


def test_image_owner_names_the_allow_list_entry_and_its_owner(monkeypatch):
    """A finding inside a published image is fixed by the owner named in `containers/scanned-images
    .json`, so the filing layer must be able to find that entry from the digest-pinned ref it
    scanned — plain refs by name, engine entries through the same resolution the scan used
    (issue #3036)."""

    # Given an allow-list with one plain-ref entry and one engine+variant entry
    manifest = {"images": [
        {"name": "agent", "ref": "ghcr.io/asimov-agent/llgenie/agent:latest",
         "owner": "containers/agent/Dockerfile"},
        {"name": "llama-cpp-cuda", "engine": "llama.cpp", "variant": "cuda",
         "owner": "containers/engines/params/llama.cpp.json"},
    ]}
    monkeypatch.setattr(ss, "_resolve_engine_ref",
                        lambda engine, variant: f"ghcr.io/asimov-agent/llgenie/llama-cpp:20260101-{variant}")

    # When  each scanned ref@digest is asked for its owner
    agent = ss.image_owner("ghcr.io/asimov-agent/llgenie/agent:latest@sha256:" + "ab" * 32, manifest)
    engine = ss.image_owner("ghcr.io/asimov-agent/llgenie/llama-cpp:20260101-cuda@sha256:"
                            + "cd" * 32, manifest)

    # Then  each maps to its entry (the digest is what the scan adds, not what the manifest names)
    assert agent and agent["owner"] == "containers/agent/Dockerfile", agent
    assert engine and engine["name"] == "llama-cpp-cuda", engine

    # And   a ref the allow-list does not name has no owner, and neither has an empty ref
    assert ss.image_owner("ghcr.io/example/other:1@sha256:" + "ef" * 32, manifest) is None
    assert ss.image_owner("", manifest) is None

    # And   against the shipped allow-list, the agent image names its Dockerfile
    shipped = next(e for e in ss.scanned_images()["images"] if e.get("name") == "agent")
    found = ss.image_owner(shipped["ref"] + "@sha256:" + "ab" * 32)
    assert found and found["owner"].startswith("containers/agent/Dockerfile"), found


def test_the_owner_roster_covers_every_published_cell(monkeypatch):
    """Every engine x variant the publish lane builds has an owner file, so a finding inside a
    publish-scanned image names something a reviewer can change (issue #4985). The roster is an
    ownership map, not the scan allow-list: coverage (#3157) still counts only real scans."""

    # Given  the shipped roster and the published matrix
    manifest = ss.scanned_images()
    published = ss.published_cells()

    # Then  every published cell has an owner entry naming a file that exists, and nothing is missing
    assert ss.roster_gaps() == [], ss.roster_gaps()
    roster = ss.owner_roster(manifest)
    assert set(roster) == set(published), (set(published) - set(roster), set(roster) - set(published))
    for engine, variant in published:
        owner = roster[(engine, variant)]["owner"].split(" ", 1)[0]
        assert (ss.REPO / owner).is_file(), f"{engine}/{variant} owner {owner} does not exist"

    # And   the scan allow-list keeps its meaning: it is a subset of the roster, not the roster
    scanned = {(e["engine"], e["variant"]) for e in manifest["images"] if e.get("engine")}
    assert scanned <= set(roster), scanned - set(roster)

    # When  a cell is dropped from the roster, or its owner names a file not in the tree
    monkeypatch.setattr(ss, "scanned_images", lambda: {
        "images": manifest["images"],
        "owners": [{"engine": "ollama", "variant": "cpu", "owner": "containers/nope/Dockerfile.cpu"}],
    })
    gaps = ss.roster_gaps()
    assert any("ollama/cpu: owner names containers/nope/Dockerfile.cpu" in g for g in gaps), gaps
    assert any("no owners entry" in g for g in gaps), gaps
    assert ss.check_roster() == 1


def test_image_owner_falls_back_to_the_roster_for_publish_scanned_images(monkeypatch):
    """A finding filed from a publish-time artifact (#3157) has no allow-list entry, so the owner
    must come from the roster rather than read as 'names no owner yet' (issue #4985)."""

    # Given  an allow-list that scans only one cell and a roster that owns two
    manifest = {"images": [{"name": "llama-cpp-cuda", "engine": "llama.cpp", "variant": "cuda",
                            "owner": "containers/engines/params/llama.cpp.json"}],
                "owners": [{"engine": "llama.cpp", "variant": "cuda", "owner": "a-existing-file"},
                           {"engine": "surogate", "variant": "cuda", "owner": "b-roster-file"}]}
    monkeypatch.setattr(ss, "_resolve_engine_ref",
                        lambda engine, variant: f"ghcr.io/asimov-agent/llgenie/llama-cpp:20260101-{variant}")

    # When  the allow-list entry and a roster-only ref are both asked for their owner
    listed = ss.image_owner("ghcr.io/asimov-agent/llgenie/llama-cpp:20260101-cuda@sha256:" + "ab" * 32,
                            manifest)
    roster = ss.image_owner("ghcr.io/asimov-agent/llgenie/surogate:3b8d8789-f617e205-cuda@sha256:"
                            + "ab" * 32, manifest)

    # Then  the allow-list entry wins where it exists, and the roster answers where it does not
    assert listed is not None and listed["owner"] == "containers/engines/params/llama.cpp.json", listed
    assert roster is not None and roster["owner"] == "b-roster-file", roster

    # And   against the shipped roster, the three images measured in issue #4985 name their Dockerfile
    for ref, expected in (("surogate:3b8d8789-f617e205-cuda", "surogate/Dockerfile.cuda"),
                          ("freetoken:94938a6a-09b4bc0a-rocm", "freetoken/Dockerfile.rocm"),
                          ("edge0:31cd70cf-c338c096-cuda", "edge0/Dockerfile.cuda")):
        found = ss.image_owner(f"ghcr.io/asimov-agent/llgenie/{ref}")
        assert found and expected in found["owner"], (ref, found)
    assert ss.image_owner("ghcr.io/example/other:1@sha256:" + "ef" * 32, manifest) is None


def test_check_refuses_an_empty_or_ill_formed_allow_list(tmp_path, monkeypatch):
    """The gate that prevents the silent skip (issue #2706): no manifest, an empty allow-list, an
    engine entry without a variant, or a missing fixture declaration all red `check`."""

    manifest = tmp_path / "scanned-images.json"
    monkeypatch.setattr(ss, "SCANNED_IMAGES", manifest)

    def write(payload: dict) -> int:
        manifest.write_text(json.dumps(payload), encoding="utf-8")
        return ss.check()

    # Given/Then each broken shape reds the gate on its own problem
    assert write({"images": [], "fixture": {"name": "fx", "ref": "r"}}) == 1          # empty list
    assert write({"images": [{"name": "e", "engine": "llama.cpp"}],
                  "fixture": {"name": "fx", "ref": "r"}}) == 1                        # no variant
    assert write({"images": [{"name": "e", "ref": "ghcr.io/x/y:tag"}]}) == 1          # no fixture
    assert write({"images": [{"name": "bad name", "ref": "ghcr.io/x/y:tag"}],
                  "fixture": {"name": "fx", "ref": "r"}}) == 1                        # bad slug


def test_the_committed_allow_list_and_both_lane_wirings_exist():
    """The real tree: the allow-list names at least one image and a fixture, BOTH lanes carry their
    scan step, and every engine entry resolves to a pinned GHCR ref (issue #2706)."""

    # Given the committed manifest and the two workflows
    manifest = json.loads((REPO / "containers" / "scanned-images.json").read_text(encoding="utf-8"))
    security_lane = (REPO / ".github" / "workflows" / "security-scan.yml").read_text(encoding="utf-8")
    engine_lane = (REPO / ".github" / "workflows" / "engine-build.yml").read_text(encoding="utf-8")

    # When  they are read for the lane's hard requirements
    # Then  the allow-list is non-empty, the fixture is declared, and each lane carries its step
    assert manifest.get("images"), manifest
    assert (manifest.get("fixture") or {}).get("ref"), manifest
    assert "make security-scan-images" in security_lane
    assert "make security-scan-fixture" in security_lane
    assert "make security-scan-published" in engine_lane

    # And   BOTH halves of the publish handoff are wired, and the scan itself was not weakened
    #       (issue #3157): a cell uploads its reports, the daily lane folds them and asserts
    #       coverage, and the publish scan still continues on error rather than reding a cell.
    assert "published-scan-" in engine_lane
    assert "make security-published-reports" in security_lane
    assert "make security-scan-coverage" in security_lane
    published_scan_step = next((block for block in re.split(r"(?m)^      - name:", engine_lane)
                                if "make security-scan-published" in block), "")
    assert "continue-on-error: true" in published_scan_step

    # And   every engine entry resolves through the pinned params to a registry ref
    for entry in manifest["images"]:
        if entry.get("engine"):
            ref = ss._resolve_engine_ref(entry["engine"], entry["variant"])
            assert ref.startswith("ghcr.io/asimov-agent/llgenie/"), ref


def test_check_asserts_its_own_enforcement_path(tmp_path, monkeypatch):
    """Issue #3347: the gate that certifies the published-image handoff must also see the steps
    that produce the reports, apply the policy and red the run. Deleting any one reds `check` and
    names the absent step; adding an unrelated step keeps it green (SUBSET, not an exact list).
    """
    import io
    from contextlib import redirect_stdout

    source = (REPO / ".github/workflows/security-scan.yml").read_text(encoding="utf-8")
    lines = source.splitlines(keepends=True)
    workflow = tmp_path / "security-scan.yml"
    monkeypatch.setattr(ss, "WORKFLOW", workflow)

    def run(body):
        workflow.write_text(body, encoding="utf-8")
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = ss.check()
        return rc, buf.getvalue()

    def drop_step(name_needle):
        start = next(i for i, l in enumerate(lines)
                     if l.startswith("      - name:") and name_needle in l)
        end = next((i for i in range(start + 1, len(lines))
                    if lines[i].startswith("      - name:")), len(lines))
        return "".join(lines[:start] + lines[end:])

    # Given/Then the unmodified workflow is green
    rc, out = run(source)
    assert rc == 0, out

    # And   a newly added, unrelated step does not red it (subset assertion, not equality)
    extra = source.replace(
        "      - name: make security-scan-all (or one tool from the dispatch input)",
        "      - name: an unrelated housekeeping step\n        run: echo hi\n"
        "      - name: make security-scan-all (or one tool from the dispatch input)",
    )
    assert "unrelated housekeeping step" in extra
    rc, out = run(extra)
    assert rc == 0, out

    # When  each enforcement step is deleted
    for name_needle, missing_needle in (
        ("make security-scan-all", "make security-scan-all"),
        ("make security-verdict", "make security-verdict"),
        ("Hand the verdict to the run's exit code", "steps.verdict.outcome == 'failure'"),
    ):
        # Then  the gate reds, names the absent step and cites the issue
        body = drop_step(name_needle)
        assert f"- name: {name_needle}" not in body, name_needle
        rc, out = run(body)
        assert rc == 1, out
        assert missing_needle in out, out
        assert "3347" in out, out

    # And   losing only the raise (step still present) also reds — a captured outcome with no
    #       `exit 1` is a gated verdict that stays green
    no_raise = source.replace("          exit 1\n", "          echo 'no raise'\n")
    assert "echo 'no raise'" in no_raise
    rc, out = run(no_raise)
    assert rc == 1, out
    assert "exit 1" in out, out


def test_check_sees_deleted_published_handoff_steps(tmp_path, monkeypatch):
    """Issue #3418: three handoff steps were asserted by substring (and the filing step not at
    all), so deleting a step while the flow comment still named it kept `check()` green. Each
    deletion now reds the gate, names the command and cites its owning issue.
    """
    import io
    from contextlib import redirect_stdout

    source = (REPO / ".github/workflows/security-scan.yml").read_text(encoding="utf-8")
    lines = source.splitlines(keepends=True)
    workflow = tmp_path / "security-scan.yml"
    monkeypatch.setattr(ss, "WORKFLOW", workflow)

    def run(body):
        workflow.write_text(body, encoding="utf-8")
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = ss.check()
        return rc, buf.getvalue()

    def drop_step(name_needle):
        start = next(i for i, l in enumerate(lines)
                     if l.startswith("      - name:") and name_needle in l)
        end = next((i for i in range(start + 1, len(lines))
                    if lines[i].startswith("      - name:")), len(lines))
        return "".join(lines[:start] + lines[end:])

    # Given the unmodified workflow
    rc, out = run(source)

    # Then the gate is green
    assert rc == 0, out

    # When each handoff step is deleted while its name still survives in the flow comment
    for target, owner in (
        ("security-scan-images", "2706"),
        ("security-published-reports", "3157"),
        ("security-scan-coverage", "3157"),
        ("security-issues", "3418"),
    ):
        body = drop_step(f"make {target}")

        # Then the comment mention remains but the executed command is gone
        assert f"- name: make {target} (" not in body, target
        assert target in body, target
        rc, out = run(body)
        assert rc == 1, out
        assert f"`make {target}`" in out, out
        assert owner in out, out
        assert "3418" in out, out


def test_unrelated_step_and_comment_do_not_red_the_handoff_gate(tmp_path, monkeypatch):
    """Issue #3418: the handoff presence checks are SUBSET assertions, not an exact roster —
    adding a step, or a comment that names a required target, must stay green.
    """
    import io
    from contextlib import redirect_stdout

    source = (REPO / ".github/workflows/security-scan.yml").read_text(encoding="utf-8")
    workflow = tmp_path / "security-scan.yml"
    monkeypatch.setattr(ss, "WORKFLOW", workflow)

    def run(body):
        workflow.write_text(body, encoding="utf-8")
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = ss.check()
        return rc, buf.getvalue()

    # Given an added unrelated step and a mention-only comment naming two required targets
    extra = source.replace(
        "      - name: make security-scan-all (or one tool from the dispatch input)",
        "      - name: an unrelated housekeeping step\n        run: echo hi\n"
        "      # mention-only: make security-issues and make security-published-reports\n"
        "      - name: make security-scan-all (or one tool from the dispatch input)",
    )
    assert "unrelated housekeeping step" in extra

    # When the gate reads it
    rc, out = run(extra)

    # Then the SUBSET assertion stays green
    assert rc == 0, out


def _fixture_manifest(tmp_path, monkeypatch) -> dict:
    """A manifest whose fixture slug/ref the fixture step will use, with the registry stubbed."""
    manifest = {"images": [{"name": "agent", "ref": "ghcr.io/x/agent:latest"}],
                "fixture": {"name": "fx", "ref": "docker.io/library/alpine:3.15.1"}}
    path = tmp_path / "scanned-images.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(ss, "SCANNED_IMAGES", path)
    monkeypatch.setattr(ss, "registry_manifest_digests",
                        lambda ref: {"index": "sha256:" + "ef" * 32})
    monkeypatch.setattr(ss, "REPORTS", tmp_path / "reports")
    return manifest


def test_the_fixture_fails_loudly_when_it_proves_nothing(tmp_path, monkeypatch):
    """A known-vulnerable image the scanners produce no report for is a BROKEN PROOF and exits
    non-zero — never a clean green (issue #2706)."""

    # Given the fixture manifest and a container run that writes no reports at all
    _fixture_manifest(tmp_path, monkeypatch)
    monkeypatch.setattr(ss, "_run", lambda *a, **k: 0)

    # When  the fixture step runs
    rc = ss.scan_image_fixture()

    # Then  the proof failing is the step failing
    assert rc == 1


def test_the_fixture_proves_the_image_scan_path_end_to_end(tmp_path, monkeypatch):
    """With the fixture's reports present (the shape the real scan writes), the step normalizes
    them through `findings()` and passes — the loud AC proof (issue #2706)."""

    # Given the fixture manifest, a stubbed run, and the reports a real run would have written
    _fixture_manifest(tmp_path, monkeypatch)
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "image-fx.trivy.json").write_text(json.dumps(TRIVY_HIGH), encoding="utf-8")
    (reports / "image-fx.meta.json").write_text(
        json.dumps({"ref": "docker.io/library/alpine:3.15.1@sha256:" + "ef" * 32}), encoding="utf-8")
    monkeypatch.setattr(ss, "_run", lambda *a, **k: 0)

    # When  the fixture step runs
    rc = ss.scan_image_fixture()

    # Then  the finding proves the path and the step passes
    assert rc == 0


# --- published-image scan coverage (issue #3157) -----------------------------------------------
# A published engine image whose scan never reaches the tracker is an UNMEASURED artifact. These
# tests hold the two load-bearing properties: the assertion is a SUBSET (adding an engine needs no
# test edit), and a NEGATIVE CONTROL proves the pre-fix class of gap is actually caught.


def test_a_failed_publish_scan_is_reported_unscanned_not_silent(tmp_path, monkeypatch, capsys):
    """Issue #5062: a publish cell whose scan step FAILED is neither counted as scanned nor left
    a silent MISSING — the census names it UNSCANNED with its cause."""
    monkeypatch.setattr(ss, "published_cells", lambda: [("sglang", "cuda"), ("llama.cpp", "cuda")])
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "published-scan-sglang-cuda.meta.json").write_text(json.dumps({
        "engine": "sglang", "variant": "cuda", "status": "scan-failed",
        "error": "trivy hiccup (issue #5062)"}), encoding="utf-8")
    monkeypatch.setattr(ss, "REPORTS", reports)

    cov = ss.coverage(reports=reports, manifest={"images": []})
    assert ("sglang", "cuda") not in cov["scanned"]
    assert cov["unscanned"] == {("sglang", "cuda"): "trivy hiccup (issue #5062)"}

    rc = ss.check_coverage()
    printed = capsys.readouterr().out
    assert rc == 1, "an unscanned published cell never greens the gate"
    assert "UNSCANNED: sglang/cuda (scan failed: trivy hiccup" in printed
    assert "MISSING: sglang/cuda" not in printed


def _dated(days: int) -> str:
    return (datetime.date.today() - datetime.timedelta(days=days)).isoformat() + "T00:00:00Z"


def test_the_census_prints_when_each_published_cell_was_measured(tmp_path, monkeypatch, capsys):
    """Issue #5868: a covered count that hides its own dates is not a measurement.

    Given a reports dir whose publish metas carry their scan dates
    When  the coverage census prints
    Then  every published cell names the date its report was last measured
    """
    monkeypatch.setattr(ss, "published_cells", lambda: [("llama.cpp", "cuda"), ("ollama", "rocm")])
    reports = tmp_path / "reports"
    reports.mkdir()
    for engine, variant, day in (("llama.cpp", "cuda", 4), ("ollama", "rocm", 12)):
        (reports / f"published-scan-{engine}-{variant}.meta.json").write_text(json.dumps({
            "engine": engine, "variant": variant, "scanned_at": _dated(day),
            "ref": "ghcr.io/x/" + engine + ":tag@sha256:" + "ab" * 32}), encoding="utf-8")
    monkeypatch.setattr(ss, "REPORTS", reports)

    rc = ss.check_coverage()
    printed = capsys.readouterr().out
    assert rc == 0
    assert f"LAST MEASURED: llama.cpp/cuda {_dated(4)[:10]}" in printed
    assert f"LAST MEASURED: ollama/rocm {_dated(12)[:10]}" in printed


def test_a_report_outside_the_retention_window_is_named_stale(tmp_path, monkeypatch, capsys):
    """Given a publish report 40 days old, When the census prints, Then the cell is named STALE
    with its age — not silently counted as covered (issue #5868)."""
    monkeypatch.setattr(ss, "published_cells", lambda: [("strata", "rocm")])
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "published-scan-strata-rocm.meta.json").write_text(json.dumps({
        "engine": "strata", "variant": "rocm", "scanned_at": _dated(40),
        "ref": "ghcr.io/x/strata:tag@sha256:" + "ab" * 32}), encoding="utf-8")
    monkeypatch.setattr(ss, "REPORTS", reports)

    rc = ss.check_coverage()
    printed = capsys.readouterr().out
    assert rc == 0
    assert "STALE: strata/rocm last measured 40 days ago" in printed
    assert "30-day publish retention window" in printed


def test_a_failed_scan_carries_no_measurement_date(tmp_path, monkeypatch):
    """Given only a scan-failed sentinel for a cell, When the age census reads the reports,
    Then the cell has no measurement date — a run that judged nothing cannot be an age (issue #5062)."""
    monkeypatch.setattr(ss, "published_cells", lambda: [("sglang", "cuda")])
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "published-scan-sglang-cuda.meta.json").write_text(json.dumps({
        "engine": "sglang", "variant": "cuda", "status": "scan-failed", "scanned_at": _dated(2),
        "error": "trivy hiccup"}), encoding="utf-8")

    assert ss.last_measured(reports=reports) == {}


def test_the_stale_bound_is_the_retention_the_publish_lane_uses():
    """The census must call a report stale at exactly the window the publish lane keeps artifacts
    for, or the two halves disagree about what 'fresh' means (issue #5868)."""
    workflow = Path(__file__).resolve().parents[1] / ".github/workflows/engine-build.yml"
    text = workflow.read_text(encoding="utf-8")
    assert f"retention-days: {ss.PUBLISH_RETENTION_DAYS}" in text, (
        "engine-build.yml keeps publish scan artifacts for a different window than the census assumes"
    )


def test_published_coverage_is_a_subset_with_a_negative_control(tmp_path, monkeypatch):
    """A published cell with no report reds the gate; covering it passes; an EXTRA scanned cell
    never reds it (issue #3157). No exact-count equality to edit when an engine is added."""
    dig = "ab" * 32
    monkeypatch.setattr(ss, "published_cells",
                        lambda: [("llama.cpp", "cuda"), ("vllm", "cpu"), ("sglang", "cpu")])
    reports = tmp_path / "reports"
    reports.mkdir()
    manifest = {"images": [
        {"name": "agent", "ref": "ghcr.io/asimov-agent/llgenie/agent:latest"},
        {"name": "llama-cpp-cuda", "engine": "llama.cpp", "variant": "cuda"},
    ]}

    # Given the pre-fix shape: one of three published cells reaches the verdict
    cov = ss.coverage(reports=reports, manifest=manifest)
    assert cov["missing"] == [("sglang", "cpu"), ("vllm", "cpu")]

    # When a publish artifact for one missing cell is folded in
    (reports / "published-scan-vllm-cpu.meta.json").write_text(json.dumps({
        "engine": "vllm", "variant": "cpu",
        "ref": f"ghcr.io/asimov-agent/llgenie/vllm:pin-cpu@sha256:{dig}",
        "run_id": "42", "scanned_at": "2026-11-29",
    }), encoding="utf-8")

    # Then the gate STILL catches the remaining gap — the negative control for issue #3157
    cov = ss.coverage(reports=reports, manifest=manifest)
    assert cov["missing"] == [("sglang", "cpu")]

    # And  it passes only once every published cell is covered; an extra scanned cell is harmless
    for engine, run_id in (("sglang", "43"), ("brand-new-engine", "44")):
        (reports / f"published-scan-{engine.replace('.', '-')}-cpu.meta.json").write_text(
            json.dumps({"engine": engine, "variant": "cpu",
                        "ref": f"ghcr.io/asimov-agent/llgenie/{engine}:pin-cpu@sha256:{dig}",
                        "run_id": run_id, "scanned_at": "2026-11-29"}), encoding="utf-8")
    cov = ss.coverage(reports=reports, manifest=manifest)
    assert cov["missing"] == []
    assert ("brand-new-engine", "cpu") in cov["scanned"]


def test_an_unattributed_publish_report_never_covers_a_cell(tmp_path):
    """A meta without an exact ref@digest is a broken handoff, never a covered cell: filing it
    would attribute a runtime image finding to a checkout dependency (issue #3036)."""
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "published-scan-vllm-cpu.meta.json").write_text(json.dumps({
        "engine": "vllm", "variant": "cpu", "ref": "ghcr.io/asimov-agent/llgenie/vllm:latest",
    }), encoding="utf-8")
    with pytest.raises(SystemExit, match="3036"):
        ss.scanned_cells(reports=reports, manifest={"images": []})


def test_a_published_cell_no_report_judged_becomes_a_scan_target(tmp_path, monkeypatch):
    """Issue #5867: the daily lane scans the published cells nobody else measures — the census is
    the publish matrix, the coverage is the folded artifacts, and the difference is the target list."""
    dig = "sha256:" + "ab" * 32
    monkeypatch.setattr(ss, "published_cells",
                        lambda: [("llama.cpp", "cuda"), ("sglang", "cuda"), ("tensorrt-llm", "cuda")])
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "published-scan-llama-cpp-cuda.meta.json").write_text(json.dumps({
        "engine": "llama.cpp", "variant": "cuda",
        "ref": f"ghcr.io/x/llama-cpp:pin-cuda@{dig}"}), encoding="utf-8")
    monkeypatch.setattr(ss, "_resolve_engine_ref",
                        lambda engine, variant: f"ghcr.io/x/{engine}:pin-{variant}")
    monkeypatch.setattr(ss, "registry_manifest_digests", lambda ref: {"index": dig})

    # When  the lane asks what published cells still need measuring
    targets = ss.uncovered_published_targets(reports=reports)

    # Then  every uncovered cell is a digest-pinned target and the covered one is not
    assert [(e, v) for _, _, e, v in targets] == [("sglang", "cuda"), ("tensorrt-llm", "cuda")]
    for slug, ref, _, _ in targets:
        assert re.fullmatch(r"[a-z0-9._/-]+:pin-cuda@sha256:[0-9a-f]{64}", ref), ref
    assert targets[0][0] == "sglang-cuda", targets


def test_a_cell_the_daily_lane_scanned_counts_as_covered(tmp_path, monkeypatch):
    """Issue #5867: a scan the lane itself ran is evidence. Its meta names the cell and the digest
    it judged, so the coverage census counts it and the cell stops being MISSING."""
    dig = "sha256:" + "ab" * 32
    monkeypatch.setattr(ss, "published_cells", lambda: [("strata", "rocm")])
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "image-strata-rocm.meta.json").write_text(
        json.dumps({"ref": f"ghcr.io/x/strata:pin-rocm@{dig}", "engine": "strata",
                    "variant": "rocm"}), encoding="utf-8")
    monkeypatch.setattr(ss, "REPORTS", reports)

    assert ss.coverage(reports=reports, manifest={"images": []})["missing"] == []
    assert ss.check_coverage() == 0


def test_a_scan_meta_naming_a_cell_without_a_digest_is_refused(tmp_path):
    """An unattributed scan is not a measurement (issue #3036): the cell it claims cannot be
    pinned to a manifest, so the census refuses it instead of counting it (issue #5867)."""
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "image-strata-rocm.meta.json").write_text(
        json.dumps({"ref": "ghcr.io/x/strata:rocm", "engine": "strata", "variant": "rocm"}),
        encoding="utf-8")
    with pytest.raises(SystemExit, match="3036"):
        ss.scanned_cells(reports=reports, manifest={"images": []})


def test_an_unpublished_uncovered_cell_fails_the_target_walk(tmp_path, monkeypatch):
    """Issue #5867: a cell the publish matrix builds but the registry cannot answer for is a hard
    failure, never a silent skip — the #2706 digest rule holds for the new targets too."""
    monkeypatch.setattr(ss, "published_cells", lambda: [("sglang", "cuda")])
    reports = tmp_path / "reports"
    reports.mkdir()
    monkeypatch.setattr(ss, "_resolve_engine_ref",
                        lambda engine, variant: f"ghcr.io/x/{engine}:pin-{variant}")
    monkeypatch.setattr(ss, "registry_manifest_digests", lambda ref: {})
    with pytest.raises(SystemExit, match="no index digest"):
        ss.uncovered_published_targets(reports=reports)


def test_published_cells_are_read_from_the_live_matrix(tmp_path, monkeypatch):
    """The published set is `engine_image.matrix(ci=True)` — no hand-written roster to drift, and
    DISABLED cells are already excluded by that call (issue #3157)."""
    from scripts import engine_image

    cells = ss.published_cells()
    expected = {(str(c["engine"]), str(c["variant"])) for c in engine_image.matrix(ci=True)}
    assert cells
    assert set(cells) == expected
    assert all((engine, variant) not in expected for (engine, variant) in engine_image.DISABLED)


def test_a_published_scan_writes_the_cell_key_and_digest_ref(tmp_path, monkeypatch):
    """The publish cell writes the key the artifact/coverage path reads, with the exact
    ref@sha256 it scanned — the #3036 attribution contract survives the handoff (#3157)."""
    dig = "sha256:" + "cd" * 32
    reports = tmp_path / "reports"
    monkeypatch.setattr(ss, "REPORTS", reports)
    monkeypatch.setattr(ss, "_resolve_engine_ref",
                        lambda engine, variant: f"ghcr.io/asimov-agent/llgenie/{engine}:pin-{variant}")
    monkeypatch.setattr(ss, "registry_manifest_digests", lambda ref: {"index": dig})
    monkeypatch.setattr(ss, "_run", lambda *args, **kwargs: 0)
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)

    assert ss.scan_published_image("llama.cpp-prism", "cuda") == 0
    meta = json.loads((reports / "published-scan-llama-cpp-prism-cuda.meta.json").read_text())
    assert meta["engine"] == "llama.cpp-prism"
    assert meta["variant"] == "cuda"
    assert meta["ref"] == f"ghcr.io/asimov-agent/llgenie/llama.cpp-prism:pin-cuda@{dig}"
    assert meta["run_id"] == ""


def test_collect_published_reports_dedupes_by_cell_and_refuses_undigested_metas(tmp_path):
    """Two publish runs for one cell fold into one report set, newest wins, and an unattributed
    meta is refused — never a silent skip to green the coverage number (issues #3157, #3036)."""
    dig = "ef" * 32
    staging = tmp_path / "staging"
    for run_id in ("1", "2"):
        source = staging / f"run-{run_id}"
        source.mkdir(parents=True)
        (source / "published-scan-vllm-cpu.meta.json").write_text(json.dumps({
            "engine": "vllm", "variant": "cpu",
            "ref": f"ghcr.io/asimov-agent/llgenie/vllm:pin-cpu@sha256:{dig}",
            "run_id": run_id, "scanned_at": "2026-11-29",
        }), encoding="utf-8")
        (source / "image-vllm-cpu.trivy.json").write_text(json.dumps({"run": run_id}), encoding="utf-8")

    reports = tmp_path / "reports"
    assert ss.collect_published_reports(staging, reports=reports) == 0
    assert json.loads((reports / "published-scan-vllm-cpu.meta.json").read_text())["run_id"] == "2"
    assert json.loads((reports / "image-vllm-cpu.trivy.json").read_text())["run"] == "2"

    bad = staging / "run-3"
    bad.mkdir()
    (bad / "published-scan-bad-cpu.meta.json").write_text(json.dumps({
        "engine": "bad", "variant": "cpu", "ref": "ghcr.io/asimov-agent/llgenie/bad:latest",
    }), encoding="utf-8")
    with pytest.raises(SystemExit, match="3036"):
        ss.collect_published_reports(staging, reports=tmp_path / "reports-bad")
