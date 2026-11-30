"""Hermetic tests for agents/llgenie-planner/scripts/tick_board.sh (issue #2159).

The AC "a dry run against the 2026-11-08 state reproduces stale=12, dirty=2,
idle_non_planner=7" must be repeatable, not a one-off sighting. These tests run
the real script with PR_LIST_JSON / KANBAN_JSON / MAIN_OVERRIDE fixtures and
assert the exact totals the issue recorded, plus section-order and header
presence. No network, no gh, no hermes daemon — the fixtures stand in for the
CLIs, which is the repository's allowance for an external-command seam.

Issue #3421 adds the delegated-shell cases: with HERMES_DELEGATED_CHILD_CONTEXT
set the CLI refuses `kanban list --json`, so sections C/D must read the board
from a fixture SQLite KANBAN_DB (populated -> nonzero counts, empty -> zeros).

Env the script reads (all $HOME-relative): PR_LIST_JSON, KANBAN_JSON,
MAIN_OVERRIDE, KANBAN_DB, HERMES_DELEGATED_CHILD_CONTEXT. REPO is pinned to a
throwaway dir so section A never touches the real checkout.
"""

import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "agents"
    / "llgenie-planner"
    / "scripts"
    / "tick_board.sh"
)

#: The 2026-11-08 state, as recorded in the issue (#2159 "Technical"): main was
#: 78c39175; 12 of 14 PRs sat on stale bases (4664bda7/520db900/e51f2fd0); 2 were
#: DIRTY; 7 non-planner lanes were idle.
STALE_BASES = ["4664bda7", "520db900", "e51f2fd0"]
MAIN = "78c39175"
N = 14
IDLE = {
    "llgenie-architect",
    "llgenie-issse-implementer",
    "llgenie-documentation-maintainer",
    "llgenie-tester",
    "llgenie-product-manager",
    "llgenie-business-analyst",
    "llgenie-status-keeper",
}
LANES = [
    "llgenie-planner",
    "llgenie-architect",
    "llgenie-issse-implementer",
    "llgenie-pr-reviever",
    "llgenie-ci-pipelines-maintainer",
    "llgenie-documentation-maintainer",
    "llgenie-engine-improver",
    "llgenie-pr-merge-conflict",
    "llgenie-security",
    "llgenie-tester",
    "llgenie-product-manager",
    "llgenie-business-analyst",
    "llgenie-status-keeper",
]


def _pr_fixture():
    prs = []
    for i in range(N):
        dirty = i in (2, 7)  # 2 of the 14 were DIRTY (issue: dirty=2)
        prs.append(
            {
                "number": 2000 + i,
                "baseRefOid": STALE_BASES[i % 3] if i < 12 else MAIN,
                "mergeStateStatus": "DIRTY" if dirty else "BLOCKED",
                "mergeable": "MERGEABLE",
                "headRefOid": f"abc{i}def",
                "title": f"test PR {2000 + i}",
            }
        )
    return prs


def _kanban_fixture():
    tasks = []
    for i, lane in enumerate(LANES):
        tasks.append(
            {
                "id": f"t_{i}",
                "assignee": lane,
                "status": "running" if lane not in IDLE else "ready",
                "title": f"task for {lane}",
            }
        )
    return tasks


def _run(pr_json, kanban_json=None, extra_env=None):
    env = {
        **os.environ,
        "REPO": str(Path(tempfile.mkdtemp())),
        "MAIN_OVERRIDE": MAIN,
        "PR_LIST_JSON": pr_json,
        # hermetic: section D's mis-profiled-run check reads KANBAN_DB unless
        # KANBAN_RUNS_JSON is set; a missing path yields '[]' (mismatch 0).
        "KANBAN_DB": str(Path(tempfile.mkdtemp()) / "absent.db"),
        # never read the real credential helper
        "HERMES_BIN": "/bin/true",
    }
    # hermetic: a delegated worker shell must not leak its own context/JSON
    # seam into these fixtures; the cases below set them explicitly.
    env.pop("HERMES_DELEGATED_CHILD_CONTEXT", None)
    env.pop("KANBAN_JSON", None)
    if kanban_json is not None:
        env["KANBAN_JSON"] = kanban_json
    if extra_env:
        env.update(extra_env)
    out = subprocess.run(
        [
            "bash",
            str(SCRIPT),
        ],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
    )
    assert out.returncode == 0, out.stderr
    return out.stdout


