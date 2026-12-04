"""A cancelled fan-out is not a legitimate skip (#1111).

The defect this suite pins, measured 2026-10-30 on run **41134761297** (`CI`, head `0bd5ac6e`,
conclusion `cancelled`):

    guard success · ci-images cancelled · linux skipped
    => success=3, failed=0, other=5, pending=0          (no `linux / unit` row existed at all)

The same class of change at `d92ee6a3` (run **41126873965**) had the full set with
`linux / unit failure`: one head proved the change was wrong, and the next head — after a push
cancelled the fan-out — proved nothing while every summary line read "0 failures".

So the answer needs a DECISION, not another conclusion count: `scripts/ci_scope.py::decision()` is the
artifact `ci.yml`'s `guard` job publishes, `verify()` is the accounting, and `scripts/ci_verdict.py` is
the consumer that posts the answer as a `ci-verdict` check-run. Every case below is one of those four
answers: selected-and-passed, selected-but-missing (red), not-selected-and-skipped (green), and no
decision at all (`none`, red).

The negative control is `test_a_cancelled_fan_out_with_no_decision_is_never_green`: let `verify()`
treat a missing decision as a pass — the old behaviour in one line — and it reds.
"""
from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest

import scripts.ci_scope as cs
import scripts.ci_verdict as cv

REPO = Path(__file__).resolve().parents[1]

WF = REPO / ".github" / "workflows"

#: Run 41134761297 — the cancelled fan-out, exactly as the API returned it.
CANCELLED_FANOUT = [
    {"name": "guard", "status": "completed", "conclusion": "success"},
    {"name": "ci-images", "status": "completed", "conclusion": "cancelled"},
    {"name": "linux", "status": "completed", "conclusion": "skipped"},
]

#: The #2061 class — a run whose OWN `guard` job FAILED (measured 42505814856 @ 1238c15e, and the
#: three #2061 runs 42428359272/42428362394/42428367776): `guard` FAILED, the image jobs skipped,
#: every selected downstream row ABSENT. The verdict is RED (failure=1), so the summary must NAME
#: `1 FAILED (guard)`, never the #1111 "0 failures is not a verdict" sentence beside that failure.
GUARD_FAILED_FANOUT = [
    {"name": "guard", "status": "completed", "conclusion": "failure"},
    {"name": "ci-images", "status": "completed", "conclusion": "skipped"},
    {"name": "linux", "status": "completed", "conclusion": "skipped"},
]

#: Run 41126873965 — the same class of change, where the unit gate actually ran and failed.
RED_RUN = [
    {"name": "guard", "status": "completed", "conclusion": "success"},
    {"name": "ci-images", "status": "completed", "conclusion": "success"},
    {"name": "linux / cpu-health", "status": "completed", "conclusion": "success"},
    {"name": "linux / unit", "status": "completed", "conclusion": "failure"},
    {"name": "linux / top-tier (none)", "status": "completed", "conclusion": "success"},
    {"name": "linux / agents-read", "status": "completed", "conclusion": "success"},
    {"name": "linux / openspec", "status": "completed", "conclusion": "success"},
    {"name": "linux / install", "status": "completed", "conclusion": "success"},
    {"name": "linux / lint", "status": "completed", "conclusion": "success"},
]

#: A docs-only diff (`ci.yml` is not even started for it) — the legitimate skip, and only those.
DOCS_DECISION_PATH = ["docs/ARCHITECTURE.md", "CHANGES.md"]

#: A WILDCARD path: it can change what any gate proves, so the classifier selects every class — the
#: full-matrix decision a code change gets.
FULL_MATRIX_PATH = ["Makefile"]


def decision_for(paths: list[str]) -> dict:
    """The real decision the classifier publishes for a diff — never a hand-written job table."""
    classes, _unmatched, wide = cs.classify(paths)
    return cs.decision(classes, cs.select(classes), paths, wide)


def summary(result: dict) -> str:
    return next(line for line in result["lines"] if "summary:" in line)


# ---- 1. no decision at all: `none`, never a pass -------------------------------------

def test_a_cancelled_fan_out_with_no_decision_is_never_green():
    """The bug in one case: nothing decided, a job skipped, and the summary must NOT read clean."""

    # Given the measured cancelled fan-out and NO decision artifact (the run never published one)
    result = cs.verify(None, CANCELLED_FANOUT)

    # When  the verdict is computed
    verdict, counts = result["verdict"], result["counts"]

    # Then  it is `none` — not green — and the three rows that are not a verdict are unaccounted
    assert verdict == cs.NONE, result["lines"]
    assert counts["success"] == 1 and counts["failure"] == 0
    assert counts["no_verdict"] == 2, counts          # ci-images, linux (skipped)

    # And  the summary says so in a sentence a reader cannot mistake for a pass
    line = summary(result)
    assert "verdict=none" in line and "failure=0" in line, line
    assert any("0 failures is not a verdict" in l for l in result["lines"]), result["lines"]

    # And  the check-run it would post is a FAILURE, never a success
    payload = cs.check_run_payload(verdict, "0bd5ac6e", result["lines"])
    assert payload["conclusion"] == "failure", payload


def test_a_failed_guard_is_named_as_the_cause_never_zero_failures():
    """The #2061 misstatement: `guard FAILED` beside `0 failures` in ONE summary line.

    When the run's OWN guard fails (a guard red, e.g. 42505814856 @ 1238c15e), every selected row
    is skipped/absent and `failure=1`. The unlocked summary must NAME that failure and the guard,
    never repeat the #1111 "0 failures is not a verdict" sentence beside an actual failure — that
    made a board quote "0 failures" for a run whose guard had JUST reddened.
    """

    # Given a run whose own guard failed, the image jobs skipped and no decision
    result = cs.verify(None, GUARD_FAILED_FANOUT)

    # Then  it is RED (failure=1), not none, and the cause is the guard
    assert result["verdict"] == cs.RED, result["lines"]
    assert result["counts"]["failure"] == 1 and result["counts"]["no_verdict"] == 2 \
        # ci-images + linux skipped (scanner-images is its own pipeline, #745)

    # And  the final summary names the guard as the CAUSE of a named red — and never says
    # "0 failures is not a verdict" beside an actual failure (#2061, conformity after #2285)
    assert any("FAILED (guard)" in line for line in result["lines"]), result["lines"]
    assert not any("0 failures is not a verdict" in line for line in result["lines"]), result["lines"]

    # And  verdict/counts/exit are untouched by the message split (a full-green run is unchanged)
    assert result["counts"] == {"success": 0, "failure": 1, "skipped_by_decision": 0,
                                "no_verdict": 2, "pending": 0, "blocked": 0}


def test_a_guard_failure_with_a_decision_is_a_named_red(tmp_path, capsys):
    """The with-decision shape, as `ci-verdict` judged it on the wire (run 42505814856): RED,
    `1 FAILED (guard)`, and the CLI still exits 1 (a red verdict)."""
    decision = decision_for(["Makefile"])
    rc, checks = _cli(tmp_path, GUARD_FAILED_FANOUT, decision=decision)
    out = capsys.readouterr().out
    assert rc == 1, out
    # #2285 reworked the summary into a blocked-aware named red; the cause names the guard
    assert "FAILED (guard)" in out and "blocked by a gate" in out, out
    assert "0 failures is not a verdict" not in out, out
    payload = json.loads(checks.read_text(encoding="utf-8"))
    assert payload["conclusion"] == "failure", payload


# ---- 2. a decision exists and the selected job never reported: red -------------------

def test_a_selected_job_that_never_reported_reds_the_verdict():
    # Given a decision that selects the whole matrix and the cancelled fan-out's four rows
    decision = decision_for(FULL_MATRIX_PATH)

    # When  the run is held to it
    result = cs.verify(decision, CANCELLED_FANOUT)

    # Then  `linux / unit` is named as ABSENT and the verdict is `none`
    assert result["verdict"] == cs.NONE, result["lines"]
    assert any("linux/unit ABSENT" in line for line in result["lines"]), result["lines"]
    assert result["counts"]["failure"] == 0
    assert result["counts"]["no_verdict"] >= 1


def test_a_cancelled_row_the_decision_selected_is_unaccounted_not_skipped_by_decision():
    # Given the same decision, and the two image jobs reported CANCELLED rather than skipped
    result = cs.verify(decision_for(FULL_MATRIX_PATH), CANCELLED_FANOUT)

    # Then  neither `cancelled` image job is ever counted as a legitimate skip
    assert result["counts"]["skipped_by_decision"] == 0, result["counts"]
    assert any("ci-images cancelled" in line and "selected it" in line for line in result["lines"])


# ---- 2b. a guard that reds on a BODY-text gate BLOCKS the fan-out — named, never anonymous ----

#: Run shape 42515444174 (PR #2274): `guard` failed on a PR-body hygiene gate, so GitHub's
#: `needs:` default skipped every dependent — `ci-images` reported `skipped` and the
#: `linux` caller was skipped, so its `linux / *` children reported NO rows at all (issue #2285).
GUARD_BODY_RED_FANOUT = [
    {"name": "guard", "status": "completed", "conclusion": "failure"},
    {"name": "ci-images", "status": "completed", "conclusion": "skipped"},
    {"name": "linux", "status": "completed", "conclusion": "skipped"},
]


def test_a_guard_body_red_names_the_gate_it_blocked_and_is_a_named_red_not_no_verdict():
    """The negative control for #2285: the measured pre-fix shape no longer yields the
    `NO VERDICT: ... 0 failures is not a verdict` line, and every blocked row names the gate."""

    # Given the measured guard-body-red fan-out (guard FAILED, the matrix skipped behind it)
    result = cs.verify(decision_for(FULL_MATRIX_PATH), GUARD_BODY_RED_FANOUT)

    # When  the accounting runs with the guard-blocked classification
    # Then  the verdict is a named RED (the guard), not `none`, and no "0 failures" sentence appears
    assert result["verdict"] == cs.RED, result["lines"]
    assert result["counts"]["failure"] == 1 and result["counts"]["no_verdict"] == 0, result["counts"]
    assert result["counts"]["blocked"] == 8, result["counts"]   # ci-images + 7 linux/* (scanner-images is its own pipeline, #745)
    assert "guard FAILED" in "\n".join(result["lines"])
    assert not any("0 failures is not a verdict" in l for l in result["lines"]), result["lines"]
    assert not any("NO VERDICT:" in l for l in result["lines"]), result["lines"]

    # And  every blocked row names the gate that prevented it — never an anonymous "no row reported"
    joined = "\n".join(result["lines"])
    assert "ci-images skipped — blocked by guard failure" in joined, joined
    assert "linux/unit ABSENT — blocked by linux skipped" in joined, joined
    assert "linux/lint ABSENT — blocked by linux skipped" in joined, joined
    assert not any("ABSENT — the decision selected it" in l and "blocked by" not in l
                   for l in result["lines"]), result["lines"]


def test_a_guard_body_red_with_the_code_matrix_run_still_names_the_guard_and_measures_code():
    """The post-fix shape (issue #2285): with the linux caller decoupled, `linux / *` REPORT so the
    code is measured, while the guard-gated image jobs remain named as guard-blocked. The verdict is
    a red naming the guard — never an anonymous unaccounted counter that hid the matrix."""

    # Given the pre-fix shape, but with the linux fan-out RUN (the workflow fix schedules it) and
    #       green, while the guard-gated image jobs are still skipped behind the failed guard
    jobs = GUARD_BODY_RED_FANOUT + [
        {"name": "linux / lint", "status": "completed", "conclusion": "success"},
        {"name": "linux / unit", "status": "completed", "conclusion": "success"},
        {"name": "linux / install", "status": "completed", "conclusion": "success"},
        {"name": "linux / agents-read", "status": "completed", "conclusion": "success"},
        {"name": "linux / openspec", "status": "completed", "conclusion": "success"},
        {"name": "linux / top-tier (none)", "status": "completed", "conclusion": "success"},
        {"name": "linux / cpu-health", "status": "completed", "conclusion": "success"},
    ]
    result = cs.verify(decision_for(FULL_MATRIX_PATH), jobs)

    # Then  the code matrix is measured (7 success), the guard red is the cause, the one image row
    #       (ci-images; scanner-images is its own pipeline, #745) is named as guard-blocked, and no
    #       "0 failures / NO VERDICT" sentence is produced
    assert result["verdict"] == cs.RED, result["lines"]
    assert result["counts"]["success"] == 7 and result["counts"]["blocked"] == 1, result["counts"]
    assert "linux/unit success" in "\n".join(result["lines"])
    assert "ci-images skipped — blocked by guard failure" in "\n".join(result["lines"])
    assert not any("0 failures is not a verdict" in l for l in result["lines"]), result["lines"]


