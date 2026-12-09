"""The conflict-marker gate (issue #5040): main must not carry a git marker in a tracked file.

`mk/bots.mk` landed on `main` (head `eb88b5ec7`) with
`>>>>>>> 1c88475ea (feat(bots): wire the verdict claim cycle to make targets)` wedged between the
`verify-closure:` target header and its recipe. No gate looked for it, so a squash's half-resolved
conflict became part of the shipped tree. These tests build a small tree and run the gate over it.
"""

from __future__ import annotations

import io
import contextlib
import json
from pathlib import Path

import pytest

from scripts import check_conflict_markers as gate

#: The gate's own coordinates, so a test that aims it at a temporary tree can hand them back.
REAL_REPO = gate.REPO
REAL_EXCEPTIONS = gate.EXCEPTIONS
REAL_TRACKED = gate.tracked_files


def build(tmp_path: Path, files: dict[str, str], exceptions: list[dict] | None = None):
    """Write a tree, point the gate at it, and return the tracked paths."""
    for rel, text in files.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    fixture = tmp_path / "tests" / "fixtures" / "conflict-marker-exceptions.json"
    fixture.parent.mkdir(parents=True, exist_ok=True)
    fixture.write_text(json.dumps({"exceptions": exceptions or []}))
    gate.REPO = tmp_path
    gate.EXCEPTIONS = fixture
    gate.tracked_files = lambda: sorted(files)


def run_check() -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = gate.check()
    return rc, buf.getvalue()


@pytest.fixture(autouse=True)
def _restore_gate_coordinates():
    """A test that aims the gate at a temporary tree must hand the real coordinates back."""
    yield
    gate.REPO = REAL_REPO
    gate.EXCEPTIONS = REAL_EXCEPTIONS
    gate.tracked_files = REAL_TRACKED


def test_the_marker_that_reached_main_is_a_finding(tmp_path):
    # The exact shape from mk/bots.mk:420 at head eb88b5ec7: a marker between a target header and
    # its recipe.
    build(tmp_path, {
        "mk/bots.mk": (
            "verify-closure: ## Prove a merged PR closed what its body claims\n"
            ">>>>>>> 1c88475ea (feat(bots): wire the verdict claim cycle to make targets)\n"
            "\t@test -n \"$(PR)\"\n"
        )
    })
    rc, out = run_check()
    assert rc == 1
    assert "mk/bots.mk" in out
    assert "line(s) 2" in out


def test_a_clean_tree_passes(tmp_path):
    build(tmp_path, {
        "Makefile": "all:\n\tmake test-unit\n",
        "docs/BOTS.md": "# Bots\n\nA target per bot.\n",
    })
    assert gate.check() == 0


def test_a_setext_heading_is_not_a_conflict(tmp_path):
    # A lone `=======` underlines a markdown heading; a real conflict brings a chevron.
    build(tmp_path, {"docs/BOTS.md": "Queued-run alarm\n===============\n\nReads every status.\n"})
    assert gate.check() == 0


def test_an_indented_marker_is_content_not_a_finding(tmp_path):
    # A marker must BE the line: quoted, trailing-comma list entries contain the characters but are
    # not unresolved merges (issue #5040), and the widened rule (issue #6512) keeps that intact.
    build(tmp_path, {"tests/test_gate.py": "CASES = [\n    '<<<<<<< HEAD',\n    '>>>>>>> main',\n]\n"})
    assert gate.check() == 0


def test_an_indented_marker_in_a_recipe_is_a_finding(tmp_path):
    # The class #6512 closes: a half-resolved conflict wedged into a recipe, indented by a tab.
    build(tmp_path, {
        "mk/bots.mk": (
            "verify-closure: ## Prove a merged PR closed what its body claims\n"
            "\t@test -n \"$(PR)\"\n"
            "\t>>>>>>> 1c88475ea (feat(bots): wire the verdict claim cycle to make targets)\n"
        )
    })
    rc, out = run_check()
    assert rc == 1
    assert "mk/bots.mk" in out and "line(s) 3" in out


def test_a_marker_inside_a_fenced_block_is_a_finding(tmp_path):
    build(tmp_path, {
        "docs/GUIDE.md": "## Resolving a conflict\n\n"
        "```text\n    <<<<<<< HEAD\n    ours\n    =======\n    theirs\n    >>>>>>> main\n```\n"
    })
    rc, out = run_check()
    assert rc == 1
    assert "docs/GUIDE.md" in out and "line(s) 4" in out


def test_prose_containing_chevrons_is_not_a_finding(tmp_path):
    build(tmp_path, {"docs/NOTE.md": "A lone <<<<<<< in prose is not a merge conflict.\n"})
    assert gate.check() == 0


def test_a_full_conflict_block_lists_every_marker_line(tmp_path):
    build(tmp_path, {"agent-wiki/log.md": "line\n<<<<<<< HEAD\nours\n=======\ntheirs\n>>>>>>> main\n"})
    rc, out = run_check()
    assert rc == 1
    assert "line(s) 2, 4, 6" in out


def test_a_setext_heading_under_a_blank_line_is_still_not_a_conflict(tmp_path):
    # No chevron anywhere: the seven-equals line cannot be an unresolved merge on its own.
    build(tmp_path, {"docs/NOTE.md": "\n=======\n\nprose\n"})
    assert gate.check() == 0