def test_reproduces_2026_11_08_from_sections_b_and_c(tmp_path):
    pj = tmp_path / "pr.json"
    kj = tmp_path / "kb.json"
    pj.write_text(json.dumps(_pr_fixture()))
    kj.write_text(json.dumps(_kanban_fixture()))
    out = _run(str(pj), str(kj))
    assert re.search(r"TOTAL open=14\s+stale=12\s+dirty=2", out), out
    assert re.search(r"idle_non_planner=7", out), out


def test_sections_appear_in_fixed_order_a_through_g(tmp_path):
    pj = tmp_path / "pr.json"
    kj = tmp_path / "kb.json"
    pj.write_text(json.dumps([]))
    kj.write_text(json.dumps([]))
    out = _run(str(pj), str(kj))
    order = re.findall(r"===== ([A-G]\.) ", out)
    assert order == ["A.", "B.", "C.", "D.", "E.", "F.", "G."], order


def test_section_a_prints_sha_and_agents_size(tmp_path):
    pj = tmp_path / "pr.json"
    kj = tmp_path / "kb.json"
    pj.write_text(json.dumps([]))
    kj.write_text(json.dumps([]))
    out = _run(str(pj), str(kj))
    assert "main_sha: 78c39175" in out
    assert "fetched_at_utc:" in out
    # AGENTS size may be unreadable on the throwaway REPO; that is fine — the
    # header present with the sha is what a step quotes as evidence.
    assert "agents_md:" in out


#: issue #2450: `git rev-parse --short` reads THIS repo's main at 9 chars, while
#: gh's baseRefOid is the full 40-char sha. The old `[:8] != main` read every
#: current-main PR as STALE (measured at main 23faf9550: #2448 #2438 #2365 #2363
#: all base-CLEAN, all printed STALE).
LONG_MAIN = "23faf9550"
FULL_BASE_TIP = "23faf9550" + "0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5"  # 40 chars, same commit
FULL_BASE_OLD = "4664bda70" + "c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6"  # 40 chars, older commit


def _pr_base(n, base_oid):
    return {
        "number": n,
        "baseRefOid": base_oid,
        "mergeStateStatus": "CLEAN",
        "mergeable": "MERGEABLE",
        "headRefOid": "bbbbbbbb" * 5,
        "title": f"truncation test {n}",
    }


def test_full_length_base_at_a_long_main_is_fresh(tmp_path):
    """The #2450 regression: a 9-char main must match a 40-char base of the same commit."""
    pj = tmp_path / "pr.json"
    kj = tmp_path / "kb.json"
    pj.write_text(json.dumps([_pr_base(2448, FULL_BASE_TIP), _pr_base(2438, LONG_MAIN)]))
    kj.write_text(json.dumps([]))
    out = _run(str(pj), str(kj), {"MAIN_OVERRIDE": LONG_MAIN})
    assert re.search(r"TOTAL open=2\s+stale=0\s+dirty=0", out), out
    assert "STALE" not in out, out
    line = [l for l in out.splitlines() if l.strip().startswith("#2448")][0]
    assert "fresh" in line and "base=23faf955" in line, line


def test_genuinely_stale_base_is_stale_with_its_true_base(tmp_path):
    """AC3: a stale base at a 9-char main still reads STALE and prints its true base."""
    pj = tmp_path / "pr.json"
    kj = tmp_path / "kb.json"
    pj.write_text(json.dumps([_pr_base(2365, FULL_BASE_OLD)]))
    kj.write_text(json.dumps([]))
    out = _run(str(pj), str(kj), {"MAIN_OVERRIDE": LONG_MAIN})
    assert re.search(r"TOTAL open=1\s+stale=1\s+dirty=0", out), out
    line = [l for l in out.splitlines() if l.strip().startswith("#2365")][0]
    assert "STALE" in line and "base=4664bda7" in line, line