def test_a_failed_linux_caller_child_is_blocked_by_the_caller_and_a_clean_gate_row_stays_unaccounted():
    """A linux/* child that never ran because its `linux` CALLER was skipped is blocked by the caller
    (the immediate gate); a child that is absent while BOTH its caller and the guard are clean stays
    an honest no-verdict — blocking is never over-applied to a gate that did not fail."""

    # Given a clean guard (success) and the linux caller skipped, so its children report no rows —
    #       the caller, not the guard, is the immediate gate that blocked them
    caller_skip = [
        {"name": "guard", "status": "completed", "conclusion": "success"},
        {"name": "linux", "status": "completed", "conclusion": "skipped"},
    ]
    result = cs.verify(decision_for(FULL_MATRIX_PATH), caller_skip)

    # Then  the children are blocked by the CALLER (the observed non-success gate above them),
    #       named as such, and the verdict stays `none` because nothing failed
    assert result["verdict"] == cs.NONE, result["lines"]
    assert result["counts"]["blocked"] == 7, result["counts"]     # the 7 linux/* children
    assert "linux/unit ABSENT — blocked by linux skipped" in "\n".join(result["lines"])

    # Given instead a run where both the guard and the linux caller are clean but a child simply
    #       never reported (a genuine gap nobody's failure explains)
    clean_and_absent = [
        {"name": "guard", "status": "completed", "conclusion": "success"},
        {"name": "linux", "status": "completed", "conclusion": "success"},
    ]
    result = cs.verify(decision_for(FULL_MATRIX_PATH), clean_and_absent)

    # Then  that child is an honest no-verdict (no gate is non-success to blame), and the #1111
    #       sentence is preserved
    assert result["counts"]["blocked"] == 0 and result["counts"]["no_verdict"] >= 1, result["counts"]
    assert any("linux/unit ABSENT — the decision selected it" in l and "blocked by" not in l
               for l in result["lines"]), result["lines"]
    assert any("0 failures is not a verdict" in l for l in result["lines"]), result["lines"]


# ---- 3. a skip the DECISION made is green, and it is named --------------------------

#: A `tests/**` change: `unit` and `lint` are selected, the scanner images, `install`, `agents-read`,
#: `openspec` and `cpu-health` are not. This is what a legitimate skip looks like in a CI run — the
#: real docs-only diff does not start `ci.yml` at all, so it never reaches a verdict.
TESTS_PATH = ["tests/test_ci_verdict.py"]

#: Run rows for a `tests/**` diff, exactly as `ci.yml` reports them (called-workflow and placeholder
#: names included).
TESTS_RUN = [
    {"name": "guard", "status": "completed", "conclusion": "success"},
    {"name": "ci-images", "status": "completed", "conclusion": "success"},
    {"name": "linux", "status": "completed", "conclusion": "success"},
    {"name": "linux / lint", "status": "completed", "conclusion": "success"},
    {"name": "linux / unit", "status": "completed", "conclusion": "success"},
    {"name": "linux / top-tier (none)", "status": "completed", "conclusion": "success"},
]


def test_a_skip_the_decision_made_is_green_and_counted():
    """The other half: "not needed" must stay legal, or the gate becomes a full matrix for every diff."""

    # Given a `tests/**` decision (unit + lint selected, the rest deliberately not needed)
    decision = decision_for(TESTS_PATH)
    assert decision["jobs"]["linux/unit"]["run"] is True
    
    # When  the run is held to that decision
    result = cs.verify(decision, TESTS_RUN)

    # Then  it is green, and every skip is counted as the decision's, not as a non-verdict
    assert result["verdict"] == cs.GREEN, result["lines"]
    assert result["counts"]["skipped_by_decision"] == 4, result["counts"]   # 4 absent (scanner-images is its own pipeline, #745)
    assert result["counts"]["no_verdict"] == 0 and result["counts"]["failure"] == 0
    assert "0 failures is not a verdict" not in " ".join(result["lines"])


def test_a_skip_the_decision_made_and_a_skip_without_a_decision_are_distinguishable():
    """The same job rows, two verdicts — the whole point of the issue."""
    jobs = [{"name": "guard", "status": "completed", "conclusion": "success"},
            {"name": "linux", "status": "completed", "conclusion": "skipped"}]

    # Given identical rows read against a decision that skipped the matrix, and against no decision
    by_decision = cs.verify(decision_for(DOCS_DECISION_PATH), jobs)
    no_decision = cs.verify(None, jobs)

    # Then  the skipped `linux` is a decision in the first and a non-verdict in the second... except
    # that the docs decision still SELECTS `lint` and `openspec`, which the skipped run never reported,
    # so that case is red on its own merits — and the summaries can never be the same string.
    assert by_decision["verdict"] == cs.NONE, by_decision["lines"]
    assert any("linux/openspec ABSENT" in line for line in by_decision["lines"]), by_decision["lines"]
    assert no_decision["verdict"] == cs.NONE
    assert "NO DECISION" in " ".join(no_decision["lines"])
    assert "NO DECISION" not in " ".join(by_decision["lines"])
    assert summary(by_decision) != summary(no_decision)


# ---- 4. a real failure is still a failure (no false green, no swallowed red) --------

def test_the_measured_red_run_stays_red_and_names_the_unit_gate():
    # Given run 41126873965, whose `linux / unit` failed
    result = cs.verify(decision_for(FULL_MATRIX_PATH), RED_RUN)

    # Then  the verdict is red and the failing gate is named
    assert result["verdict"] == cs.RED, result["lines"]
    assert result["counts"]["failure"] == 1
    assert any("linux/unit FAILED" in line for line in result["lines"]), result["lines"]


def test_a_job_with_no_conclusion_is_pending_and_never_a_pass():
    # Given a row that completed with no conclusion (a job that never started)
    jobs = [{"name": "guard", "status": "completed", "conclusion": "success"},
            {"name": "linux / unit", "status": "queued", "conclusion": ""}]

    # When  it is verified against a decision that selected the matrix
    result = cs.verify(decision_for(FULL_MATRIX_PATH), jobs)

    # Then  it is a non-verdict, counted as pending, and the verdict is not green
    assert result["verdict"] == cs.NONE, result["lines"]
    assert result["counts"]["pending"] == 1, result["counts"]


# ---- 5. the payload: failure for `none`, neutral for a superseded head --------------

def test_the_check_run_payload_maps_the_verdict_and_never_calls_none_a_success():
    assert cs.check_run_payload(cs.GREEN, "abc", ["x"])["conclusion"] == "success"
    assert cs.check_run_payload(cs.RED, "abc", ["x"])["conclusion"] == "failure"
    assert cs.check_run_payload(cs.NONE, "abc", ["x"])["conclusion"] == "failure"

    # And the SUPERSEDED override is neutral — a head a later run owns is owed nothing, and still
    # never reads as a pass.
    payload = cs.check_run_payload(cs.NONE, "abc", ["x"], conclusion="neutral", run_label="run 1")
    assert payload["conclusion"] == "neutral" and payload["name"] == "ci-verdict"
    assert payload["status"] == "completed" and payload["head_sha"] == "abc"
    assert "run 1" in payload["output"]["title"]


def test_the_verdict_header_attributes_the_judged_run_event_and_pr_not_the_wrapper():
    """The posted verdict names the run it JUDGED (event + PR + branch), so a PR-run red never reads
    as a merged-main-tip red (#1862). The wrapper's own head is the default branch; the attribution
    keeps the judged run's identity in the summary a board quotes."""
    run = {"id": 42216017972, "name": "CI", "head_sha": "bcd3fea614a76a6d748145292aadf39a56e486e6",
           "conclusion": "failure", "event": "pull_request",
           "pull_requests": [{"number": 1850}], "head_branch": "agent/issue-1849-pr-mc-log-read"}
    result = {"lines": ["[ci-scope] summary: verdict=red"], "verdict": cs.RED}
    lines = cv.verdict_lines(result, run, None)
    header = lines[0]
    assert "event=pull_request" in header, header
    assert "pr=1850" in header, header
    assert "branch=agent/issue-1849-pr-mc-log-read" in header, header
    assert "head=bcd3fea" in header, header
    # and a push-to-main run attributes as a push, never inventing a PR
    push = {"id": 42215438505, "name": "CI", "head_sha": "cdcbac4a2e3a16551f6ee88d5ed339c212ee6c62",
            "conclusion": "success", "event": "push", "pull_requests": [], "head_branch": "main"}
    plines = cv.verdict_lines({"lines": ["ok"], "verdict": cs.GREEN}, push, None)
    assert "event=push" in plines[0] and "pr=" not in plines[0], plines[0]
    assert "branch=main" in plines[0], plines[0]


# ---- 6. the classifier's decision round-trips through the artifact -------------------

def test_the_decision_artifact_round_trips_and_the_run_is_green(tmp_path):
    # Given `make ci-scope DECISION=…` on a tests diff, written by the CLI
    out = tmp_path / "ci-scope-decision.json"
    rc = cs.main(["--paths", "tests/test_ci_verdict.py", "--decision-out", str(out),
                  "--github-output", str(tmp_path / "gh-output")])

    # When  the published decision is read back by the verdict
    assert rc == 0, rc
    decision = json.loads(out.read_text(encoding="utf-8"))
    jobs = [{"name": "guard", "status": "completed", "conclusion": "success"},
            {"name": "ci-images", "status": "completed", "conclusion": "success"},
            {"name": "linux", "status": "completed", "conclusion": "success"},
            {"name": "linux / unit", "status": "completed", "conclusion": "success"},
            {"name": "linux / install", "status": "completed", "conclusion": "success"},
            {"name": "linux / agents-read", "status": "completed", "conclusion": "success"},
            {"name": "linux / openspec", "status": "completed", "conclusion": "success"},
            {"name": "linux / lint", "status": "completed", "conclusion": "success"},
            {"name": "linux / cpu-health", "status": "completed", "conclusion": "success"},
            {"name": "linux / top-tier (none)", "status": "completed", "conclusion": "success"}]

    # Then  the schema is the version the verdict reads, and the run is green
    assert decision["schema"] == cs.DECISION_SCHEMA
    assert decision["jobs"]["linux/unit"]["run"] is True
    result = cs.verify(decision, jobs)
    assert result["verdict"] == cs.GREEN, result["lines"]
    assert result["counts"]["skipped_by_decision"] == 0


def test_a_matrix_row_name_is_folded_to_its_identity():
    # Given the names GitHub prints for a called workflow and a placeholder row
    # Then  both fold to the classifier's spelling, so a row cannot be "absent" for a cosmetic reason
    assert cs.normalise_job_name("linux / unit") == "linux/unit"
    assert cs.normalise_job_name("linux / top-tier (none)") == "linux/top-tier"
    assert cs.normalise_job_name("linux") == "linux"
    assert cs.normalise_job_name("guard") == "guard"


# ---- 7. the CLI: exit codes, and the superseded head -------------------------------

def _cli(tmp_path, jobs, decision=None) -> tuple[int, Path]:
    jobs_file = tmp_path / "jobs.json"
    jobs_file.write_text(json.dumps({"jobs": jobs, "total_count": len(jobs)}), encoding="utf-8")
    checks = tmp_path / "check-run.json"
    argv = ["--jobs", str(jobs_file), "--head-sha", "0bd5ac6e", "--check-run-out", str(checks)]
    if decision is not None:
        decision_file = tmp_path / "decision.json"
        decision_file.write_text(json.dumps(decision), encoding="utf-8")
        argv += ["--decision", str(decision_file)]
    return cv.main(argv), checks


