"""Refresh-attempt admission (issue #3295).

A capture that resolved a newer pack but never landed must be named BEFORE the 30-day
recency floor reds. The negative control below doctors the attempt record and proves the
gate reds; restoring it must green. Pair with `tests/test_semgrep_rules.py` for the
hermetic write/neutralise tests.
"""
from __future__ import annotations

import datetime as _dt
import io
import json
from contextlib import redirect_stdout

import scripts.security_scan as ss
import scripts.semgrep_rules as sr

OLD_SHA = "35377b8f3956d14a382d44886fa2b76a81ddb78c64744d8ae01af9f063ab5828"
DISCARDED_SHA = "38d0935ccd57d19884d307859433939cefc9492ac71d0ddeed863e289bf04312"
LANDED_SHA = "801eaa526c37df1586d8336267542823956fac7805e5ed287e33637c4f72ef9c"


def _fixtures(tmp_path, *, captured, sha, attempts):
    digests = json.loads(ss.DIGESTS.read_text(encoding="utf-8"))
    digests["semgrep"]["rules_captured_at"] = captured
    digests["semgrep"]["rules_sha"] = sha
    digests_path = tmp_path / "digests.json"
    digests_path.write_text(json.dumps(digests), encoding="utf-8")
    attempts_path = tmp_path / "refresh-attempts.json"
    attempts_path.write_text(json.dumps({"attempts": attempts}), encoding="utf-8")
    return digests_path, attempts_path


def test_negative_control_unlanded_attempt_reds_check_security_scan(tmp_path, monkeypatch):
    """The 2026-11-15 attempt (run 43721534263) whose pack never landed must RED the gate
    at 2026-11-29 — 14 days into the 30-day floor, while the committed pack is not yet stale."""
    digests_path, attempts_path = _fixtures(
        tmp_path,
        captured="2026-11-08",
        sha=OLD_SHA,
        attempts=[{"attempted_at": "2026-11-15", "rules_sha": DISCARDED_SHA,
                   "run_id": "43721534263"}],
    )
    monkeypatch.setattr(ss, "DIGESTS", digests_path)
    monkeypatch.setattr(ss, "REFRESH_ATTEMPTS", attempts_path)
    monkeypatch.setattr(ss, "_today", lambda: _dt.date(2026, 11, 29))

    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ss.check()
    out = buf.getvalue()
    assert rc == 1
    assert "2026-11-15" in out and "43721534263" in out and "38d0935c" in out, out
    assert "never landed" in out, out


def test_gate_negative_control_reds_then_greens(tmp_path):
    """Pure gate: doctored attempt REDS; restoring the landed record GREENS — the control
    is the same function, same clock, same paths, only the record changed."""
    (tmp_path / "bad").mkdir(parents=True, exist_ok=True)
    doctored, attempts_path = _fixtures(
        tmp_path / "bad",
        captured="2026-11-08",
        sha=OLD_SHA,
        attempts=[{"attempted_at": "2026-11-15", "rules_sha": DISCARDED_SHA,
                   "run_id": "43721534263"}],
    )
    today = _dt.date(2026, 11, 29)
    bad = ss.refresh_attempt_problems(doctored, attempts_path, today)
    assert bad and "43721534263" in bad[0], bad

    (tmp_path / "good").mkdir(parents=True, exist_ok=True)
    restored, restored_attempts = _fixtures(
        tmp_path / "good",
        captured="2026-11-29",
        sha=LANDED_SHA,
        attempts=[
            {"attempted_at": "2026-11-15", "rules_sha": DISCARDED_SHA,
             "run_id": "43721534263"},
            {"attempted_at": "2026-11-29", "rules_sha": LANDED_SHA, "run_id": "manual"},
        ],
    )
    assert ss.refresh_attempt_problems(restored, restored_attempts, today) == []


def test_aged_attempt_past_the_floor_is_quiet(tmp_path):
    """The age half of the assertion: an old discarded attempt is the recency gate's job,
    not this one's — no duplicate red once the floor itself has been crossed."""
    (tmp_path / "aged").mkdir(parents=True, exist_ok=True)
    digests_path, attempts_path = _fixtures(
        tmp_path / "aged",
        captured="2026-01-01",
        sha=OLD_SHA,
        attempts=[{"attempted_at": "2026-01-15", "rules_sha": DISCARDED_SHA,
                   "run_id": "old-run"}],
    )
    assert ss.refresh_attempt_problems(digests_path, attempts_path,
                                       _dt.date(2026, 11, 29)) == []