def test_tip_tag_is_length_robust(tmp_path):
    """Section F: a 40-char headSha at the 9-char main tip must tag TIP, not other."""
    pj = tmp_path / "pr.json"
    kj = tmp_path / "kb.json"
    rj = tmp_path / "runs.json"
    pj.write_text(json.dumps([]))
    kj.write_text(json.dumps([]))
    rj.write_text(json.dumps([
        {"databaseId": 1, "workflowName": "CI", "conclusion": "success",
         "status": "completed", "headSha": FULL_BASE_TIP},
        {"databaseId": 2, "workflowName": "CI", "conclusion": "failure",
         "status": "completed", "headSha": FULL_BASE_OLD},
    ]))
    out = _run(str(pj), str(kj), {"MAIN_OVERRIDE": LONG_MAIN, "RUN_LIST_JSON": str(rj)})
    tip_line = [l for l in out.splitlines() if "run=1" in l][0]
    other_line = [l for l in out.splitlines() if "run=2" in l][0]
    assert " TIP " in tip_line, tip_line
    assert "other" in other_line and "TIP" not in other_line, other_line


# --- issue #3421: the delegated-shell board must not be a false all-zero -----

def _board_db(path, rows):
    """A real SQLite kanban board: rows of (id, assignee, status, title, created_by)."""
    con = sqlite3.connect(str(path))
    con.execute(
        "CREATE TABLE tasks (id TEXT PRIMARY KEY, title TEXT, assignee TEXT, "
        "status TEXT, created_by TEXT)"
    )
    con.executemany(
        "INSERT INTO tasks (id, title, assignee, status, created_by) "
        "VALUES (?, ?, ?, ?, ?)",
        [(r[0], r[3], r[1], r[2], r[4]) for r in rows],
    )
    con.commit()
    con.close()
    return path


_POPULATED_BOARD = [
    ("t_arch", "llgenie-architect", "running", "arch lane", "llgenie-planner"),
    ("t_test", "llgenie-tester", "running", "test lane", "llgenie-planner"),
    ("t_ready", "llgenie-documentation-maintainer", "ready", "docs lane", "llgenie-planner"),
    ("t_block1", "llgenie-product-manager", "blocked", "pm lane", "llgenie-planner"),
    ("t_block2", "llgenie-business-analyst", "blocked", "ba lane", "llgenie-planner"),
    ("t_done", "llgenie-security", "done", "closed lane", "llgenie-planner"),
]


def _delegated_pr(tmp_path):
    pj = tmp_path / "pr.json"
    pj.write_text(json.dumps([]))
    return str(pj)


def test_delegated_shell_reads_populated_db_in_sections_c_and_d(tmp_path):
    """A delegated shell reports the real board, not the CLI refusal's zeros (#3421)."""

    # Given a delegated context, no KANBAN_JSON, and a populated fixture DB
    db = _board_db(tmp_path / "board.db", _POPULATED_BOARD)

    # When the tick runs in that delegated shell
    out = _run(_delegated_pr(tmp_path), None, {
        "HERMES_DELEGATED_CHILD_CONTEXT": str(Path.home() / ".hermes"),
        "KANBAN_DB": str(db),
    })

    # Then sections C and D report the fixture's counts, not an all-zero board
    assert re.search(r"(?m)^  llgenie-architect\s+1\s*$", out), out
    assert re.search(r"(?m)^  llgenie-tester\s+1\s*$", out), out
    assert re.search(r"(?m)^  llgenie-documentation-maintainer\s+0\s+(?:<-- IDLE)?\s*$", out), out
    assert re.search(r"(?m)^  running\s+2\s*$", out), out
    assert re.search(r"(?m)^  ready\s+1\s*$", out), out
    assert re.search(r"(?m)^  blocked\s+2\s*$", out), out
    assert "READY t_ready" in out, out
    assert "planner_owned_ready=0" in out and "profiled_mismatch=0" in out, out


