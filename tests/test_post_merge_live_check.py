"""Tests for scripts/post_merge_live_check.py — the post-merge live verification read (issue #2900).

The read is the landing record: the newest main run of each live battery that actually ran, plus the
check-trend-list-matrix fingerprint. Issue #5886 is why "newest completed run" is not enough: the
batteries share a concurrency group with `cancel-in-progress: false`, so a queued push run is dropped
as `cancelled` when the next run in the group starts, and its jobs can all be `success`. These tests
drive the seams with canned gh payloads (the gh subprocess seam itself is proven live by
`make post-merge-live-check` on the host).
"""
from __future__ import annotations

import ast
import json
from pathlib import Path

from scripts import post_merge_live_check as pmc

REPO = Path(__file__).resolve().parent.parent
TIP = "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2"
GREEN = [{"run_id": 44213000001, "event": "schedule", "conclusion": "success", "status": "completed",
          "head_sha": TIP}]
#: Measured shape of registry-liveness run 47310773975 (issue #5886): cancelled, its only job success.
SUPERSEDED = {"run_id": 47310773975, "event": "push", "conclusion": "cancelled", "status": "completed",
              "head_sha": TIP}
SUCCESSOR = {"run_id": 47311398526, "event": "push", "conclusion": "success", "status": "completed",
             "head_sha": TIP}
IN_FLIGHT = {"run_id": 47311398526, "event": "push", "conclusion": None, "status": "in_progress",
             "head_sha": TIP}
#: GitHub's own spelling of a run that has not started yet (measured on run 47317423286).
NOT_STARTED = {"run_id": 47317423286, "event": "push", "conclusion": None, "status": "pending",
               "head_sha": TIP}


def _runs(monkeypatch, **by_workflow):
    def fake(repo: str, workflow: str):
        return list(by_workflow.get(workflow, GREEN))
    monkeypatch.setattr(pmc, "main_runs", fake)
    monkeypatch.setattr(pmc, "main_tip", lambda repo: TIP)


def _jobs(monkeypatch, failed: bool):
    monkeypatch.setattr(pmc, "jobs_failed", lambda repo, run_id: failed)


def _fingerprint(monkeypatch, green: bool, note: str = ""):
    monkeypatch.setattr(pmc, "_matrix_check", lambda: (green, note))


def test_the_battery_roster_is_exactly_the_two_named_live_batteries():
    # The landing duty names its batteries once; a new battery enters with its issue.
    assert pmc.BATTERIES == ("registry-liveness.yml", "ci-hf-live.yml")


def test_cancelled_is_not_a_red_conclusion_and_in_flight_is_not_a_verdict(monkeypatch):
    # The negative control for #5886: the checker must not read `cancelled` as failure, must not read
    # an unfinished run as a verdict, and must not read only the newest run (that is the supersession bug).
    assert "cancelled" not in pmc.RED_CONCLUSIONS
    assert pmc.PENDING_STATES == frozenset({"in_progress", "queued", "pending"})
    assert not hasattr(pmc, "newest_main_run"), "the single-run seam is the bug issue #5886 fixes"
    verdict = pmc.battery_verdict("o/r", "registry-liveness.yml",
                                  run_reader=lambda repo, wf: [SUPERSEDED, SUCCESSOR],
                                  job_reader=lambda repo, run_id: False)
    assert verdict["state"] == "green" and verdict["superseded"] == [47310773975]


def test_landing_with_both_batteries_green_and_matching_fingerprint_exits_zero(monkeypatch, capsys):
    _runs(monkeypatch, **{wf: GREEN for wf in pmc.BATTERIES})
    _jobs(monkeypatch, False)
    _fingerprint(monkeypatch, True, "[trend-list-matrix] OK tests/fixtures/trend-list-matrix.json")
    assert pmc.main([]) == 0
    out = capsys.readouterr().out
    assert "registry-liveness.yml run=44213000001 event=schedule conclusion=success state=green head=a1b2c3d4e5f6 green=1" in out
    assert "ci-hf-live.yml run=44213000001 event=schedule conclusion=success state=green head=a1b2c3d4e5f6 green=1" in out
    assert "check-trend-list-matrix green=1" in out
    assert "post-merge-live-check: OK" in out


def test_a_red_battery_on_main_exits_nonzero_and_names_the_trend_refresh_action(monkeypatch, capsys):
    _runs(monkeypatch, **{
        "registry-liveness.yml": GREEN,
        "ci-hf-live.yml": [{"run_id": 44212692903, "event": "schedule", "conclusion": "failure",
                            "status": "completed", "head_sha": TIP}],
    })
    _jobs(monkeypatch, False)
    _fingerprint(monkeypatch, True)
    assert pmc.main([]) == 1
    out = capsys.readouterr().out
    assert "ci-hf-live.yml run=44212692903 event=schedule conclusion=failure state=red head=a1b2c3d4e5f6 green=0" in out
    assert "trend-refresh issue" in out