def test_docs_command_writes_note_fragment_and_attempt_record(tmp_path):
    """The generated re-pin is docs-complete: note, index row and an attempt record whose
    sha is the captured pack's. A second run updates in place (no duplicate rows)."""
    repo = tmp_path / "repo"
    (repo / "agent-wiki").mkdir(parents=True)
    (repo / "docs" / "changes.d").mkdir(parents=True)
    (repo / sr.DIGESTS).parent.mkdir(parents=True, exist_ok=True)
    digests = json.loads(ss.DIGESTS.read_text(encoding="utf-8"))
    digests["semgrep"]["rules_captured_at"] = "2026-11-29"
    digests["semgrep"]["rules_sha"] = LANDED_SHA
    digests["semgrep"]["rules_count"] = "1073"
    (repo / sr.DIGESTS).write_text(json.dumps(digests), encoding="utf-8")

    written = sr.docs(repo=repo, run_id="43721534263")
    note = repo / "agent-wiki" / "2026-11-29-semgrep-rules-refresh.md"
    fragment = repo / "docs" / "changes.d" / "2026-11-29-semgrep-rules-refresh.md"
    record = repo / sr.SEMGREP_ATTEMPTS
    assert set(written) == {str(note.relative_to(repo)), str(fragment.relative_to(repo)),
                            sr.SEMGREP_ATTEMPTS}
    assert LANDED_SHA in note.read_text(encoding="utf-8")
    assert LANDED_SHA[:12] in fragment.read_text(encoding="utf-8")
    attempts = json.loads(record.read_text(encoding="utf-8"))["attempts"]
    assert attempts == [{"attempted_at": "2026-11-29", "rules_sha": LANDED_SHA,
                         "run_id": "43721534263", "disposition": "landed"}]

    again = sr.docs(repo=repo, run_id="43721534263")
    assert again == written
    attempts = json.loads(record.read_text(encoding="utf-8"))["attempts"]
    assert len(attempts) == 1


def test_independent_write_path_replays_the_unmerged_attempt(tmp_path):
    """#3321: the writer lands an unmerged attempt WITHOUT a re-pin, and the real reader names it.

    This is the deterministic replay of run 43721534263 / sha 38d0935c...: no hand-edited JSON,
    the same `record_attempt()` the independent make target calls produces the row, then the real
    `refresh_attempt_problems()` surfaces it even though a later pack has landed.
    """
    repo = tmp_path / "repo"
    (repo / "containers" / "scanners" / "semgrep").mkdir(parents=True)
    (repo / sr.DIGESTS).write_text(ss.DIGESTS.read_text(encoding="utf-8"), encoding="utf-8")

    written = sr.record_attempt(repo, rules_sha=DISCARDED_SHA, run_id="43721534263",
                                attempted_at="2026-11-15", disposition="unmerged")
    assert written == sr.SEMGREP_ATTEMPTS
    path = repo / sr.SEMGREP_ATTEMPTS
    row = json.loads(path.read_text(encoding="utf-8"))["attempts"]
    assert row == [{"attempted_at": "2026-11-15", "rules_sha": DISCARDED_SHA,
                    "run_id": "43721534263", "disposition": "unmerged"}]

    problems = ss.refresh_attempt_problems(repo / sr.DIGESTS, path,
                                           _dt.date(2026, 11, 29))
    assert problems, "the unlanded attempt must be named, not masked by the later landing"
    assert "43721534263" in problems[0] and "38d0935c" in problems[0], problems
    assert "unmerged" in problems[0], problems


def test_landed_attempt_matches_the_capture_and_is_silent(tmp_path):
    """The landed 2026-11-29 / 801eaa526c... row matches the committed capture and yields []."""
    (tmp_path / "landed").mkdir()
    digests_path, attempts_path = _fixtures(
        tmp_path / "landed", captured="2026-11-29", sha=LANDED_SHA,
        attempts=[{"attempted_at": "2026-11-29", "rules_sha": LANDED_SHA,
                   "run_id": "manual", "disposition": "landed"}],
    )
    today = _dt.date(2026, 11, 29)
    assert ss.refresh_attempt_problems(digests_path, attempts_path, today) == []
    assert ss.unmerged_attempt_notes(digests_path, attempts_path, today) == []


def test_unmerged_attempt_is_report_only_not_a_second_gate(tmp_path, monkeypatch):
    """#3321: check-security-scan prints the run/sha and still exits 0 for an unmerged attempt."""
    digests_path, attempts_path = _fixtures(
        tmp_path, captured="2026-11-29", sha=LANDED_SHA,
        attempts=[{"attempted_at": "2026-11-15", "rules_sha": DISCARDED_SHA,
                   "run_id": "43721534263", "disposition": "unmerged"}],
    )
    monkeypatch.setattr(ss, "DIGESTS", digests_path)
    monkeypatch.setattr(ss, "REFRESH_ATTEMPTS", attempts_path)
    monkeypatch.setattr(ss, "_today", lambda: _dt.date(2026, 11, 29))

    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ss.check()
    out = buf.getvalue()
    assert rc == 0, out
    assert "43721534263" in out and "38d0935c" in out, out
    assert "report-only" in out, out
    assert "never landed" not in out, out