def test_the_verdict_does_not_judge_its_own_posted_check_run(tmp_path, capsys):
    """A green run whose job list contains its own `ci-verdict` check-run judges green (#1882).

    `ci-verdict.yml`'s `judge` posts a check-run named `ci-verdict` to the head, and GitHub
    attributes that posted check-run back into the judged run's job list (measured on run
    42275871131 @ cf88d285: an 11th job `ci-verdict` with `workflow_name: "CI"`). Before the fix
    `verify()` saw a `ci-verdict` job not in the 10-job decision table, concluded `failure`, and
    red a run whose real jobs were all green — a feedback loop. The verdict must not judge itself.
    """

    # Given a full-matrix decision and the 10 real jobs all green PLUS the run's own ci-verdict row
    decision = decision_for(FULL_MATRIX_PATH)
    jobs = [{"name": "guard", "status": "completed", "conclusion": "success"},
            {"name": "ci-images", "status": "completed", "conclusion": "success"},
            {"name": "linux/lint", "status": "completed", "conclusion": "success"},
            {"name": "linux/unit", "status": "completed", "conclusion": "success"},
            {"name": "linux/install", "status": "completed", "conclusion": "success"},
            {"name": "linux/agents-read", "status": "completed", "conclusion": "success"},
            {"name": "linux/openspec", "status": "completed", "conclusion": "success"},
            {"name": "linux/top-tier", "status": "completed", "conclusion": "success"},
            {"name": "linux/cpu-health", "status": "completed", "conclusion": "success"},
            {"name": "ci-verdict", "status": "completed", "conclusion": "failure"}]

    # When  the verdict runs against those jobs
    rc, checks = _cli(tmp_path, jobs, decision=decision)
    out = capsys.readouterr().out

    # Then  it exits 0 and posts success — the ci-verdict row is not counted as a failure
    assert rc == 0, out
    payload = json.loads(checks.read_text(encoding="utf-8"))
    assert payload["conclusion"] == "success"
    assert "verdict=green" in payload["output"]["summary"], payload["output"]["summary"]
    assert "ci-verdict FAILED" not in payload["output"]["summary"], payload["output"]["summary"]


def test_the_cli_exits_one_and_writes_a_failure_check_run_for_a_cancelled_run(tmp_path, capsys):
    # Given the measured cancelled fan-out and no decision
    rc, checks = _cli(tmp_path, CANCELLED_FANOUT)

    # When  the verdict CLI runs
    out = capsys.readouterr().out

    # Then  it exits 1 (a red verdict, the exit code `make ci-verdict` turns into a red job)
    assert rc == 1, out
    assert "verdict=none" in out and "0 failures is not a verdict" in out

    # And  the payload it wrote is a failure on the head
    payload = json.loads(checks.read_text(encoding="utf-8"))
    assert payload["conclusion"] == "failure" and payload["head_sha"] == "0bd5ac6e"


def test_the_cli_exits_zero_and_writes_a_success_check_run_for_a_decided_skip(tmp_path, capsys):
    # Given a `tests/**` decision and a run whose fan-out was skipped by it
    # When  the verdict CLI runs
    rc, checks = _cli(tmp_path, TESTS_RUN, decision=decision_for(TESTS_PATH))

    # Then  it exits 0 and the payload is a success that NAMES the skip
    assert rc == 0, capsys.readouterr().out
    payload = json.loads(checks.read_text(encoding="utf-8"))
    assert payload["conclusion"] == "success"
    assert "skipped-by-decision=4" in payload["output"]["summary"], payload["output"]["summary"]


def test_a_mid_upload_job_row_is_refused_not_a_verdict(tmp_path, capsys):
    """The #2010/#1969 race: a `workflow_run` `completed` event can fire while the run's own
    `linux / unit` is still mid-upload — the jobs listing carries `in_progress` with no
    conclusion. Counting that row as `pending` posted a false `no_verdict`. The settle gate
    must REFUSE (exit 2, no check-run), never reach a verdict from a snapshot the run has not
    finished writing."""
    # Given a decision that selects the whole matrix, and a jobs listing where linux/unit has
    # NOT yet reported completed (still in_progress, mid-upload — the measured race shape)
    jobs = [{"name": "guard", "status": "completed", "conclusion": "success"},
            {"name": "ci-images", "status": "completed", "conclusion": "success"},
            {"name": "linux / unit", "status": "in_progress", "conclusion": None}]

    # When  the verdict CLI runs against that unsettled snapshot
    rc, checks = _cli(tmp_path, jobs, decision=decision_for(FULL_MATRIX_PATH))
    err = capsys.readouterr().err

    # Then  it exits 2 — never 0 and never a red verdict — and writes NO check-run
    assert rc == 2, err
    assert "not settled" in err and "linux / unit" in err, err
    assert not checks.exists(), "a mid-upload run must not produce a posted verdict"


def test_a_completed_row_without_a_conclusion_is_refused_not_a_red_verdict(tmp_path, capsys):
    """The #2046/#2035 half of the mid-upload race: GitHub writes a finishing run's `status`
    before its `conclusion`, so a row that reports `status: completed` with a still-empty
    `conclusion` is a run still settling through the conclusion field. The settle gate must
    REFUSE it (exit 2, no check-run) — never count it `pending` and reach a red verdict from a
    snapshot the run has not finished writing (the pre-fix behaviour was exit 1 + a posted
    `conclusion=failure`, measured against this tree before the conclusion check existed)."""
    # Given a decided run where linux/unit reports `completed` but its conclusion has not landed yet
    jobs = [{"name": "guard", "status": "completed", "conclusion": "success"},
            {"name": "ci-images", "status": "completed", "conclusion": "success"},
            {"name": "linux / unit", "status": "completed", "conclusion": None}]

    # When  the verdict CLI runs against that still-settling snapshot
    rc, checks = _cli(tmp_path, jobs, decision=decision_for(FULL_MATRIX_PATH))
    err = capsys.readouterr().err

    # Then  it exits 2 — never 0 and never a red verdict — and writes NO check-run
    assert rc == 2, err
    assert "not settled" in err and "linux / unit" in err, err
    assert not checks.exists(), "a completed-but-conclusion-less row must not produce a posted verdict"


def test_a_mid_upload_row_is_an_error_never_a_pass_through_the_api(tmp_path, monkeypatch, capsys):
    """The same gate on the run-id (API) path: the stub answers run_info/branch reads while a
    --jobs file carries the in_progress row — the judge exits 2 with its own FAILED line, and the
    workflow surfaces it rather than a verdict on the head."""
    jobs = [{"name": "guard", "status": "completed", "conclusion": "success"},
            {"name": "linux / unit", "status": "in_progress", "conclusion": None}]
    jobs_file = tmp_path / "unsettled.json"
    jobs_file.write_text(json.dumps({"jobs": jobs, "total_count": len(jobs)}), encoding="utf-8")

    monkeypatch.setenv("CI_VERDICT_GH", _stub_gh(tmp_path, artifact=True, later_run=False))
    rc = cv.main(["--repo", "o/r", "--run-id", "41134761297",
                  "--jobs", str(jobs_file), "--head-sha", "0bd5ac6e"])
    err = capsys.readouterr().err
    assert rc == cv.EXIT_ERROR, err
    assert "not settled" in err and "linux / unit" in err, err


def test_a_fully_settled_red_run_still_exits_one_through_the_settle_gate(tmp_path, capsys):
    """The settle gate never weakens a real red: every job `completed`, the unit failed — verdict
    is still red (exit 1), exactly as before the gate existed."""
    rc, checks = _cli(tmp_path, RED_RUN, decision=decision_for(FULL_MATRIX_PATH))
    out = capsys.readouterr().out
    assert rc == 1, out
    assert "linux/unit FAILED" in out, out
    payload = json.loads(checks.read_text(encoding="utf-8"))
    assert payload["conclusion"] == "failure"


def test_a_red_verdict_s_final_line_says_red_never_no_verdict(tmp_path, capsys):
    """Issue #2222: a genuinely RED verdict (run 42454987236's shape) ends its final stderr line
    with `is RED`, never `has no verdict` -- #2279 fixed the summary's own sentence; the exit line
    misspoke the same way a layer lower, and a board quoting the LAST line re-read "no verdict".
    The NONE verdict keeps the #1111 wording, because there a run genuinely has no verdict."""
    # When  a genuinely red run is judged (full-matrix decision, linux/unit FAILED)
    rc, _ = _cli(tmp_path, RED_RUN, decision=decision_for(FULL_MATRIX_PATH))
    captured = capsys.readouterr()
    err = captured.err

    # Then  the verdict is red, and its OWN final line says so -- never "no verdict"
    assert rc == 1
    assert "is RED" in err, err
    assert "has no verdict" not in err, err

    # And  a NONE verdict (no decision, absent/skipped rows) keeps the #1111 wording verbatim
    rc2, _ = _cli(tmp_path, CANCELLED_FANOUT)
    err2 = capsys.readouterr().err
    assert rc2 == 1
    assert "has no verdict" in err2, err2


def test_a_fully_settled_no_decision_run_is_still_red_through_the_settle_gate(tmp_path, capsys):
    """A genuinely cancelled run with all rows `completed` and no decision stays `none` (red):
    the settle gate only refuses rows that are NOT terminal; a settled cancelled run is judged."""
    rc, checks = _cli(tmp_path, CANCELLED_FANOUT)
    out = capsys.readouterr().out
    assert rc == 1, out
    assert "verdict=none" in out, out
    assert "0 failures is not a verdict" in out, out
    assert json.loads(checks.read_text(encoding="utf-8"))["conclusion"] == "failure"


def test_the_cli_refuses_to_invent_a_verdict_without_input(capsys):
    # Given no run and no job rows
    rc = cv.main([])

    # Then  it exits 2 — never 0 for "nothing to check"
    assert rc == cv.EXIT_ERROR
    assert "FAILED" in capsys.readouterr().err


def _stub_gh(tmp_path: Path, *, artifact: bool, later_run: bool) -> str:
    """A `gh` that answers the verdict's four calls — the external system, never the product's logic."""
    script = tmp_path / "gh"
    runs = {"workflow_runs": [
        {"id": 41134761297, "workflow_id": 7, "head_branch": "docs/x",
         "created_at": "2026-10-30T20:00:00Z", "conclusion": "cancelled"},
    ]}
    if later_run:
        runs["workflow_runs"].append(
            {"id": 41134761300, "workflow_id": 7, "head_branch": "docs/x",
             "created_at": "2026-10-30T20:05:00Z", "conclusion": "success"})
    artifacts = {"artifacts": ([{"name": cv.ARTIFACT}] if artifact else [])}
    run = {"id": 41134761297, "name": "CI", "head_sha": "0bd5ac6e" + "0" * 32,
           "conclusion": "cancelled", "status": "completed", "head_branch": "docs/x",
           "workflow_id": 7, "created_at": "2026-10-30T20:00:00Z"}
    # The head's OTHER check-runs (the #2116 read): an empty list means nothing was posted beside the
    # judged workflow, so these cases still test exactly the decision/supersede logic they name.
    payloads = {
        "/commits/": {"check_runs": [], "total_count": 0},
        "/actions/runs/41134761297": run,
        "/actions/runs/41134761297/jobs": {"jobs": CANCELLED_FANOUT, "total_count": 3},
        "/actions/runs/41134761297/artifacts": artifacts,
        "/actions/runs?branch=docs/x": runs,
    }
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import json, sys\n"
        f"payloads = {payloads!r}\n"
        f"decision = {json.dumps(decision_for(DOCS_DECISION_PATH))!r}\n"
        f"artifact_present = {artifact!r}\n"
        "argv = sys.argv[1:]\n"
        "if argv[:1] == ['run']:\n"
        "    d = argv[argv.index('-D') + 1]\n"
        "    import pathlib\n"
        "    p = pathlib.Path(d); p.mkdir(parents=True, exist_ok=True)\n"
        f"    (p / '{cv.ARTIFACT}.json').write_text(decision)\n"
        "    sys.exit(0)\n"
        "path = argv[1].split('repos/o/r', 1)[1]\n"
        "for key in sorted(payloads, key=len, reverse=True):\n"
        "    if path.startswith(key):\n"
        "        print(json.dumps(payloads[key])); sys.exit(0)\n"
        "sys.stderr.write('stub gh: no answer for ' + path + '\\n'); sys.exit(1)\n",
        encoding="utf-8",
    )
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return str(script)