def test_a_green_battery_that_measured_an_older_head_is_red_naming_both_shas(monkeypatch, capsys):
    """The landing head must be the head the run measured (issue #5887).

    Measured 2026-12-04: registry-liveness run 47310773975 was cancelled one second after push run
    47311398526 was created, so a landing in a burst has no battery run of its own — a green run from
    a sibling head certifies a tree that is not the landing.
    """
    _runs(monkeypatch, **{
        "registry-liveness.yml": GREEN,
        "ci-hf-live.yml": [{"run_id": 47310434586, "event": "schedule", "conclusion": "success",
                            "status": "completed",
                            "head_sha": "d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0d0"}],
    })
    _jobs(monkeypatch, False)
    _fingerprint(monkeypatch, True)
    assert pmc.main([]) == 1
    out = capsys.readouterr().out
    assert "state=red head=d0d0d0d0d0d0 green=0" in out
    assert "not the landing head a1b2c3d4e5f6" in out


def test_a_run_dropped_while_queued_is_walked_past_and_named(monkeypatch, capsys):
    # The measured #5886 state: the newest main run is cancelled, the successor is the run that ran.
    _runs(monkeypatch, **{"registry-liveness.yml": [SUPERSEDED, SUCCESSOR]})
    _jobs(monkeypatch, False)
    _fingerprint(monkeypatch, True)
    assert pmc.main(["--workflow", "registry-liveness.yml"]) == 0
    out = capsys.readouterr().out
    assert "run=47311398526" in out
    assert "state=green" in out
    assert "superseded=47310773975" in out


def test_an_in_flight_battery_is_pending_exit_three_never_red(monkeypatch, capsys):
    _runs(monkeypatch, **{"registry-liveness.yml": [IN_FLIGHT]})
    _jobs(monkeypatch, False)
    _fingerprint(monkeypatch, True)
    assert pmc.main(["--workflow", "registry-liveness.yml"]) == 3
    out = capsys.readouterr().out
    assert "state=pending head=a1b2c3d4e5f6 green=0 note=run 47311398526 is still in flight" in out
    assert "PENDING" in out
    assert "NOT DONE" not in out


def test_a_queued_run_counts_as_pending_even_when_an_older_run_succeeded(monkeypatch, capsys):
    # The landing head is the one being measured: a run that has not started yet is not a verdict,
    # however green its predecessor was (issue #5886).
    _runs(monkeypatch, **{"registry-liveness.yml": [NOT_STARTED, SUCCESSOR]})
    _jobs(monkeypatch, False)
    _fingerprint(monkeypatch, True)
    assert pmc.main(["--workflow", "registry-liveness.yml"]) == 3
    out = capsys.readouterr().out
    assert "run=47317423286" in out and "state=pending" in out


def test_a_cancelled_run_whose_own_job_failed_is_still_red(monkeypatch, capsys):
    _runs(monkeypatch, **{"ci-hf-live.yml": [SUPERSEDED, SUCCESSOR]})
    _jobs(monkeypatch, True)
    _fingerprint(monkeypatch, True)
    assert pmc.main(["--workflow", "ci-hf-live.yml"]) == 1
    out = capsys.readouterr().out
    assert "state=red" in out
    assert "cancelled run had a failed job" in out


def test_only_superseded_runs_is_red_never_a_pending_pass(monkeypatch, capsys):
    _runs(monkeypatch, **{"ci-hf-live.yml": [SUPERSEDED]})
    _jobs(monkeypatch, False)
    _fingerprint(monkeypatch, True)
    assert pmc.main(["--workflow", "ci-hf-live.yml"]) == 1
    assert "dropped while queued" in capsys.readouterr().out


def test_a_battery_that_never_ran_on_main_is_red_never_a_silent_zero(monkeypatch, capsys):
    monkeypatch.setattr(pmc, "main_runs", lambda repo, workflow: [])
    monkeypatch.setattr(pmc, "main_tip", lambda repo: TIP)  # the tip seam must be canned too (issue #5887)
    _jobs(monkeypatch, False)
    _fingerprint(monkeypatch, True)
    assert pmc.main([]) == 1
    assert "never completed a run on main" in capsys.readouterr().out


