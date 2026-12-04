"""The weekly engine lane must sweep the whole matrix (issue #5875).

`engine-bump.yml` bumps an engine and opens a PR whose CI builds only that engine. A cell of
`scripts/engine_image.py::matrix()` that is never bumped therefore publishes only when something
else touches it: the measured walk on `origin/main` `e1b75855d` found `sglang`, `strata` and
`tensorrt-llm` cells with no publish run in 45 days (#5867). Issue #5873's age probe rebuilds such
a cell only after it has left the 30-day retention window, and it is cooldown-bound (7 days), so
the fleet still spends most of a month outside the window.

These tests pin the shape of the fix hermetically — no network, no container. NO-SKIP POLICY: every
test runs on any host.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
WF = REPO / ".github" / "workflows" / "engine-bump.yml"


def _wf() -> dict:
    return yaml.safe_load(WF.read_text())


def _matrix_sweep_steps() -> list[dict]:
    """The steps of the whole-matrix job, wherever it sits in the lane."""
    job = _wf()["jobs"]["whole-matrix"]
    return job["steps"]


def test_the_scheduled_lane_dispatches_one_full_matrix_sweep():
    job = _wf()["jobs"]["whole-matrix"]
    assert job["if"] == "github.event_name == 'schedule'", (
        "the sweep must run on the weekly clock only, so a human dispatching one engine "
        "does not pay for a 27-cell rebuild (issue #5875)"
    )
    run = next(s["run"] for s in _matrix_sweep_steps() if "run" in s)
    assert "gh workflow run engine-build.yml" in run
    assert "push=true" in run


def test_a_dispatch_run_skips_the_whole_matrix_job():
    run = next(s["run"] for s in _matrix_sweep_steps() if "run" in s)
    assert "workflow_dispatch" not in run
    assert "inputs.engine" not in run, "the sweep is the full matrix, not the dispatched engine"


def test_the_sweep_is_coalesced_not_a_per_cell_pump():
    """One dispatch, no narrowing: N separate dispatches contend for the one push group (#2570)."""
    run = "\n".join(s.get("run", "") for s in _matrix_sweep_steps())
    dispatches = re.findall(r"gh workflow run engine-build\.yml", run)
    assert len(dispatches) == 1, f"the sweep issued {len(dispatches)} dispatches; one wave is the contract (#2579)"
    assert "-f engine=" not in run and "-f arch=" not in run, "a narrowed dispatch is not the whole matrix"
    assert "for r in" not in run and "while read" not in run, "the sweep must not loop per cell"


def test_the_whole_matrix_sweep_reports_the_scope_it_started():
    run = next(s["run"] for s in _matrix_sweep_steps() if "run" in s)
    assert "engine-build-matrix" in run, "the cell count must come from the ONE matrix target CI uses"
    assert "#5875" in run


def test_the_whole_matrix_job_declares_actions_write():
    job = _wf()["jobs"]["whole-matrix"]
    assert job["permissions"].get("actions") == "write", (
        "gh workflow run on a workflow in this repository requires actions: write (issue #2259)"
    )
    assert job["permissions"].get("contents") == "read"


def test_the_whole_matrix_job_has_a_timeout():
    job = _wf()["jobs"]["whole-matrix"]
    timeout = job.get("timeout-minutes")
    assert isinstance(timeout, int) and timeout > 0, "a scheduled job without a ceiling inherits the 360-minute default (issue #2317)"


def test_the_lane_still_builds_only_the_bumped_engine():
    """The bump PR's CI scope is untouched by the sweep (issue #5875 acceptance 2)."""
    bump = _wf()["jobs"]["bump"]
    run = "\n".join(s.get("run", "") for s in bump["steps"])
    assert "gh workflow run engine-build.yml" not in run, "the bump leg must not dispatch a build itself"
    assert "make engine-bump ENGINE=${{ matrix.id }}" in run, "the bump leg stays per-engine"
