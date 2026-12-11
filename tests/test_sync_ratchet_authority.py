#!/usr/bin/env python3
"""A compressed SOUL syncs; a truncated one still does not (issue #6357).

`make check-agents-budget` is a shrink-only ratchet: an instruction file may move DOWN from the
row recorded in `data/agents-budget-baseline.json`. `make sync-agent-profile` refused the very
same file because the live profile was longer than the tree — the two gates contradicted each
other, and every lane that compressed a SOUL had to write a measured `SYNC-BLOCKED:` line into
its PR body instead of syncing. These tests drive the real scripts against fixture trees that
carry each shape: a compression on its recorded row, a cut below it, and no row at all.
"""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
from conftest import makefiles_text  # noqa: E402  (the include-resolving Makefile reader, issue #2676)

import scripts.agents_budget as budget  # noqa: E402  (the ratchet, never a copy)
import scripts.agent_profile_sync as sync  # noqa: E402  (the sync guard, never a copy)
import scripts.issue_bot_gates as gates  # noqa: E402  (the FAST/deferred classification)
from scripts.ci_unit import MAKE_SEQUENCE  # noqa: E402  (the roster CI and the preflight read)

MANIFEST = '{"profiles": [{"name": "someone", "rules": ["never-merge"]}]}'
SOUL_ROW = "rule {i}: keep the lane one at a time"
#: Every fixture SOUL sits above the ceiling so the ratchet keeps a row for it, exactly like the
#: real corpus, where the grandfathered SOULs are 54-209 lines against a 40-line budget (#6205).
CEILING = budget.SOUL_MAX_LINES
LIVE_RULEBOOK = "\n".join(SOUL_ROW.format(i=i) for i in range(CEILING + 20)) + "\n"
COMPRESSED = "\n".join(SOUL_ROW.format(i=i) for i in range(CEILING + 10)) + "\n"
CUT = "\n".join(SOUL_ROW.format(i=i) for i in range(CEILING + 5)) + "\n"
BASELINE = "data/agents-budget-baseline.json"


def fixture(tmp_path: Path, soul: str, row: int | None) -> tuple[Path, Path]:
    """A tree with one profile and its baseline row, plus a live profile holding the long rulebook."""
    agents = tmp_path / "agents"
    (agents / "someone").mkdir(parents=True)
    (agents / "manifest.json").write_text(MANIFEST)
    (agents / "someone" / "SOUL.md").write_text(soul)
    (tmp_path / "data").mkdir(exist_ok=True)
    entries = {"agents/someone/SOUL.md": row} if row is not None else {}
    (tmp_path / BASELINE).write_text(json.dumps({"measured_by": "scripts/agents_budget.py",
                                                "entries": entries}), encoding="utf-8")
    live = tmp_path / "live" / "someone"
    live.mkdir(parents=True)
    (live / "SOUL.md").write_text(LIVE_RULEBOOK)
    return agents, live


