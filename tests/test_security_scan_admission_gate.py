"""The daily security scan's admission gate must report before it reds (issue #3256).

The defect is a placement, not a threshold: `make check-security-scan` enforces the semgrep
rule-recency floor as an early hard step in `security-scan.yml`, so a pack older than
`RULES_BASELINE_DAYS` kills the job before any scanner, tagged issue or bump PR runs. That is the
#779 "gate before report" invariant, already honoured by the verdict (#738) and scanner-freshness
(#2709) steps. This module drives the REAL `security_scan.check()` gate at a frozen clock, and
evaluates the workflow's OWN step conditions against the resulting step outcomes — so the aged
case fails on a workflow that still gates early and passes only once the red is deferred to the
LAST step. No scanner image, no network, and no mocked gate logic.
"""
from __future__ import annotations

import datetime as _dt
import io
import json
import re
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

import yaml

REPO = Path(__file__).resolve().parents[1]
from scripts import security_scan as ss

WORKFLOW = REPO / ".github" / "workflows" / "security-scan.yml"
CAPTURED = "2026-11-08"          # the committed pack at base 6e7300d7 (issue #3256)
AGED_TODAY = _dt.date(2026, 12, 10)   # age 32 days > the 30-day floor
FRESH_TODAY = _dt.date(2026, 11, 29)  # age 21 days, inside the floor


def _check_at(tmp_path, monkeypatch, captured: str, today: _dt.date) -> tuple[int, str]:
    """Run the real check() with a doctored captured date and a frozen clock."""
    recorded = json.loads(ss.DIGESTS.read_text(encoding="utf-8"))
    recorded["semgrep"]["rules_captured_at"] = captured
    fake = tmp_path / "digests.json"
    fake.write_text(json.dumps(recorded, indent=2) + "\n", encoding="utf-8")
    monkeypatch.setattr(ss, "DIGESTS", fake)
    # #3295: the refresh-attempt record is a sibling of the digests file; isolate it too,
    # otherwise a doctored 2026-11-08 pack inherits the real repo's recorded 2026-11-15
    # capture and the unlanded-attempt gate rightly reds a case meant to be fresh.
    monkeypatch.setattr(ss, "REFRESH_ATTEMPTS", tmp_path / "refresh-attempts.json")

    class FrozenDate(_dt.date):
        @classmethod
        def today(cls):
            return cls(today.year, today.month, today.day)

    monkeypatch.setattr(ss._dt, "date", FrozenDate)
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ss.check()
    return rc, buf.getvalue()


def _scan_steps() -> list[dict]:
    wf = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return list(wf["jobs"]["scan"]["steps"])


def _outcomes(**case: str) -> dict[str, str]:
    """Outcomes for every step-id the workflow's own `if:` expressions consult.

    Steps not under test are 'success': a new gate clause must not silently red a healthy
    run, and the expressions in the file must be well-formed against this map. A clause
    naming a step the job never declares is a wiring defect, not a default to invent.
    """
    steps = _scan_steps()
    declared = {str(s["id"]) for s in steps if s.get("id")}
    referenced = {
        name
        for s in steps
        for name in re.findall(
            r"steps\.([A-Za-z_][A-Za-z0-9_-]*)\.outcome", str(s.get("if") or ""))
    }
    assert referenced <= declared, (
        f"workflow `if:` names undeclared steps: {sorted(referenced - declared)}")
    return {name: case.get(name, "success") for name in sorted(referenced)}


def _condition_runs(expr: str | None, outcomes: dict[str, str], reports: bool = True) -> bool | None:
    """Evaluate a workflow step's own `if:` under an outcome map; None means 'no if:'.

    GitHub's syntax here is only `always()`, `hashFiles(...)`, `steps.X.outcome == '...'`,
    `&&` and `||`; translating those two operators to Python and supplying the two functions
    evaluates the EXPRESSION IN THE FILE rather than a paraphrase of it in the test.
    """
    if not expr:
        return None
    py = str(expr).replace("&&", " and ").replace("||", " or ")
    namespace = {
        "always": lambda: True,
        "hashFiles": lambda pattern: "report.json" if reports else "",
        "steps": SimpleNamespace(**{
            k: SimpleNamespace(outcome=v) for k, v in outcomes.items()
        }),
    }
    return bool(eval(py, {"__builtins__": {}}, namespace))  # noqa: S307 - fixed workflow text


def _simulate(steps: list[dict], outcomes: dict[str, str]) -> tuple[list[str], str | None]:
    """Walk the job: a captured failure continues only with continue-on-error; the LAST
    step's `exit 1` is the sole source of the run's red in the deferred design."""
    reached: list[str] = []
    red: str | None = None
    stopped = False
    for index, step in enumerate(steps):
        condition = _condition_runs(step.get("if"), outcomes)
        if condition is False or (condition is None and stopped):
            continue
        name = str(step.get("name") or step.get("id") or f"step-{index}")
        reached.append(name)
        if step.get("continue-on-error") is True:
            continue
        if outcomes.get(str(step.get("id") or "")) == "failure" or re.search(
                r"\bexit\s+1\b", str(step.get("run") or "")):
            red = name
            stopped = True
    return reached, red


def _reporting_steps() -> tuple[str, ...]:
    return ("make security-issues", "make security-bumps", "Upload SARIF",
            "Upload the CycloneDX SBOM")


def test_aged_pack_defers_the_recency_red_to_the_last_step(tmp_path, monkeypatch):
    """#3256 negative case: the real gate reds on an aged pack, and the daily job must still
    file its findings before it turns that capture into the run's red."""
    rc, out = _check_at(tmp_path, monkeypatch, CAPTURED, AGED_TODAY)
    assert rc == 1, out
    assert "rules_captured_at" in out and "32 days old" in out, out

    steps = _scan_steps()
    structure = [s for s in steps
                 if str(s.get("run") or "").strip() == "make check-security-scan"]
    assert len(structure) == 1, "the daily job must have exactly one structural gate step"
    assert structure[0].get("id") == "structure", "the gate's outcome must be capturable"
    assert structure[0].get("continue-on-error") is True, (
        "a stale rule pack must not abort the job before its reports are filed")

    reached, red = _simulate(steps, _outcomes(
        structure="failure", verdict="success", freshness="success"))
    for needle in _reporting_steps():
        assert any(needle in name for name in reached), (
            f"the aged pack skipped the reporting step {needle!r}: {reached}")
    assert red == steps[-1].get("name"), f"the sole red must be the LAST step, got {red!r}"

    last = steps[-1]
    assert "::error::" in str(last.get("run") or "")
    assert "recency" in str(last.get("run") or "").lower()
    assert "make semgrep-rules-refresh" in str(last.get("run") or "")
    assert _condition_runs(last.get("if"), _outcomes(
        structure="success", verdict="success", freshness="success")) is False, (
        "the LAST step must consult steps.structure.outcome, not just the other two")


def test_fresh_pack_leaves_the_daily_scan_green(tmp_path, monkeypatch):
    """#3256 positive case: a pack inside the floor keeps the gate green and the last step
    silent — the fix must not red a healthy scan."""
    rc, out = _check_at(tmp_path, monkeypatch, CAPTURED, FRESH_TODAY)
    assert rc == 0, out
    assert "rules_captured_at" not in out, out
    assert ss.RULES_BASELINE_DAYS == 30

    reached, red = _simulate(_scan_steps(), _outcomes(
        structure="success", verdict="success", freshness="success"))
    assert any("make security-issues" in name for name in reached)
    assert red is None, f"a fresh pack must not red the run, got {red!r}"