def test_a_dated_exception_exempts_its_file(tmp_path):
    build(
        tmp_path,
        {"tests/fixtures/marker_case.txt": "<<<<<<< HEAD\nours\n=======\ntheirs\n>>>>>>> branch\n"},
        [{"path": "tests/fixtures/marker_case.txt", "reason": "feeds a parser test",
          "date": "2026-12-03", "issue": "#5040"}],
    )
    assert gate.check() == 0


def test_a_stale_exception_fails(tmp_path, capsys):
    build(
        tmp_path,
        {"tests/fixtures/marker_case.txt": "no marker here anymore\n"},
        [{"path": "tests/fixtures/marker_case.txt", "reason": "feeds a parser test",
          "date": "2026-12-03", "issue": "#5040"}],
    )
    assert gate.check() == 1
    assert "stale" in capsys.readouterr().out


def test_the_shipped_tree_has_no_marker():
    # The gate against the real repository: mk/bots.mk's stray line is gone, and nothing else
    # tracked carries one.
    assert gate.check() == 0, "a tracked file carries a git conflict marker"


def test_the_gate_runs_in_ci_unit():
    from scripts import ci_unit
    assert "make check-conflict-markers" in ci_unit.MAKE_SEQUENCE


#: The PR patch that would have landed the marker: the hunk header says the new file starts its
#: window at line 418, so the added marker line is line 419 of the landed file.
STRAY_MARKER_DIFF = """diff --git a/mk/bots.mk b/mk/bots.mk
index 1111111..2222222 100644
--- a/mk/bots.mk
+++ b/mk/bots.mk
@@ -418,7 +418,9 @@
 verify-closure: ## Prove a merged PR closed what its body claims
+>>>>>>> 1c88475ea (feat(bots): wire the verdict claim cycle to make targets)
+	python3 scripts/verify_closure.py
 """


def run_diff(diff_text: str) -> tuple[int, str]:
    """Run the merge-time half with a patch handed in, so no git invocation is needed."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = gate.diff_check("HEAD", "HEAD", diff_text)
    return rc, buf.getvalue()


def test_a_diff_that_adds_a_marker_is_refused(tmp_path):
    build(tmp_path, {})
    rc, out = run_diff(STRAY_MARKER_DIFF)
    assert rc == 1
    assert "mk/bots.mk" in out
    assert "line(s) 419" in out, "the reported number is the landed file's line, not a diff offset"


def test_a_clean_diff_passes_the_merge_time_check(tmp_path):
    build(tmp_path, {})
    rc, out = run_diff(
        "diff --git a/mk/bots.mk b/mk/bots.mk\n"
        "--- a/mk/bots.mk\n+++ b/mk/bots.mk\n"
        "@@ -1,2 +1,3 @@\n verify-closure:\n \t@test -n \"$PR\"\n+make check-conflict-markers\n"
    )
    assert rc == 0
    assert "OK" in out


def test_a_setext_heading_added_in_a_diff_is_not_a_finding(tmp_path):
    build(tmp_path, {})
    rc, _ = run_diff(
        "diff --git a/docs/BOTS.md b/docs/BOTS.md\n"
        "--- a/docs/BOTS.md\n+++ b/docs/BOTS.md\n"
        "@@ -1,1 +1,3 @@\n Queued-run alarm\n+===============\n \n"
    )
    assert rc == 0


def test_an_indented_marker_in_a_diff_is_content(tmp_path):
    build(tmp_path, {})
    rc, _ = run_diff(
        "diff --git a/tests/test_gate.py b/tests/test_gate.py\n"
        "--- a/tests/test_gate.py\n+++ b/tests/test_gate.py\n"
        "@@ -1,1 +1,2 @@\n CASES = [\n+    '<<<<<<< HEAD',\n"
    )
    assert rc == 0


def test_a_recipe_marker_added_in_a_diff_is_refused(tmp_path):
    # issue #6512: the marker is the whole line, indented by a tab, so it is an unresolved merge.
    build(tmp_path, {})
    rc, out = run_diff(
        "diff --git a/mk/bots.mk b/mk/bots.mk\n"
        "--- a/mk/bots.mk\n+++ b/mk/bots.mk\n"
        "@@ -418,3 +418,4 @@\n verify-closure: ## Prove a merged PR closed what its body claims\n+    >>>>>>> 1c88475ea (feat(bots): wire the verdict claim cycle)\n \n"
    )
    assert rc == 1
    assert "mk/bots.mk" in out and "line(s) 419" in out


def test_an_allowlisted_file_may_add_its_marker(tmp_path):
    build(tmp_path, {}, [{"path": "tests/fixtures/marker_case.txt", "reason": "feeds a parser test",
                         "date": "2026-12-03", "issue": "#5042"}])
    rc, _ = run_diff(
        "diff --git a/tests/fixtures/marker_case.txt b/tests/fixtures/marker_case.txt\n"
        "--- /dev/null\n+++ b/tests/fixtures/marker_case.txt\n"
        "@@ -0,0 +1,3 @@\n+<<<<<<< HEAD\n+ours\n+>>>>>>> branch\n"
    )
    assert rc == 0


def test_the_merge_time_check_is_wired_into_the_scope_lane():
    scope = (REAL_REPO / ".github" / "workflows" / "scope.yml").read_text()
    assert "make check-pr-conflict-markers" in scope
    assert "gate_pr_conflict_markers" in scope
    # The tree scan stays the backstop in the unit stage (issue #5040).
    from scripts import ci_unit
    assert "make check-conflict-markers" in ci_unit.MAKE_SEQUENCE