def run_write(agents: Path, live: Path) -> tuple[int, str]:
    """The real write path, with its stdout captured so a test can read the note it printed."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = sync.write(agents, "someone", live)
    return rc, out.getvalue() + err.getvalue()


def test_a_soul_on_its_recorded_row_synces_instead_of_being_refused(tmp_path):
    # Given a SOUL compressed to the line count the ratchet recorded for it
    agents, live = fixture(tmp_path, COMPRESSED, CEILING + 10)
    # When the sync runs without --force
    rc, out = run_write(agents, live)
    # Then it writes, the profile is byte-identical to the tree, and the note names both sizes
    assert rc == 0, out
    assert (live / "SOUL.md").read_text() == COMPRESSED
    assert "COMPRESSED" in out
    assert "row check-agents-budget recorded" in out


def test_the_check_path_names_a_blessed_compression_as_a_compression(tmp_path):
    # Given the same tree against a live profile that still holds the long rulebook
    agents, live = fixture(tmp_path, COMPRESSED, CEILING + 10)
    buf = io.StringIO()
    with contextlib.redirect_stderr(buf):
        rc = sync.check(agents, "someone", live)
    report = sync.truncation_report(agents, "someone", live) or {}
    # Then the guard reports a compression, not a truncation, and counts no shrink
    assert rc == 1  # the live copy still differs until the sync runs
    assert "COMPRESSED" in buf.getvalue()
    assert "TRUNCATED?" not in buf.getvalue()
    assert report["shrink"] == 0 and report["compressed"] == 1


def test_a_cut_below_the_recorded_row_is_still_a_refusal(tmp_path):
    # Given a row at 50 lines and a tree of 45: nobody re-recorded the floor, so the cut is unreviewed
    agents, live = fixture(tmp_path, CUT, CEILING + 10)
    tree, live_size = (agents / "someone/SOUL.md").stat().st_size, (live / "SOUL.md").stat().st_size
    rc, _ = run_write(agents, live)
    # Then the sync refuses, names both sizes, and writes nothing
    assert rc == 3
    assert (sync.truncation_report(agents, "someone", live) or {})["shrink"] == 1
    assert (live / "SOUL.md").read_text() == LIVE_RULEBOOK
    assert tree < live_size


def test_a_file_with_no_row_keeps_the_old_refusal(tmp_path):
    # Given a file the ratchet has no row for at all
    agents, live = fixture(tmp_path, CUT, None)
    # Then the guard behaves exactly as before: a subset prefix is a truncated seed
    rc, out = run_write(agents, live)
    assert rc == 3
    assert [row[0] for row in sync.shrinks(agents, "someone", live)] == ["SOUL.md"]
    assert sync.authorised_shrinks(agents, "someone", live) == []
    assert "REFUSED" in out


def test_record_moves_the_row_down_when_a_soul_shrinks(tmp_path):
    # Given a SOUL grandfathered at 60 lines
    agents, live = fixture(tmp_path, LIVE_RULEBOOK, CEILING + 20)
    # When the lane compresses it to 50 and re-records the debt
    (agents / "someone/SOUL.md").write_text(COMPRESSED)
    assert budget.record(tmp_path) == 0
    # Then the floor is the new size, the ratchet is green, and the sync accepts the copy
    row = json.loads((tmp_path / BASELINE).read_text())["entries"]["agents/someone/SOUL.md"]
    assert row == CEILING + 10
    assert budget.findings(tmp_path) == []
    assert run_write(agents, live)[0] == 0


def test_growth_past_a_shrunken_row_is_still_red(tmp_path):
    # Given a row re-recorded at 50 lines
    agents, live = fixture(tmp_path, COMPRESSED, CEILING + 10)
    # When the corpus grows back past it
    (agents / "someone/SOUL.md").write_text(LIVE_RULEBOOK)
    # Then the ratchet reddens and the guard no longer calls the file blessed
    bad = budget.findings(tmp_path)
    assert any("grew past its grandfathered baseline" in line for line in bad)
    assert sync.ratchet_authorised(tmp_path, "agents/someone/SOUL.md") is False


def test_the_two_gates_are_wired_where_the_board_reads_them():
    # Given the roster CI and the preflight consume
    assert "make check-agents-budget" in MAKE_SEQUENCE
    assert "make agents-budget-report" in MAKE_SEQUENCE
    assert "check-agents-budget" in gates.DEFERRED or "check-agents-budget" in gates.FAST_GATES
    docs = (REPO / "docs/BOTS.md").read_text()
    for target in ("check-agents-budget", "agents-budget-baseline", "sync-agent-profile"):
        assert target in docs, f"the fleet target table must name {target}"


def test_the_owning_soul_names_the_corpus_targets_it_runs():
    # Given the docs lane, which owns the instruction corpus
    soul = (REPO / "agents/llgenie-documentation-maintainer/SOUL.md").read_text()
    # Then its SOUL names every corpus gate it runs, including the re-record verb
    for target in ("check-agents-budget", "agents-budget-baseline", "sync-agent-profile"):
        assert target in soul


def test_the_sync_target_the_fix_lives_in_is_still_the_one_the_fleet_calls():
    # Given the Makefile the fleet actually invokes
    text = makefiles_text(REPO)
    # Then the seam is the script this change edits
    assert "sync-agent-profile:" in text and "agent_profile_sync.py" in text