def test_a_cancelled_run_a_later_run_superseded_is_neutral_not_a_pass(tmp_path, monkeypatch, capsys):
    """Every push cancels the run above it: that head is owed nothing, and it still never reads green."""
    # Given a cancelled run with no decision artifact, and a LATER run of the same workflow
    monkeypatch.setenv("CI_VERDICT_GH", _stub_gh(tmp_path, artifact=False, later_run=True))
    checks = tmp_path / "check-run.json"

    # When  the verdict runs against the API (through the stub `gh`)
    rc = cv.main(["--repo", "o/r", "--run-id", "41134761297", "--check-run-out", str(checks)])
    out = capsys.readouterr().out

    # Then  it exits 0 — the red would be noise on a head a newer run owns — and says why
    assert rc == 0, out
    assert "SUPERSEDED by run 41134761300" in out, out

    # And  the check-run is NEUTRAL: never `success`, because this head has no verdict
    payload = json.loads(checks.read_text(encoding="utf-8"))
    assert payload["conclusion"] == "neutral", payload


def test_a_rerun_supersedes_the_attempt_it_replaced_even_with_the_same_created_at(monkeypatch):
    """#1250 Finding A: a re-run keeps the run id and created_at, bumping only run_attempt — so
    `superseding_run` must return the newer attempt as the superseder, never read attempt-1 as
    this head's final conclusion."""

    run = {"id": 41134761297, "workflow_id": 7, "head_branch": "docs/x",
           "created_at": "2026-10-30T20:00:00Z", "run_attempt": 1, "conclusion": "cancelled"}
    listing = {"workflow_runs": [
        {"id": 41134761297, "workflow_id": 7, "head_branch": "docs/x",
         "created_at": "2026-10-30T20:00:00Z", "run_attempt": 1, "conclusion": "cancelled"},
        {"id": 41134761297, "workflow_id": 7, "head_branch": "docs/x",
         "created_at": "2026-10-30T20:00:00Z", "run_attempt": 2, "conclusion": "success"},
    ]}
    monkeypatch.setattr(cv, "_api", lambda path: listing)

    superseding = cv.superseding_run("o/r", run)

    assert superseding is not None
    assert superseding.get("run_attempt") == 2


def test_a_truncated_run_listing_is_not_a_verdict_even_when_a_superseder_hides(monkeypatch):
    """#1582: `superseding_run` must refuse (never reach a verdict) when the managed listing is
    truncated — the same invariant `jobs_of` already holds. A branch with more than the returned
    page of 50 runs that cannot prove its newest superseder must not post a false `failure`."""

    run = {"id": 41134761297, "workflow_id": 7, "head_branch": "main",
           "created_at": "2026-10-30T20:00:00Z", "run_attempt": 1, "conclusion": "cancelled"}
    # total_count says 51 (matching branch=main's 2500 measured on 2026-11-02, shrunk for the
    # fixture) while the implementation-supplied page holds 50 runs with no same-workflow later run.
    page = [{"id": 100000 + i, "workflow_id": 7, "head_branch": "main",
             "created_at": "2026-10-30T19:00:00Z", "run_attempt": 1, "conclusion": "success"}
            for i in range(50)]
    listing = {"workflow_runs": page, "total_count": 51}
    monkeypatch.setattr(cv, "_api", lambda path: listing)

    # Pre-fix the listing returned the truncated page verbatim: `superseding_run` saw no later
    # same-workflow run and would have returned None — a false-red on a superseded head. The guard
    # must now refuse instead of silently returning that wrong verdict.
    try:
        cv.superseding_run("o/r", run)
    except RuntimeError as exc:
        assert "truncated listing" in str(exc)
        return
    raise AssertionError("superseding_run accepted a truncated listing as a verdict")


def test_a_non_truncated_listing_still_finds_the_superseder(monkeypatch):
    """#1582 acceptance #2: when the listing is NOT truncated the guard is silent — a later
    same-workflow same-branch run still wins, exactly as before."""

    run = {"id": 1, "workflow_id": 7, "head_branch": "main",
           "created_at": "2026-10-30T20:00:00Z", "run_attempt": 1, "conclusion": "cancelled"}
    latest = {"id": 2, "workflow_id": 7, "head_branch": "main",
              "created_at": "2026-10-30T21:00:00Z", "run_attempt": 1, "conclusion": "success"}
    listing = {"workflow_runs": [{"id": 1, "workflow_id": 7, "head_branch": "main",
                                  "created_at": "2026-10-30T20:00:00Z", "run_attempt": 1},
                                 latest], "total_count": 2}
    monkeypatch.setattr(cv, "_api", lambda path: listing)

    superseding = cv.superseding_run("o/r", run)

    assert superseding is not None
    assert superseding.get("id") == 2


def test_a_multi_page_listing_is_fully_walked_and_still_finds_the_superseder(monkeypatch):
    """#1617: a busy branch (`main` reports 2500+ runs) is split across API pages — the fetch must
    walk every page so a later run on a far page is still seen. One page of a healthy multi-page
    listing is NOT truncation; only a real shortfall is."""

    run = {"id": 1, "workflow_id": 7, "head_branch": "main",
           "created_at": "2026-10-30T20:00:00Z", "run_attempt": 1, "conclusion": "cancelled"}
    # 150 runs total (two full pages of a per_page=100 walk + a 50-row tail), the superseder last.
    page1 = [{"id": 100000 + i, "workflow_id": 7, "head_branch": "main",
              "created_at": "2026-10-30T18:00:00Z", "run_attempt": 1}
             for i in range(100)]
    page2 = [{"id": 100100 + i, "workflow_id": 7, "head_branch": "main",
              "created_at": "2026-10-30T19:00:00Z", "run_attempt": 1}
             for i in range(49)]
    superseder = {"id": 999, "workflow_id": 7, "head_branch": "main",
                  "created_at": "2026-10-30T21:00:00Z", "run_attempt": 1}
    page2.append(superseder)
    pages = {1: {"workflow_runs": page1, "total_count": 150},
             2: {"workflow_runs": page2, "total_count": 150}}

    def fake_api(path):
        page = 1
        marker = "&page="
        idx = path.find(marker)
        if idx != -1:
            page = int(path[idx + len(marker):].split("&")[0])
        return pages.get(page, {"workflow_runs": [], "total_count": 150})
    monkeypatch.setattr(cv, "_api", fake_api)

    superseding = cv.superseding_run("o/r", run)

    assert superseding is not None
    assert superseding.get("id") == 999


def test_a_genuinely_short_listing_still_raises_even_when_spread_across_pages(monkeypatch):
    """#1617/#1582: pagination fixes a FALSE truncation, never a real one. A listing whose pages
    together still fall short of `total_count` must refuse — the #1582/#1610 guard still binds.
    Here total_count=150 but the pages only ever deliver 100 rows."""

    run = {"id": 1, "workflow_id": 7, "head_branch": "main",
           "created_at": "2026-10-30T20:00:00Z", "run_attempt": 1, "conclusion": "cancelled"}
    page = [{"id": 100000 + i, "workflow_id": 7, "head_branch": "main",
             "created_at": "2026-10-30T18:00:00Z", "run_attempt": 1}
            for i in range(100)]
    pages = {1: {"workflow_runs": page, "total_count": 150},
             2: {"workflow_runs": [], "total_count": 150}}
    # the stale page is what a retried run leaves: page 2 empty, total still 150.

    def fake_api(path):
        marker = "&page="
        idx = path.find(marker)
        pg = int(path[idx + len(marker):].split("&")[0]) if idx != -1 else 1
        return pages.get(pg, {"workflow_runs": [], "total_count": 150})
    monkeypatch.setattr(cv, "_api", fake_api)

    try:
        cv.superseding_run("o/r", run)
    except RuntimeError as exc:
        assert "truncated listing" in str(exc)
        return
    raise AssertionError("superseding_run accepted a genuinely short multi-page listing as a verdict")


def test_a_multi_page_check_run_listing_is_fully_walked(monkeypatch):
    """#2156: a busy head exceeds one API page of 100 check-runs — the fetch must walk every page.

    Measured 2026-11-08 on a `push` to `main` at head `520db900` (CI run `42452592982`): the head
    reported **192** check-runs and a single page returned 100. The pre-fix read refused a one-page
    listing as "truncated" (`head ... reports 192 check-run(s) and one page returned 100`), so the
    verdict exited 2 and the head carried no `ci-verdict` row at all — the defect behind #2156. A
    well-formed two-page listing is NOT truncation; the guard must only refuse a genuine shortfall.
    """
    # 192 check-runs across two full pages (per_page=100: 100 + 92).
    page1 = [{"id": 300000 + i} for i in range(100)]
    page2 = [{"id": 300100 + i} for i in range(92)]
    pages = {"": {"check_runs": page1, "total_count": 192},
             "&page=2": {"check_runs": page2, "total_count": 192}}

    def fake_api(path):
        suffix = path.split("filter=latest", 1)[1] if "filter=latest" in path else ""
        return pages.get(suffix, {"check_runs": [], "total_count": 192})

    monkeypatch.setattr(cv, "_api", fake_api)

    rows = cv.check_runs_of("o/r", "5" * 40)

    assert len(rows) == 192, len(rows)
    assert {r["id"] for r in rows} == set(range(300000, 300192))


def test_a_genuinely_short_check_run_listing_still_raises(monkeypatch):
    """#2156/#1617: pagination fixes a FALSE truncation, never a real one — the guard still binds.

    A listing whose pages together still fall short of `total_count` (here 192 total, the pages only
    ever deliver 100) must refuse, exactly like `branch_runs` — a short listing is never a verdict.
    """
    page1 = [{"id": 300000 + i} for i in range(100)]
    pages = {"": {"check_runs": page1, "total_count": 192},
             "&page=2": {"check_runs": [], "total_count": 192}}

    def fake_api(path):
        suffix = path.split("filter=latest", 1)[1] if "filter=latest" in path else ""
        return pages.get(suffix, {"check_runs": [], "total_count": 192})

    monkeypatch.setattr(cv, "_api", fake_api)

    try:
        cv.check_runs_of("o/r", "5" * 40)
    except RuntimeError as exc:
        assert "truncated listing" in str(exc)
        return
    raise AssertionError("check_runs_of accepted a genuinely short multi-page listing as a verdict")


def test_a_run_listing_that_drifts_mid_walk_is_re_walked_not_refused(monkeypatch, capsys):
    """#5897: a walk that ends short of a `total_count` that moved mid-walk is drift, not truncation.

    Measured 2026-12-04 on the two `ci-verdict` runs that judged the
    `fix/engine-base-tags-internal-only` lane (47356884257, 47356841352): the branch listing
    reported 487 runs and the pages delivered 486, so the judge exited 2 and the head carried no
    `ci-verdict` row. A walk of the same branch minutes later was whole (490 = 100+100+100+100+90).
    The first walk falls short; the second walk, over a settled snapshot, is complete — and the
    verdict must reach a decision, not refuse.
    """
    rows = [{"id": 900000 + i, "workflow_id": 7, "head_branch": "fix/x",
             "created_at": "2026-12-04T14:00:00Z", "run_attempt": 1} for i in range(486)]
    state = {"walk": 1}

    def fake_api(path):
        marker = "&page="
        idx = path.find(marker)
        pg = int(path[idx + len(marker):].split("&")[0]) if idx != -1 else 1
        if pg > 5:                      # the exhausted page ends THIS snapshot walk
            state["walk"] += 1
            return {"workflow_runs": [], "total_count": 487}
        # walk 1: one run was created while the pages were being read, so every page still says 487
        return {"workflow_runs": rows[(pg - 1) * 100:pg * 100],
                "total_count": 487 if state["walk"] == 1 else 486}

    monkeypatch.setattr(cv, "_api", fake_api)
    monkeypatch.setattr(cv, "DRIFT_RETRY_DELAY", 0)

    out = cv.branch_runs("o/r", "fix/x")

    assert len(out) == 486, len(out)
    logged = capsys.readouterr().out
    assert "listing drift" in logged, logged
    assert "486 of the reported 487" in logged, logged