def test_a_fingerprint_drift_exits_nonzero_even_with_green_batteries(monkeypatch, capsys):
    _runs(monkeypatch, **{wf: GREEN for wf in pmc.BATTERIES})
    _jobs(monkeypatch, False)
    _fingerprint(monkeypatch, False,
                 "[trend-list-matrix] DRIFT: metal/16/8 pins 13 GB, vendored trending says 9 GB")
    assert pmc.main([]) == 1
    out = capsys.readouterr().out
    assert "check-trend-list-matrix green=0 note=[trend-list-matrix] DRIFT: metal/16/8" in out
    assert "trend-refresh issue" in out


def test_an_unreadable_stream_is_exit_two_never_silent_zero(monkeypatch, capsys):
    def boom(repo: str, workflow: str):
        raise RuntimeError("gh api failed: HTTP 500")
    monkeypatch.setattr(pmc, "main_runs", boom)
    monkeypatch.setattr(pmc, "main_tip", lambda repo: TIP)  # the exit 2 must come from the seam under test
    assert pmc.main([]) == 2
    assert "CANNOT READ" in capsys.readouterr().err


def _tests_calling_main_without_a_canned_tip(path: Path) -> list[str]:
    """Every test that calls `pmc.main([])` must patch the tip seam, directly or through `_runs`."""
    offenders: list[str] = []
    for node in ast.parse(path.read_text()).body:
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
            continue
        calls_main = any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                         and n.func.attr == "main" and isinstance(n.func.value, ast.Name)
                         and n.func.value.id == "pmc" for n in ast.walk(node))
        cans_tip = any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                       and n.func.attr == "setattr"
                       and any((isinstance(a, ast.Constant) and a.value == "main_tip")
                               or (isinstance(a, ast.Attribute) and a.attr == "main_tip")
                               for a in n.args)
                       for n in ast.walk(node)) or any(isinstance(n, ast.Call)
                       and isinstance(n.func, ast.Name) and n.func.id == "_runs" for n in ast.walk(node))
        if calls_main and not cans_tip:
            offenders.append(node.name)
    return offenders


def test_no_live_seam_is_left_unpatched_in_the_live_check_tests():
    """Given this test module's source, When every test that calls `main()` is read, Then it patches
    the tip seam as well as the run seam.

    Then: `tests/test_post_merge_live_check.py::test_no_live_seam_is_left_unpatched_in_the_live_check_tests`
    maps to the spec's "A verdict test patches every live seam it reads" scenario. An unpatched seam
    makes the exit code a property of the environment: measured on CI run 47343410444 (job
    145085488549) the red case exited 2 with `CANNOT READ` because `main()` reached the live tip call,
    and the same test exits 2 on any host without `gh` installed (reproduced in `llgenie/test:latest`).
    """
    offenders = _tests_calling_main_without_a_canned_tip(REPO / "tests" / "test_post_merge_live_check.py")
    assert not offenders, f"these tests read the live main tip instead of a canned one: {offenders}"


def test_json_output_carries_both_batteries_the_state_and_the_fingerprint(monkeypatch, capsys):
    _runs(monkeypatch, **{"registry-liveness.yml": [SUPERSEDED, SUCCESSOR], "ci-hf-live.yml": GREEN})
    _jobs(monkeypatch, False)
    _fingerprint(monkeypatch, True)
    assert pmc.main(["--json"]) == 0
    # the verdict lines are JSON first, then the one-line human summary
    doc = json.loads(capsys.readouterr().out.splitlines()[0])
    assert [b["workflow"] for b in doc["batteries"]] == list(pmc.BATTERIES)
    assert all(b["green"] for b in doc["batteries"]) and doc["fingerprint"]["green"]
    assert doc["batteries"][0]["state"] == "green"
    assert doc["batteries"][0]["superseded"] == [47310773975]


def test_the_printed_verdicts_carry_only_names_ids_events_conclusions(monkeypatch, capsys):
    _runs(monkeypatch, **{wf: GREEN for wf in pmc.BATTERIES})
    _jobs(monkeypatch, False)
    _fingerprint(monkeypatch, True)
    assert pmc.main([]) == 0
    out = capsys.readouterr().out
    for secretish in ("Authorization", "Bearer", "gh_"):
        assert secretish not in out


def test_the_landing_duty_is_recorded_in_agents_md_naming_both_batteries():
    # AGENTS.md is the durable behavior; this test is the box that keeps it there.
    agents = (REPO / "AGENTS.md").read_text()
    assert "## Post-merge live verification (MANDATORY, durable)" in agents
    duty = agents.split("## Post-merge live verification (MANDATORY, durable)", 1)[1]
    duty = duty.split("\n## ", 1)[0]
    for must_name in ("make post-merge-live-check", "registry-liveness.yml", "ci-hf-live.yml",
                      "check-trend-list-matrix", "trend-refresh issue"):
        assert must_name in duty, f"AGENTS.md landing duty no longer names {must_name}"
