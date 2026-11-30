"""Selection rules for ci_failure_requeue.py.

A blocked red-head or check-pr card whose last error is a runtime kill or a
dead worker is selected. A mirror, the owner-only required_status_checks card,
and any other title stay blocked. Dry-run calls nothing.
"""

import importlib.util
import sqlite3
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
_prior_dwb = sys.dont_write_bytecode
sys.dont_write_bytecode = True
try:
    _src = REPO / "agents" / "llgenie-planner" / "scripts" / "ci_failure_requeue.py"
    _spec = importlib.util.spec_from_file_location("ci_failure_requeue", _src)
    rq = importlib.util.module_from_spec(_spec)
    sys.modules[_spec.name] = rq
    _spec.loader.exec_module(rq)
finally:
    sys.dont_write_bytecode = _prior_dwb

ELAPSED = "elapsed 5451s > limit 5400s"


def test_runtime_pipeline_cards_are_selected():
    assert rq.selectable("red-head PR #3486 check-pr-closing", ELAPSED)
    assert rq.selectable("check-pr-openspec on #3465", "managed_worker_failed")


def test_mirrors_and_other_titles_stay_blocked():
    assert not rq.selectable("READ-ONLY MIRROR red-head PR #3406", ELAPSED)
    assert not rq.selectable("owner-only required_status_checks #2024", ELAPSED)
    assert not rq.selectable("docs card #3497", ELAPSED)
    assert not rq.selectable("red-head PR #3414 check-pr-acceptance", "")
    assert not rq.selectable("red-head PR #1 check-pr-closing", ELAPSED, status="ready")


def test_dry_run_changes_nothing(monkeypatch, capsys, tmp_path):
    db = tmp_path / "board.db"
    con = sqlite3.connect(str(db))
    con.execute("CREATE TABLE tasks(id TEXT, title TEXT, last_failure_error TEXT, status TEXT)")
    con.execute(
        "INSERT INTO tasks VALUES(?,?,?,?)",
        ("t_sel", "red-head PR #1 check-pr-closing", ELAPSED, "blocked"),
    )
    con.execute(
        "INSERT INTO tasks VALUES(?,?,?,?)",
        ("t_hold", "READ-ONLY MIRROR #1", ELAPSED, "blocked"),
    )
    con.execute(
        "INSERT INTO tasks VALUES(?,?,?,?)",
        ("t_docs", "docs timeout", ELAPSED, "blocked"),
    )
    con.commit()
    con.close()
    called = []
    monkeypatch.setattr(rq, "unblock", lambda task_id, hermes_bin="": called.append(task_id) or True)
    assert rq.run(apply=False, db_path=str(db)) == 0
    out = capsys.readouterr().out
    assert "WOULD unblock t_sel" in out
    assert "t_hold" not in out
    assert "t_docs" not in out
    assert "requeued=0 selected=1 held=2 mode=DRY" in out
    assert called == []


def test_apply_unblocks_only_the_selected_card(monkeypatch, capsys, tmp_path):
    db = tmp_path / "board.db"
    con = sqlite3.connect(str(db))
    con.execute("CREATE TABLE tasks(id TEXT, title TEXT, last_failure_error TEXT, status TEXT)")
    con.execute(
        "INSERT INTO tasks VALUES(?,?,?,?)",
        ("t_sel", "check-pr-acceptance #1", "managed_worker_failed", "blocked"),
    )
    con.execute(
        "INSERT INTO tasks VALUES(?,?,?,?)",
        ("t_docs", "docs timeout", ELAPSED, "blocked"),
    )
    con.commit()
    con.close()
    called = []
    monkeypatch.setattr(rq, "unblock", lambda task_id, hermes_bin="": called.append(task_id) or True)
    assert rq.run(apply=True, db_path=str(db)) == 0
    out = capsys.readouterr().out
    assert called == ["t_sel"]
    assert "requeued=1 selected=1 held=1 mode=APPLY" in out


def test_tick_prompt_names_the_requeue_and_the_enforced_limit():
    text = (REPO / "agents" / "llgenie-planner" / "prompts" / "llgenie-orchestrator-tick.md").read_text()
    assert "ci_failure_requeue.py" in text
    assert "--apply" in text
    assert "The gateway enforces `max_runtime_seconds`" in text
    assert "nothing enforces it" not in text


def test_skills_say_a_runtime_block_stays_on_the_lane():
    planner = (REPO / "agents" / "llgenie-planner" / "skills" / "llgenie-bot-orchestration" / "SKILL.md").read_text()
    ci = (
        REPO / "agents" / "llgenie-ci-pipelines-maintainer" / "skills"
        / "llgenie-pipeline-maintenance" / "SKILL.md"
    ).read_text()
    assert "A runtime block stays on the lane" in planner
    assert "nothing enforces it" not in planner
    assert "A runtime block does not retire a failed pipeline." in ci
    assert len(planner) <= 100_000
    assert len(ci) <= 100_000