def test_a_genuinely_short_run_listing_is_refused_after_the_bounded_re_walks(monkeypatch):
    """#5897 keeps the #1582/#1610 guard binding: a listing short on EVERY walk is still refused.

    The drift tolerance must never turn a real truncation into a verdict: total 150, the pages only
    ever deliver 100, three walks deep — the refusal still names `truncated listing`, so every
    consumer of that string (the reactor, the sweep, these tests) keeps working.
    """
    page = [{"id": 100000 + i, "workflow_id": 7, "head_branch": "main",
             "created_at": "2026-10-30T18:00:00Z", "run_attempt": 1} for i in range(100)]
    walks = {"n": 0}

    def fake_api(path):
        marker = "&page="
        idx = path.find(marker)
        pg = int(path[idx + len(marker):].split("&")[0]) if idx != -1 else 1
        if pg == 1:
            walks["n"] += 1
            return {"workflow_runs": page, "total_count": 150}
        return {"workflow_runs": [], "total_count": 150}

    monkeypatch.setattr(cv, "_api", fake_api)
    monkeypatch.setattr(cv, "DRIFT_RETRY_DELAY", 0)

    try:
        cv.branch_runs("o/r", "main")
    except RuntimeError as exc:
        assert "truncated listing" in str(exc), str(exc)
        assert "150 run(s) and the pages returned 100" in str(exc), str(exc)
        assert walks["n"] == cv.DRIFT_RETRIES, walks["n"]
        return
    raise AssertionError("branch_runs accepted a genuinely short listing as a verdict")


def test_the_drift_re_walk_is_bounded_so_a_verdict_never_loops(monkeypatch):
    """#5897: a listing that drifts forever is re-walked `DRIFT_RETRIES` times, then refused.

    The tolerance cannot become an infinite poll of a busy branch: the walk count is exactly
    `DRIFT_RETRIES`, and the verdict then refuses with the last attempt's numbers.
    """
    calls = {"n": 0}

    def fake_api(path):
        calls["n"] += 1
        marker = "&page="
        idx = path.find(marker)
        pg = int(path[idx + len(marker):].split("&")[0]) if idx != -1 else 1
        if pg == 1:
            return {"workflow_runs": [{"id": 1, "workflow_id": 7, "head_branch": "main",
                                       "created_at": "2026-10-30T18:00:00Z", "run_attempt": 1}],
                    "total_count": 2}
        return {"workflow_runs": [], "total_count": 2}

    monkeypatch.setattr(cv, "_api", fake_api)
    monkeypatch.setattr(cv, "DRIFT_RETRY_DELAY", 0)

    try:
        cv.branch_runs("o/r", "main")
    except RuntimeError as exc:
        assert "truncated listing" in str(exc), str(exc)
        # one page-1 fetch plus one exhausted page per walk, exactly DRIFT_RETRIES walks
        assert calls["n"] == 2 * cv.DRIFT_RETRIES, calls["n"]
        return
    raise AssertionError("branch_runs looped on a permanently drifting listing")


def test_a_check_run_listing_that_drifts_mid_walk_is_re_walked(monkeypatch):
    """#5897: the head's check-run listing gets the same bounded re-walk as the run listing.

    Same shape as the branch case: walk 1 reports 192 and delivers 191 (a check was posted while the
    pages were read), walk 2 reports 191 and delivers all 191. The verdict reads the settled snapshot.
    """
    rows = [{"id": 300000 + i} for i in range(191)]
    state = {"walk": 1}

    def fake_api(path):
        suffix = path.split("filter=latest", 1)[1] if "filter=latest" in path else ""
        if suffix == "&page=3":         # the exhausted page ends THIS snapshot walk
            state["walk"] += 1
            return {"check_runs": [], "total_count": 192}
        # walk 1: 100 + 91 rows delivered while the total had already moved to 192
        return {"check_runs": rows[:100] if suffix == "" else rows[100:],
                "total_count": 192 if state["walk"] == 1 else 191}

    monkeypatch.setattr(cv, "_api", fake_api)
    monkeypatch.setattr(cv, "DRIFT_RETRY_DELAY", 0)

    out = cv.check_runs_of("o/r", "5" * 40)

    assert len(out) == 191, len(out)


def test_an_empty_check_run_listing_is_not_truncation(monkeypatch):
    """A head with no check-runs (`total_count=0`) is a clean empty list, never a shortfall.

    Every `#2116` fixture answers `/commits/` with `check_runs: []` and `total_count: 0`; the fetch
    must return `[]` (so a head with nothing beside the judged workflow is judged clean) rather than
    raising a false truncation on `total_count == 0`.
    """

    def fake_api(path):
        assert "&page=" not in path, "an empty listing must not walk past page 1"
        return {"check_runs": [], "total_count": 0}

    monkeypatch.setattr(cv, "_api", fake_api)

    assert cv.check_runs_of("o/r", "5" * 40) == []



def test_a_cancelled_run_with_no_successor_is_red_even_through_the_api(tmp_path, monkeypatch, capsys):
    # Given a cancelled run with no decision artifact and NO later run
    monkeypatch.setenv("CI_VERDICT_GH", _stub_gh(tmp_path, artifact=False, later_run=False))
    checks = tmp_path / "check-run.json"

    # When  the verdict runs
    rc = cv.main(["--repo", "o/r", "--run-id", "41134761297", "--check-run-out", str(checks)])
    out = capsys.readouterr().out

    # Then  it exits 1 with verdict=none, and the posted check-run is a failure
    assert rc == 1, out
    assert "verdict=none" in out
    assert json.loads(checks.read_text(encoding="utf-8"))["conclusion"] == "failure"


