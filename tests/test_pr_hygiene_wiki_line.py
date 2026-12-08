"""`make check-pr-wiki-line` refuses a BOT PR body that never says which wiki pages it read (issue #6378).

Karpathy's pattern only pays when the compiled knowledge changes the decision. The corpus is 1,247
notes deep, and measured at `origin/main` `8dc5e591d` 0 of the open agent PR bodies carried a `Wiki:`
line — so a lane that consulted the corpus and one that ignored it were indistinguishable on the
board. This is the record half of the wiki lane: the body must name the pages it read, or state the
honest negative. Like the other live-body lookups it is bot-gated through `is_bot_pr`: a human-only
range is skipped.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from scripts import check_pr_hygiene as hy  # noqa: E402  (one import root, issue #796; paths via tests/conftest.py)
from scripts import wiki_line  # noqa: E402  (the retrieval under the gate, issue #6378)

REPO = Path(__file__).resolve().parent.parent


def git(root: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def commit(root: Path, rel: str, message: str,
           name: str = "Asimov Agent", email: str = "support@docondee.com") -> str:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"content for {rel}\n")
    git(root, "add", "-A")
    git(root, "-c", f"user.name={name}", "-c", f"user.email={email}", "commit", "-q", "-m", message)
    return git(root, "rev-parse", "HEAD")


@pytest.fixture()
def repo(tmp_path: Path):
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
    commit(root, "base.txt", "base")
    git(root, "checkout", "-q", "-b", "feature")
    commit(root, "work.txt", "work")  # bot-authored: the feature range carries bot identity
    return root


def _body() -> str:
    return "closes #6378\n\n## Issue:\n\nthe gate\n\n## Fix:\n\na line\n"


def _body_with_wiki() -> str:
    return _body() + "\nWiki: agent-wiki/2026-12-07-wiki-line.md; agent-wiki/entities/wiki.md\n"


def test_a_bot_pr_body_with_no_wiki_line_is_a_finding(repo: Path):
    head = git(repo, "rev-parse", "feature")

    # Given a bot PR body that never names a wiki read
    items = hy.pr_wiki_line_findings(repo, head, "main", _body())

    # Then  the finding is named, with the copy-ready line in its detail
    assert [i["key"] for i in items] == ["pr-body-wiki-line"]
    assert "Wiki:" in items[0]["detail"]


def test_a_bot_pr_body_that_names_its_pages_passes(repo: Path):
    head = git(repo, "rev-parse", "feature")
    assert hy.pr_wiki_line_findings(repo, head, "main", _body_with_wiki()) == []


def test_the_honest_negative_is_a_record_not_a_omission(repo: Path):
    """A lane whose retrieval returned nothing still states it: `Wiki: none — ...` satisfies the rule."""
    head = git(repo, "rev-parse", "feature")
    body = _body() + "\nWiki: none — the corpus has no record of this area\n"
    assert hy.pr_wiki_line_findings(repo, head, "main", body) == []


def test_a_human_only_range_is_skipped(repo: Path):
    head = git(repo, "rev-parse", "feature")
    git(repo, "checkout", "-q", "main")
    git(repo, "checkout", "-q", "-b", "human")
    (repo / "human.txt").write_text("a human wrote this\n")
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=Andy Holst", "-c", "user.email=andy.holst@protonmail.com",
        "commit", "-q", "-m", "docs: a human edit")
    human_head = git(repo, "rev-parse", "human")
    assert hy.pr_wiki_line_findings(repo, human_head, "main", _body()) == []


def test_a_wiki_line_inside_prose_is_not_enough(repo: Path):
    """The line must start the line; a `Wiki:` mention buried mid-sentence is not the record."""
    head = git(repo, "rev-parse", "feature")
    body = _body() + "\nWe mention Wiki: in passing inside a paragraph of text.\n"
    assert [i["key"] for i in hy.pr_wiki_line_findings(repo, head, "main", body)] == ["pr-body-wiki-line"]


def test_the_gate_is_wired_into_the_guard_roster():
    """The target the guard job calls exists and its recipe names the subcommand."""
    gates = (REPO / "mk" / "gates.mk").read_text()
    assert "check-pr-wiki-line:" in gates
    assert "wiki-line --head" in gates
    workflow = (REPO / ".github" / "workflows" / "ci.yml").read_text()
    assert "make check-pr-wiki-line" in workflow


def test_the_retrieval_names_the_page_that_records_a_change(tmp_path: Path):
    root = tmp_path / "repo"
    (root / "agent-wiki").mkdir(parents=True)
    (root / "agent-wiki" / "2026-12-07-wiki-line.md").write_text(
        "# The wiki line gate\n\n`scripts/wiki_line.py` is the retrieval.\n")
    (root / "agent-wiki" / "2026-12-01-unrelated.md").write_text("# Unrelated\n\nnothing here.\n")

    # Given a corpus where exactly one page names the changed file
    line = wiki_line.wiki_line(root, ["scripts/wiki_line.py"])

    # Then  that page is the line, and the unrelated page is not in it
    assert line == "Wiki: agent-wiki/2026-12-07-wiki-line.md"


def test_the_retrieval_states_the_negative_when_nothing_matches(tmp_path: Path):
    root = tmp_path / "repo"
    (root / "agent-wiki").mkdir(parents=True)
    (root / "agent-wiki" / "2026-12-01-unrelated.md").write_text("# Unrelated\n\nnothing here.\n")
    assert wiki_line.wiki_line(root, ["scripts/never-heard-of-this.py"]) == wiki_line.NONE_LINE


def test_the_retrieval_caps_at_five_pages(tmp_path: Path):
    root = tmp_path / "repo"
    (root / "agent-wiki").mkdir(parents=True)
    for i in range(7):
        (root / "agent-wiki" / f"2026-12-0{i}-note.md").write_text(f"# Note {i}\n\ntargets/foo.py\n")
    line = wiki_line.wiki_line(root, ["targets/foo.py"])
    assert len(line.removeprefix("Wiki: ").split("; ")) == wiki_line.MAX_PAGES


def test_this_repositorys_corpus_can_answer_a_real_change():
    """The live corpus must answer for a file the fleet actually changes — the retrieval is not a fixture-only trick."""
    line = wiki_line.wiki_line(REPO, ["scripts/lane_preflight.py"])
    assert line != wiki_line.NONE_LINE, "the corpus has no record of the preflight at all"
    assert line.startswith("Wiki: ")

def test_a_live_body_gate_without_pr_body_reports_rather_than_crashing(repo: Path):
    #: `make check-pr-wiki-line` passes an unset PR_BODY as an empty --body-file. Reading ""
    #: raised IsADirectoryError, so a lane could not run its own gate locally (issue #6378).
    head = git(repo, "rev-parse", "feature")
    assert hy.main(["wiki-line", "--root", str(repo), "--head", head,
                    "--base", "main", "--body-file", ""]) == 1