def test_delegated_shell_with_empty_db_reports_zeros(tmp_path):
    """The negative control: an actually empty board still prints zeros (#3421)."""

    # Given a delegated context and an existing but empty fixture DB
    db = _board_db(tmp_path / "empty.db", [])

    # When the tick reads its board snapshot
    out = _run(_delegated_pr(tmp_path), None, {
        "HERMES_DELEGATED_CHILD_CONTEXT": "1",
        "KANBAN_DB": str(db),
    })

    # Then all three queue counts are zero and no ownership/mismatch is invented
    assert re.search(r"(?m)^  running\s+0\s*$", out), out
    assert re.search(r"(?m)^  ready\s+0\s*$", out), out
    assert re.search(r"(?m)^  blocked\s+0\s*$", out), out
    assert "planner_owned_ready=0" in out and "profiled_mismatch=0" in out, out


def test_non_delegated_shell_still_uses_cli_source(tmp_path):
    """The DB fallback is delegated-only; a normal shell keeps the CLI primary (#3421)."""

    # Given a populated DB and a CLI stub whose board is deliberately different
    db = _board_db(tmp_path / "board.db", _POPULATED_BOARD)
    stub = tmp_path / "hermes-stub.sh"
    stub.write_text(
        "#!/usr/bin/env bash\n"
        "cat <<'JSON'\n"
        '[{"id":"t_cli","assignee":"llgenie-planner","status":"running",'
        '"title":"cli lane","created_by":"llgenie-planner"},'
        '{"id":"t_cli_ready","assignee":"llgenie-tester","status":"ready",'
        '"title":"cli ready","created_by":"llgenie-planner"},'
        '{"id":"t_cli_block","assignee":"llgenie-security","status":"blocked",'
        '"title":"cli blocked","created_by":"llgenie-planner"}]\n'
        "JSON\n"
    )
    stub.chmod(0o755)

    # When a NON-delegated tick runs
    out = _run(_delegated_pr(tmp_path), None, {
        "KANBAN_DB": str(db),
        "HERMES_BIN": str(stub),
    })

    # Then C/D report the CLI board (1/1/1), never the DB board (2/1/2)
    assert re.search(r"(?m)^  llgenie-planner\s+1\s*$", out), out
    assert re.search(r"(?m)^  llgenie-architect\s+0\s+(?:<-- IDLE)?\s*$", out), out
    assert re.search(r"(?m)^  running\s+1\s*$", out), out
    assert re.search(r"(?m)^  ready\s+1\s*$", out), out
    assert re.search(r"(?m)^  blocked\s+1\s*$", out), out


def test_explicit_kanban_json_outranks_delegated_db_fallback(tmp_path):
    """The existing KANBAN_JSON seam stays authoritative even in a delegated shell (#3421)."""

    # Given a delegated context, a populated DB and an explicit one-ready JSON fixture
    db = _board_db(tmp_path / "board.db", _POPULATED_BOARD)
    kj = tmp_path / "kb.json"
    kj.write_text(json.dumps([
        {"id": "t_json", "assignee": "llgenie-tester", "status": "ready",
         "title": "json lane", "created_by": "llgenie-planner"},
    ]))

    # When the tick runs with that seam supplied
    out = _run(_delegated_pr(tmp_path), str(kj), {
        "HERMES_DELEGATED_CHILD_CONTEXT": "1",
        "KANBAN_DB": str(db),
    })

    # Then the fixture's board wins over both the DB and the CLI refusal
    assert re.search(r"(?m)^  running\s+0\s*$", out), out
    assert re.search(r"(?m)^  ready\s+1\s*$", out), out
    assert re.search(r"(?m)^  blocked\s+0\s*$", out), out
    assert "READY t_json" in out, out