def test_an_artifact_that_exists_but_cannot_be_downloaded_is_an_error_not_a_verdict(
        tmp_path, monkeypatch, capsys):
    """A transport failure must never be dressed up as "nobody decided"."""
    # Given a stub `gh` that lists the artifact and then fails to download it
    broken = tmp_path / "gh-broken"
    payloads = {
        "/actions/runs/41134761297": {"id": 41134761297, "name": "CI", "head_sha": "a" * 40,
                                      "head_branch": "docs/x", "workflow_id": 7,
                                      "created_at": "2026-10-30T20:00:00Z",
                                      "conclusion": "cancelled", "status": "completed"},
        "/actions/runs/41134761297/jobs": {"jobs": CANCELLED_FANOUT, "total_count": 3},
        "/actions/runs/41134761297/artifacts": {"artifacts": [{"name": cv.ARTIFACT}]},
    }
    broken.write_text(
        "#!/usr/bin/env python3\n"
        "import json, sys\n"
        f"payloads = {payloads!r}\n"
        "argv = sys.argv[1:]\n"
        "if argv[:1] == ['run']:\n"
        "    sys.stderr.write('HTTP 502\\n'); sys.exit(1)\n"
        "path = argv[1].split('repos/o/r', 1)[1]\n"
        "for key, value in payloads.items():\n"
        "    if path.startswith(key):\n"
        "        print(json.dumps(value)); sys.exit(0)\n"
        "sys.stderr.write('no answer\\n'); sys.exit(1)\n",
        encoding="utf-8")
    broken.chmod(broken.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("CI_VERDICT_GH", str(broken))

    # When  the verdict runs
    rc = cv.main(["--repo", "o/r", "--run-id", "41134761297"])

    # Then  it is exit 2 with a FAILED line — never a `none` verdict that reads as a clean answer
    assert rc == cv.EXIT_ERROR
    err = capsys.readouterr().err
    assert "FAILED" in err and "could not reach a verdict" in err, err


# ---- 8. the wiring: published by ci.yml, consumed by ci-verdict.yml ------------------

def _workflow(name: str) -> dict:
    import yaml
    return yaml.safe_load((WF / name).read_text(encoding="utf-8"))


def _on(wf: dict) -> dict:
    """`on:` — YAML 1.1 reads the bare key as the boolean `True` (as `tests/test_ci_concurrency` does)."""
    return wf.get("on") or wf.get(True) or {}


def test_ci_yml_publishes_the_decision_artifact_the_verdict_reads():
    # Given ci.yml's guard job
    wf = _workflow("ci.yml")
    steps = wf["jobs"]["guard"]["steps"]
    runs = " ".join(step.get("run") or "" for step in steps)
    uses = [step for step in steps if step.get("uses", "").startswith("actions/upload-artifact")]

    # Then  the classifier runs through the make target, writing the decision
    assert "make ci-scope BASE=" in runs and "make ci-scope ALL=1" in runs, runs
    assert 'DECISION="$RUNNER_TEMP/ci-scope-decision.json"' in runs

    # And  the artifact is uploaded under the name the verdict reads, and a missing file is an error
    assert len(uses) == 1, [s.get("uses") for s in steps]
    assert uses[0]["with"]["name"] == cv.ARTIFACT
    assert uses[0]["with"]["if-no-files-found"] == "error"


def test_the_verdict_workflow_watches_ci_and_posts_the_check_run():
    # Given the consumer workflow
    wf = _workflow("ci-verdict.yml")
    on = _on(wf)
    jobs = wf["jobs"]

    # Then  it fires on CI's completion — any conclusion, or a cancelled run is never judged
    assert on["workflow_run"]["types"] == ["completed"]
    assert "CI" in on["workflow_run"]["workflows"]

    # And  it holds the write a check-run needs, and no other write
    assert wf["permissions"]["checks"] == "write"
    assert "contents" not in wf["permissions"] or wf["permissions"]["contents"] == "read"

    # And  no job skips itself: the verdict runs for a cancelled run, which is the whole point
    assert all("if" not in job or "always()" in str(job["if"]) for job in jobs.values()), jobs

    # And  the verdict is a make target, and the payload it wrote is what gets posted
    text = (WF / "ci-verdict.yml").read_text(encoding="utf-8")
    assert "make ci-verdict REPO=" in text
    assert 'gh api -X POST "repos/$REPO/check-runs" --input "$CHECKS_FILE"' in text
    assert "CHECK_RUN_OUT=" in text


def test_the_run_failure_reactor_consumes_a_red_verdict_by_manual_dispatch():
    """A red verdict must still have a consumer (`run-failure-reactor`), or this is a control
    nobody watches. Since #2293 the reactor is MANUAL-ONLY: it no longer auto-fires on a
    `workflow_run:[completed]` event, it is dispatched by a human who passes the run that went red.
    The verdict's check-run names that run (`run <id>` in the summary `make ci-verdict` posts), so
    the two stay wired — the routing moved from a `workflow_run` roster to a `workflow_dispatch`
    `run_id` input. A re-added `workflow_run`/`schedule` trigger is the very shape the owner
    reversed, and `make check-workflows`' manual-only rule refuses it (#2293).
    """
    reactor = _workflow("run-failure-reactor.yml")
    on = _on(reactor)

    # Then  the reactor triggers ONLY on a manual dispatch (no workflow_run/schedule auto-trigger)…
    assert set(on.keys()) == {"workflow_dispatch"}, on
    # …the dispatch carries the ONE required input a human uses to route a red verdict's run…
    run_id = on["workflow_dispatch"]["inputs"]["run_id"]
    assert run_id["required"] is True, run_id
    # …and the ci-verdict workflow is still consumed: `make check-workflows`' manual-only guard
    # (scripts/check_workflows.py::check_manual_only) refuses a re-added non-dispatch trigger on
    # this file, so the manual contract is a gate, not a comment (measured both directions in
    # tests/test_workflows_valid.py).
    assert _workflow("fix-bot.yml") and _on(_workflow("fix-bot.yml")), "the fix-bot is manual-only too"


def test_the_judge_job_key_does_not_collide_with_the_authoritative_check_run_name():
    """GitHub's auto job check-run is named after the job KEY on the DEFAULT-branch head, so a
    `judge`-shaped run judging a PR must not also be named `verdict` (#1871).

    Before #1871 the job key was `verdict`, so a green `main` tip showed BOTH the posted
    `ci-verdict: success` (the tip's own verdict, posted at the judged head by #1864) AND an auto
    `verdict` job row that belonged to a judged PR (measured at `5bb742b2c2`, runs `42244374725` /
    `42244789060`, grading PR #1870's stale base). A reader on the tip could not tell the red apart
    from a tip failure. The job is renamed `judge` so the ONLY "verdict"-named check-run is the
    posted, authoritative one.
    """
    wf = _workflow("ci-verdict.yml")
    assert "verdict" not in wf["jobs"], wf["jobs"].keys()
    assert "judge" in wf["jobs"], wf["jobs"].keys()
    # the authoritative posted check-run keeps its distinct, reader-facing name
    text = (WF / "ci-verdict.yml").read_text(encoding="utf-8")
    assert "make ci-verdict REPO=" in text
    assert "ci-verdict" not in wf["jobs"], "the auto job row must not steal the posted check-run name"


# ---- 9. a post-merge straggler (a run on a branch whose PR is already merged) ----------

#: Run 41948125618 @ 8bc3be7d — measured 2026-11-05. A `pull_request` run created 01:22:53Z, ~24
#: min after #1737 merged (00:58:13Z) on a branch since deleted; `pull_requests` came back `[]`.
MERGED_PR = {"number": 1737, "state": "closed", "merged": True, "head": {"sha": "8bc3be7d" + "0" * 33}}
OPEN_PR = {"number": 111, "state": "open", "merged": False, "head": {"sha": "8bc3be7d" + "0" * 33}}


def test_merged_pr_run_detects_a_run_whose_pull_request_is_merged(monkeypatch):
    """The straggler's own run row carries `pull_requests` when the branch still resolves."""
    run = {"event": "pull_request", "pull_requests": [{"number": 1737}]}
    monkeypatch.setattr(cv, "_api", lambda path: MERGED_PR)

    assert cv.merged_pr_run("o/r", run) == MERGED_PR


def test_merged_pr_run_resolves_a_deleted_branch_by_head_sha(monkeypatch):
    """`pull_requests` is `[]` once the branch is deleted — fall back to a head-sha lookup."""
    calls = []

    def fake_api(path):
        calls.append(path)
        return [MERGED_PR]

    run = {"event": "pull_request", "pull_requests": [],
           "head_branch": "fix/top-tier-pick-size-threshold", "head_sha": "8bc3be7d" + "0" * 33}
    monkeypatch.setattr(cv, "_api", fake_api)

    assert cv.merged_pr_run("o/r", run) == MERGED_PR
    assert any("state=all&head=fix/top-tier-pick-size-threshold" in c for c in calls), calls


def test_merged_pr_run_returns_none_for_an_open_or_unmerged_pr(monkeypatch):
    """A PR that is NOT yet merged is not a straggler — its run can still decide, so it stays judged."""
    monkeypatch.setattr(cv, "_api", lambda path: OPEN_PR)
    run = {"event": "pull_request", "pull_requests": [{"number": 111}]}

    assert cv.merged_pr_run("o/r", run) is None


def test_merged_pr_run_ignores_non_pull_request_events():
    """A `push`-event run on a branch is not a straggler — only PR runs can have a merged PR."""
    assert cv.merged_pr_run("o/r", {"event": "push", "head_branch": "main"}) is None


def _stub_gh_straggler(tmp_path: Path, pr) -> str:
    """A `gh` that answers the verdict's calls PLUS the merged-PR lookup, driving the real logic."""
    script = tmp_path / "gh"
    run = {"id": 41948125618, "name": "CI", "head_sha": "8bc3be7d" + "0" * 33,
           "conclusion": "failure", "status": "completed",
           "head_branch": "fix/top-tier-pick-size-threshold", "workflow_id": 7,
           "created_at": "2026-11-05T01:22:53Z", "event": "pull_request",
           "pull_requests": []}
    runs = {"workflow_runs": [run], "total_count": 1}
    artifacts = {"artifacts": []}
    straggler_jobs = [
        {"name": "guard", "status": "completed", "conclusion": "failure"},
        {"name": "linux", "status": "completed", "conclusion": "skipped"},
        {"name": "ci-images", "status": "completed", "conclusion": "skipped"},
    ]
    payloads = {
        "/commits/": {"check_runs": [], "total_count": 0},
        "/actions/runs/41948125618": run,
        "/actions/runs/41948125618/jobs": {"jobs": straggler_jobs, "total_count": 3},
        "/actions/runs/41948125618/artifacts": artifacts,
        "/actions/runs?branch=fix/top-tier-pick-size-threshold": runs,
        "/pulls?state=all&head=fix/top-tier-pick-size-threshold": [pr],
    }
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import json, sys\n"
        f"payloads = {payloads!r}\n"
        f"merged = {json.dumps(pr)!r}\n"
        "argv = sys.argv[1:]\n"
        "if argv[:1] == ['run']:\n"
        "    d = argv[argv.index('-D') + 1]\n"
        "    import pathlib\n"
        "    p = pathlib.Path(d); p.mkdir(parents=True, exist_ok=True)\n"
        "    sys.exit(0)\n"
        "path = argv[1].split('repos/o/r', 1)[1]\n"
        "for key in sorted(payloads, key=len, reverse=True):\n"
        "    if path.startswith(key):\n"
        "        print(json.dumps(payloads[key])); sys.exit(0)\n"
        "if path.startswith('/pulls?'):\n"
        "    print(json.dumps([merged])); sys.exit(0)\n"
        "sys.stderr.write('stub gh: no answer for ' + path + '\\n'); sys.exit(1)\n",
        encoding="utf-8",
    )
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return str(script)


def test_a_merged_branch_straggler_is_neutral_never_red(tmp_path, monkeypatch, capsys):
    """#1730-class: a run on a branch whose PR already merged can never publish a scope decision, and
    must not red the head — neutral, exactly like a superseded head."""
    monkeypatch.setenv("CI_VERDICT_GH", _stub_gh_straggler(tmp_path, MERGED_PR))
    checks = tmp_path / "check-run.json"

    rc = cv.main(["--repo", "o/r", "--run-id", "41948125618", "--check-run-out", str(checks)])
    out = capsys.readouterr().out

    # Then  it exits 0 (no red on a straggler) and names the reason
    assert rc == 0, out
    assert "MERGED-BRANCH STRAGGLER" in out and "#1737" in out, out

    # And  the check-run is NEUTRAL: never success, so the head never reads as a pass
    payload = json.loads(checks.read_text(encoding="utf-8"))
    assert payload["conclusion"] == "neutral", payload


def test_an_open_pr_run_with_no_decision_is_still_red(tmp_path, monkeypatch, capsys):
    """The gate must not be weakened: an open PR's run with no decision still reds — only a MERGED
    PR's straggler is neutral."""
    monkeypatch.setenv("CI_VERDICT_GH", _stub_gh_straggler(tmp_path, OPEN_PR))
    checks = tmp_path / "check-run.json"

    rc = cv.main(["--repo", "o/r", "--run-id", "41948125618", "--check-run-out", str(checks)])
    out = capsys.readouterr().out

    # Then  it still reds (no decision + a failing guard, no merged PR to make it neutral),
    # and the straggler path is NOT taken — the gate is not weakened
    assert rc == 1, out
    assert "MERGED-BRANCH STRAGGLER" not in out, out
    payload = json.loads(checks.read_text(encoding="utf-8"))
    assert payload["conclusion"] == "failure", payload


def test_the_dispatch_rejudge_path_is_declared_and_self_sufficient_for_head():
    """PR #1887 (issue #1886): ci-verdict.yml MUST declare a workflow_dispatch re-judge (run_id input)
    and, for a bare run_id dispatch (no head_sha input), resolve HEAD_SHA from the judged run itself —
    never post a check-run with an empty head. The auto workflow_run path is unchanged."""
    wf = _workflow("ci-verdict.yml")
    on = _on(wf)
    disp = on.get("workflow_dispatch") or {}
    inputs = (disp.get("inputs") or {})
    # the dispatch trigger with the run_id input the re-judge is driven by
    assert "workflow_run" in on and "workflow_dispatch" in on, list(on)
    assert "run_id" in inputs, inputs
    # the run_id input is required, so a dispatch always names one run to re-judge
    assert inputs["run_id"].get("required") is True, inputs["run_id"]
    # the made step resolves HEAD_SHA from the run's own head when the input is omitted
    text = (WF / "ci-verdict.yml").read_text(encoding="utf-8")
    assert "$RUNNER_TEMP/verdict/head_sha" in text          # we persist the resolved head
    assert "gh api \"repos/$REPO/actions/runs/$RUN_ID\"" in text  # we read the run's head via API
    assert "cat \"$RUNNER_TEMP/verdict/head_sha\"" in text   # the make step consumes the file
    # the auto workflow_run trigger is not displaced by the addition
    assert on["workflow_run"]["types"] == ["completed"]
    assert "CI" in on["workflow_run"]["workflows"]


# ---- 10. #2116: a red this verdict did not judge is NAMED, never a plain success ------

#: Run 42440650801 — the `engine-build-pr-trigger` run on PR #1982's head `aeac049f`, exactly as the
#: specimen table in #2116 records it: the verdict judged only `CI` and posted `success` beside this.
SPECIMEN_RED_URL = "https://github.com/asimov-agent/llgenie/actions/runs/42440650801/job/128608980091"
SPECIMEN_CI_URL = "https://github.com/asimov-agent/llgenie/actions/runs/42440650781/job/128609091467"

#: The head's check-runs, abridged to the two that matter plus the verdict's own posted row.
SPECIMEN_CHECKS = [
    {"name": "linux / unit", "conclusion": "success", "status": "completed",
     "details_url": SPECIMEN_CI_URL},
    {"name": "trigger", "conclusion": "failure", "status": "completed",
     "details_url": SPECIMEN_RED_URL},
    {"name": "ci-verdict", "conclusion": "success", "status": "completed",
     "details_url": "https://github.com/asimov-agent/llgenie/runs/128612503555"},
]


def _specimen_api(monkeypatch):
    """The Actions `runs/<id>` read `workflow_of()` makes — the external system, never the logic."""
    def fake_api(path: str):
        if "/actions/runs/42440650801" in path:
            return {"name": "engine-build-pr-trigger — a pin-bump PR starts the producer and waits on it "
                            "(issue",  # GitHub TRUNCATES a run's name; the path is the identity
                    "path": ".github/workflows/engine-build-pr-trigger.yml"}
        if "/actions/runs/42440650781" in path:
            return {"name": "CI", "path": ".github/workflows/ci.yml"}
        raise AssertionError(f"unexpected API path: {path}")
    monkeypatch.setattr(cv, "_api", fake_api)


def test_the_1982_specimen_names_the_unjudged_red_and_its_run_id(monkeypatch):
    """The measured #2116 state: a green judged run and a red `engine-build-pr-trigger` beside it."""
    # Given the specimen head's check-runs
    _specimen_api(monkeypatch)

    # When  the verdict asks which of them it did not judge
    reds = cv.unjudged_reds("asimov-agent/llgenie", "aeac049f", {"ci.yml"}, SPECIMEN_CHECKS)

    # Then  exactly one is named, with the workflow and the run id the table records
    assert len(reds) == 1, reds
    assert reds[0]["name"] == "trigger"
    assert reds[0]["conclusion"] == "failure"
    assert reds[0]["workflow"].startswith("engine-build-pr-trigger")
    assert reds[0]["run_id"] == "42440650801"
    assert reds[0]["details_url"] == SPECIMEN_RED_URL


def test_a_judged_workflows_red_and_the_verdicts_own_row_are_not_unjudged(monkeypatch):
    """A `CI` red is the judged run's business, and `ci-verdict` is the answer being posted."""
    _specimen_api(monkeypatch)
    rows = [
        {"name": "linux / unit", "conclusion": "failure", "details_url": SPECIMEN_CI_URL},
        {"name": "ci-verdict", "conclusion": "failure",
         "details_url": "https://github.com/asimov-agent/llgenie/runs/128612503555"},
        {"name": "linux / lint", "conclusion": "skipped", "details_url": SPECIMEN_CI_URL},
    ]

    reds = cv.unjudged_reds("asimov-agent/llgenie", "aeac049f", {"ci.yml"}, rows)

    assert reds == [], reds


def test_the_verdicts_own_judge_rows_are_not_unjudged_reds(monkeypatch):
    # A `judge`/`guard` job-row from THIS workflow at the head is the verdict's own footprint, not
    # a red it did not judge (#2221). A `workflow_run` posts those job rows at the default-branch
    # head on every run, so at main 07a7db2a this workflow's own `judge` failure rows were counted
    # as unjudged and re-red the green head — a self-feedback loop. Excluded by workflow FILE
    # (OUR_WORKFLOW_FILE), not by row name.
    def fake_api(path):
        if "/actions/runs/42461521651" in path:
            return {"name": "ci-verdict — holds a finished CI run …",
                    "path": ".github/workflows/ci-verdict.yml"}
        raise AssertionError(f"unexpected API path: {path}")

    monkeypatch.setattr(cv, "_api", fake_api)
    own = "https://github.com/asimov-agent/llgenie/actions/runs/42461521651/job/128671657213"
    rows = [
        {"name": "judge", "conclusion": "failure", "details_url": own},
        {"name": "guard", "conclusion": "success", "details_url": own},
        {"name": "linux / lint", "conclusion": "success", "details_url": SPECIMEN_CI_URL},
    ]
    reds = cv.unjudged_reds("asimov-agent/llgenie", "07a7db2a", {"ci.yml"}, rows)

    assert reds == [], reds


def test_auto_merges_own_cancelled_row_is_a_transient_not_a_blocker(monkeypatch):
    # auto-merge's own `merge=cancelled` at a main push head never reds the verdict (#2221). That
    # row is auto-merge's OWN footprint — the `merge` job is superseded or found nothing new at a
    # `main` push — so it is exempted by WORKFLOW FILE (TRANSIENT_FILES), not by the whole `cancelled`/
    # `neutral` conclusion class. A like conclusion from ANY OTHER workflow still blocks (#2237).
    def fake_api(path):
        if "/actions/runs/42461420528" in path:
            return {"name": "auto-merge", "path": ".github/workflows/auto-merge.yml"}
        raise AssertionError(f"unexpected API path: {path}")

    monkeypatch.setattr(cv, "_api", fake_api)
    rows = [
        {"name": "merge", "conclusion": "cancelled",
         "details_url": "https://github.com/asimov-agent/llgenie/actions/runs/42461420528/job/128671320856"},
        {"name": "linux / unit", "conclusion": "success", "details_url": SPECIMEN_CI_URL},
    ]
    reds = cv.unjudged_reds("asimov-agent/llgenie", "07a7db2a", {"ci.yml"}, rows)

    assert reds == [], reds


def test_a_cancelled_unjudged_row_from_another_workflow_blocks(monkeypatch):
    # #2237: a `cancelled`/`neutral` unjudged row from a workflow OTHER than auto-merge / ci-verdict
    # (engine-build-pr-trigger, holds, ...) IS a red — `auto_merge.RED_CONCLUSIONS` names `cancelled`
    # and `neutral` (#1250 Finding B), so the verdict that ignored it would call a head clean that the
    # merger refuses. The transient exemption is per FILE, never per conclusion class.
    def fake_api(path):
        if "/actions/runs/31337" in path:
            return {"name": "engine-build-pr-trigger",
                    "path": ".github/workflows/engine-build-pr-trigger.yml"}
        raise AssertionError(f"unexpected API path: {path}")

    monkeypatch.setattr(cv, "_api", fake_api)
    rows = [
        {"name": "trigger", "conclusion": "cancelled",
         "details_url": "https://github.com/asimov-agent/llgenie/actions/runs/31337/job/1"},
        {"name": "linux / unit", "conclusion": "success", "details_url": SPECIMEN_CI_URL},
    ]
    reds = cv.unjudged_reds("asimov-agent/llgenie", "aeac049f", {"ci.yml"}, rows)

    assert len(reds) == 1 and reds[0]["name"] == "trigger", reds
    assert reds[0]["conclusion"] == "cancelled", reds
    assert reds[0]["workflow"] == "engine-build-pr-trigger", reds


def test_a_failure_from_an_unjudged_workflow_still_blocks(monkeypatch):
    # The transient exemption is narrow: a genuinely-red conclusion from an unjudged workflow —
    # auto-merge included — still names the red and blocks (#2221 must not weaken #2116).
    def fake_api(path):
        if "/actions/runs/99" in path:
            return {"name": "auto-merge", "path": ".github/workflows/auto-merge.yml"}
        raise AssertionError(f"unexpected API path: {path}")

    monkeypatch.setattr(cv, "_api", fake_api)
    rows = [
        {"name": "merge", "conclusion": "failure",
         "details_url": "https://github.com/asimov-agent/llgenie/actions/runs/99/job/1"},
        {"name": "linux / unit", "conclusion": "success", "details_url": SPECIMEN_CI_URL},
    ]
    reds = cv.unjudged_reds("asimov-agent/llgenie", "07a7db2a", {"ci.yml"}, rows)

    assert len(reds) == 1 and reds[0]["name"] == "merge", reds
    assert reds[0]["conclusion"] == "failure", reds


def test_a_failure_conclusion_is_never_titled_green():
    # [ci_scope] The posted title names the EFFECTIVE verdict: a failure conclusion must never be
    # titled `ci-verdict: green` (#2221, measured at main 07a7db2a / check-run 128671762099).
    bad = cs.check_run_payload(cs.GREEN, "abc", ["x"], conclusion="failure", title="red")
    assert bad["conclusion"] == "failure"
    assert "green" not in bad["output"]["title"], bad["output"]["title"]
    assert bad["output"]["title"].startswith("ci-verdict: red"), bad["output"]["title"]

    # the default path (no override) still maps the verdict's own word
    ok = cs.check_run_payload(cs.GREEN, "abc", ["x"])
    assert ok["output"]["title"].startswith("ci-verdict: green"), ok["output"]["title"]


def _cli_with_checks(tmp_path, checks, run_event=None, fail_job=None) -> tuple[int, Path]:
    jobs = [{"name": "guard", "status": "completed",
             "conclusion": "failure" if fail_job == "guard" else "success"},
            {"name": "ci-images", "status": "completed",
             "conclusion": "failure" if fail_job == "ci-images" else "success"},
            {"name": "linux / unit", "status": "completed", "conclusion": "success"},
            {"name": "linux / lint", "status": "completed", "conclusion": "success"},
            {"name": "linux / install", "status": "completed", "conclusion": "success"},
            {"name": "linux / agents-read", "status": "completed", "conclusion": "success"},
            {"name": "linux / openspec", "status": "completed", "conclusion": "success"},
            {"name": "linux / top-tier (none)", "status": "completed", "conclusion": "success"},
            {"name": "linux / cpu-health", "status": "completed", "conclusion": "success"}]
    jobs_file = tmp_path / "jobs.json"
    jobs_file.write_text(json.dumps({"jobs": jobs, "total_count": len(jobs)}), encoding="utf-8")
    decision_file = tmp_path / "decision.json"
    decision_file.write_text(json.dumps(decision_for(FULL_MATRIX_PATH)), encoding="utf-8")
    checks_file = tmp_path / "checks.json"
    checks_file.write_text(json.dumps({"check_runs": checks, "total_count": len(checks)}),
                           encoding="utf-8")
    out = tmp_path / "check-run.json"
    argv = ["--jobs", str(jobs_file), "--decision", str(decision_file),
            "--checks", str(checks_file), "--head-sha", "aeac049f",
            "--check-run-out", str(out)]
    if run_event is not None:
        argv += ["--run-event", run_event]
    return cv.main(argv), out


def test_green_ci_beside_an_unjudged_red_is_not_posted_as_success(tmp_path, monkeypatch, capsys):
    """The whole defect in one assertion: the judged run is green, the head is NOT clean."""
    _specimen_api(monkeypatch)

    # Given a fully green judged run AND a red check-run from a workflow the verdict never reads
    rc, checks = _cli_with_checks(tmp_path, SPECIMEN_CHECKS)
    out = capsys.readouterr().out

    # Then  the verdict reds, and the output NAMES the check, the workflow and the run id
    assert rc == 1, out
    assert "UNJUDGED RED" in out, out
    assert "'trigger'" in out and "run=42440650801" in out, out
    assert "engine-build-pr-trigger" in out, out

    # And  what is posted on the head is a FAILURE, never a plain success
    payload = json.loads(checks.read_text(encoding="utf-8"))
    assert payload["conclusion"] == "failure", payload
    assert "run=42440650801" in payload["output"]["summary"], payload["output"]["summary"]

    # And  the failure row is never titled green (#2221: the title names the effective verdict)
    assert "green" not in payload["output"]["title"], payload["output"]["title"]
    assert payload["output"]["title"].startswith("ci-verdict: red"), payload["output"]["title"]


def test_the_same_head_with_that_check_green_returns_to_a_clean_verdict(tmp_path, monkeypatch, capsys):
    """The negative control's other half: the identical head, the sibling check green."""
    _specimen_api(monkeypatch)
    checks = [dict(row) for row in SPECIMEN_CHECKS]
    checks[1]["conclusion"] = "success"

    rc, out_file = _cli_with_checks(tmp_path, checks)
    out = capsys.readouterr().out

    # Then  nothing is unjudged and the verdict is a plain success again
    assert rc == 0, out
    assert "UNJUDGED RED" not in out, out
    payload = json.loads(out_file.read_text(encoding="utf-8"))
    assert payload["conclusion"] == "success", payload


# The main-head row set measured on 2026-11-20T21:51Z (issue #2993): main's CI push run
# `44819931621` judged fully green, and the verdict posted `conclusion=failure` (artifact
# `136591838065` at `a4afb185e23900412a5a7a337069daf08324e214`) solely because the head carried
# issue-bot `implement` failures — run `44822618375` (row `136589325345`, superseded) and run
# `44822619990` (row `136589328437`, the named blocker). The production log itself reads
# `run 44819931621 CI head=a4afb18 event=push branch=main conclusion=success`.
MAIN_HEAD_ROWS = [
    {"id": 136589325345, "name": "implement", "conclusion": "failure", "status": "completed",
     "details_url": "https://github.com/asimov-agent/llgenie/actions/runs/44822618375/job/136587778247",
     "app": {"slug": "github-actions"}},
    {"id": 136589328437, "name": "implement", "conclusion": "failure", "status": "completed",
     "details_url": "https://github.com/asimov-agent/llgenie/actions/runs/44822619990/job/136587789021",
     "app": {"slug": "github-actions"}},
    {"id": 136591838065, "name": "ci-verdict", "conclusion": "failure", "status": "completed",
     "details_url": "https://github.com/asimov-agent/llgenie/runs/136591838065"},
]


def _main_head_api(monkeypatch):
    """The Actions `runs/<id>` reads `workflow_of()` makes for the measured issue-bot rows."""
    def fake_api(path: str):
        if "/actions/runs/44822618375" in path or "/actions/runs/44822619990" in path:
            return {"name": "issue-bot — implements ONE issue per run as a reviewable PR (never merges)",
                    "path": ".github/workflows/issue-bot.yml"}
        raise AssertionError(f"unexpected API path: {path}")
    monkeypatch.setattr(cv, "_api", fake_api)


def test_measured_main_head_push_replay_posts_neutral_not_red(tmp_path, monkeypatch, capsys):
    """A green push run at the default branch must not post a red verdict row (#2993)."""
    _main_head_api(monkeypatch)

    # Given  the exact 21:51Z row set, judged with the run's own recorded event: `push`
    rc, out_file = _cli_with_checks(tmp_path, MAIN_HEAD_ROWS, run_event="push")
    out = capsys.readouterr().out

    # Then  the verdict is not red, and it is not called clean either
    assert rc == 0, out
    payload = json.loads(out_file.read_text(encoding="utf-8"))
    assert payload["conclusion"] == "neutral", payload
    assert "red" not in payload["output"]["title"], payload["output"]["title"]

    # And  every unjudged red is still fully named, superseded collapse included
    assert "UNJUDGED RED" in out, out
    assert "run=44822619990" in out, out
    assert "superseded red (not a block)" in out and "run=44822618375" in out, out

    # And  the output states WHY a default-branch head is not reddened
    assert "DEFAULT-BRANCH HEAD" in out, out
    assert "event is 'push'" in out, out


def test_the_same_rows_without_an_event_keep_the_forcing(tmp_path, monkeypatch, capsys):
    """A replay that does not state the event keeps the strict (pull_request) semantics (#2993)."""
    _main_head_api(monkeypatch)

    rc, out_file = _cli_with_checks(tmp_path, MAIN_HEAD_ROWS)
    out = capsys.readouterr().out

    assert rc == 1, out
    payload = json.loads(out_file.read_text(encoding="utf-8"))
    assert payload["conclusion"] == "failure", payload
    assert "DEFAULT-BRANCH HEAD" not in out, out


def test_a_pull_request_event_beside_the_same_red_stays_red(tmp_path, monkeypatch, capsys):
    """The arm never touches a PR head: event `pull_request` keeps the #2116 forcing."""
    _main_head_api(monkeypatch)

    rc, out_file = _cli_with_checks(tmp_path, MAIN_HEAD_ROWS, run_event="pull_request")
    out = capsys.readouterr().out

    assert rc == 1, out
    payload = json.loads(out_file.read_text(encoding="utf-8"))
    assert payload["conclusion"] == "failure", payload
    assert "UNJUDGED RED" in out, out
    assert "DEFAULT-BRANCH HEAD" not in out, out


def test_a_push_run_whose_own_judged_job_failed_keeps_its_failure(tmp_path, monkeypatch, capsys):
    """#2993 reddens nothing that was already red: a judged RED stays red at any event."""
    _main_head_api(monkeypatch)

    rc, out_file = _cli_with_checks(tmp_path, MAIN_HEAD_ROWS, run_event="push",
                                    fail_job="ci-images")
    out = capsys.readouterr().out

    assert rc == 1, out
    payload = json.loads(out_file.read_text(encoding="utf-8"))
    assert payload["conclusion"] == "failure", payload
    assert "DEFAULT-BRANCH HEAD" not in out, out


def test_a_check_run_from_another_app_is_named_not_dropped(monkeypatch):
    """An unresolvable red must fail closed: it is reported under its app, never ignored."""
    rows = [{"name": "external/scan", "conclusion": "failure",
             "details_url": "https://ci.example.com/build/7",
             "app": {"slug": "example-ci"}}]

    reds = cv.unjudged_reds("asimov-agent/llgenie", "aeac049f", {"ci.yml"}, rows)

    assert len(reds) == 1 and reds[0]["workflow"] == "<app: example-ci>", reds
    assert reds[0]["run_id"] == ""


def test_the_blocking_conclusions_are_the_merger_s_rule():
    """The verdict must not call a head clean that `auto_merge.py` will refuse to merge (#1386)."""
    import scripts.auto_merge as am

    assert cv.BLOCKING_CONCLUSIONS == am.RED_CONCLUSIONS, (
        cv.BLOCKING_CONCLUSIONS, am.RED_CONCLUSIONS)
    # #2237: the unjudged-red set must be exactly the merger's block set, never a strict subset — a
    # `cancelled`/`neutral` unjudged row (auto-merge refuses on both, #1250 Finding B) must red the
    # verdict or it will call a head clean the merger refuses. Transients are exempted per WORKFLOW
    # FILE (TRANSIENT_FILES), never by shrinking this conclusion set. This assertion is the pin that
    # would have caught #2231's over-broad exempt-every-cancelled fix: with it, `UNJUDGED_RED_CONCLUSIONS`
    # could not drift to a subset without this test reddening.
    assert cv.UNJUDGED_RED_CONCLUSIONS == am.RED_CONCLUSIONS, (
        cv.UNJUDGED_RED_CONCLUSIONS, am.RED_CONCLUSIONS)


def test_a_run_with_no_head_sha_is_refused_not_assumed_clean(tmp_path, monkeypatch, capsys):
    """The #2116 read needs a head. A run that reports none must exit 2 (no check-run), never a pass."""
    # Given a finished run whose own record carries an empty head_sha
    script = tmp_path / "gh"
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import json, sys\n"
        "payloads = {\n"
        "  '/actions/runs/1': {'id': 1, 'name': 'CI', 'head_sha': '', 'conclusion': 'success',\n"
        "                      'status': 'completed'},\n"
        "  '/actions/runs/1/jobs': {'jobs': [{'name': 'guard', 'status': 'completed',\n"
        "                                      'conclusion': 'success'}], 'total_count': 1},\n"
        "  '/actions/runs/1/artifacts': {'artifacts': []},\n"
        "}\n"
        "path = sys.argv[2].split('repos/o/r', 1)[1]\n"
        "for key in sorted(payloads, key=len, reverse=True):\n"
        "    if path.startswith(key):\n"
        "        print(json.dumps(payloads[key])); sys.exit(0)\n"
        "sys.stderr.write('stub gh: no answer for ' + path + '\\n'); sys.exit(1)\n",
        encoding="utf-8")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("CI_VERDICT_GH", str(script))
    out = tmp_path / "check-run.json"

    # When  the verdict runs against it
    rc = cv.main(["--repo", "o/r", "--run-id", "1", "--check-run-out", str(out)])
    err = capsys.readouterr().err

    # Then  it exits 2 and posts nothing — an unreadable head is not a clean head
    assert rc == 2, err
    assert "no head sha" in err, err
    assert not out.exists(), "a verdict with no head must not be posted"


# --- issue #2885: a head carries every run's rows; the newest CONCLUDED row per
#     (job name, workflow file) owns the head, and an older red it replaced is not a blocker. ---

SUPERSEDE_RED_URL = "https://github.com/asimov-agent/llgenie/actions/runs/5001/job/6001"
SUPERSEDE_GREEN_URL = "https://github.com/asimov-agent/llgenie/actions/runs/5002/job/6002"


def _scope_repeat_rows(newer_conclusion: str | None) -> list:
    """A `scope` red from a since-cleared run and a NEWER `scope` row from a later run of the same
    workflow file — the exact shape measured at PR #2882 head `585b03dd74` (three `scope` rows, two
    success and a dead failure, all at one head, all visible to `check-runs?filter=latest`)."""
    newer: dict = {"name": "scope", "status": "completed",
                   "details_url": SUPERSEDE_GREEN_URL, "id": 7002,
                   "started_at": "2026-11-17T09:00:00Z"}
    if newer_conclusion is not None:
        newer["conclusion"] = newer_conclusion
    else:
        newer["status"] = "in_progress"
    return [
        {"name": "scope", "conclusion": "failure", "status": "completed",
         "details_url": SUPERSEDE_RED_URL, "id": 7001, "started_at": "2026-11-17T08:00:00Z"},
        newer,
        {"name": "linux / unit", "conclusion": "success", "status": "completed",
         "details_url": SPECIMEN_CI_URL},
    ]


def _scope_repeat_api(path: str):
    if "/actions/runs/5001" in path or "/actions/runs/5002" in path:
        return {"name": "PR scope verdict", "path": ".github/workflows/scope.yml"}
    raise AssertionError(f"unexpected API path: {path}")


def test_a_superseded_scope_red_is_not_an_unjudged_red(monkeypatch, capsys):
    """#2885 AC: the dead 08:00 `scope` failure is cleared by the 09:00 `scope` success of the same
    workflow file; the verdict no longer names it, and the log says why it was cleared."""

    monkeypatch.setattr(cv, "_api", _scope_repeat_api)
    reds = cv.unjudged_reds("asimov-agent/llgenie", "585b03dd74", {"ci.yml"},
                            _scope_repeat_rows("success"))
    printed = capsys.readouterr().out

    assert reds == [], reds
    assert "superseded red (not a block)" in printed, printed
    assert "scope" in printed and "5001" in printed, printed


def test_the_newest_scope_red_still_blocks_when_scope_repeats(monkeypatch, capsys):
    """#2885 AC: collapse NEVER erases red — two `scope` failures of the same file: only the OLDER
    one is superseded, and the verdict names the NEWEST red."""

    monkeypatch.setattr(cv, "_api", _scope_repeat_api)
    reds = cv.unjudged_reds("asimov-agent/llgenie", "585b03dd74", {"ci.yml"},
                            _scope_repeat_rows("failure"))
    printed = capsys.readouterr().out

    assert len(reds) == 1, reds
    assert reds[0]["run_id"] == "5002", reds
    assert reds[0]["conclusion"] == "failure", reds
    assert "5001" in printed and "superseded red" in printed, printed


def test_an_unfinished_newer_row_does_not_clear_an_older_red(monkeypatch):
    """#2885 AC: the absence of red is not a pass — a newer `scope` row that has not concluded
    neither supersedes the older failure nor is superseded."""

    monkeypatch.setattr(cv, "_api", _scope_repeat_api)
    reds = cv.unjudged_reds("asimov-agent/llgenie", "585b03dd74", {"ci.yml"},
                            _scope_repeat_rows(None))

    assert len(reds) == 1, reds
    assert reds[0]["run_id"] == "5001", reds


# ---- the stalled-job watchdog's cancel (#2997): the cancelled row is read classified, never silent ----

#: The shape a watchdog cancel leaves on the fan-out (issue #2997): the run was
#: `in_progress` with a stalled `linux/unit`; after `gh run cancel` the classified job row
#: reports `cancelled` and the run's own conclusion is `cancelled` too.
WATCHDOG_CANCELLED_FANOUT = [
    {"name": "guard", "status": "completed", "conclusion": "success"},
    {"name": "ci-images", "status": "completed", "conclusion": "skipped"},
    {"name": "linux", "status": "completed", "conclusion": "cancelled"},
    {"name": "linux/unit", "status": "completed", "conclusion": "cancelled"},
]


def test_a_watchdog_cancelled_stalled_row_reads_through_the_blocking_conclusion_path():
    """issue #2997 AC2 — the cancel ENDS the wedge, and the `cancelled` conclusion it leaves is
    read through `ci_verdict.BLOCKING_CONCLUSIONS` (and the equal `auto_merge.RED_CONCLUSIONS`,
    pinned at `test_the_blocking_conclusions_are_the_merger_s_rule`): the selected
    cancelled row is accounted as unjudged, never as a legitimate skip — a classified answer, not
    the silence #2992's 26-minute wedge produced."""
    import scripts.auto_merge as am

    assert "cancelled" in cv.BLOCKING_CONCLUSIONS, cv.BLOCKING_CONCLUSIONS
    assert "cancelled" in am.RED_CONCLUSIONS, am.RED_CONCLUSIONS

    result = cs.verify(decision_for(FULL_MATRIX_PATH), WATCHDOG_CANCELLED_FANOUT)
    joined = "\n".join(result["lines"])
    assert result["counts"]["skipped_by_decision"] == 0, result["counts"]
    assert "linux/unit cancelled" in joined, joined
    assert result["verdict"] in (cs.NONE, cs.RED), result["lines"]  # never a green
