"""`make check-pr-hygiene` refuses a bot PR whose `AGENTS:` citation is unreachable (issue #792).

The rule is ancestry, not equality with the merge base: `rebase-bot` moves the merge base while the
cited rulebook stays reachable from both head and base, so equality would reject exactly the PRs that
were kept current. These tests build real commits, because ancestry is the thing under test.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import check_pr_hygiene as hy  # noqa: E402


def git(root: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def commit(root: Path, name: str, subject: str) -> str:
    (root / name).write_text(subject)
    git(root, "add", "-A")
    git(root, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", subject)
    return git(root, "rev-parse", "HEAD")


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
    commit(root, "a.txt", "base")
    git(root, "checkout", "-q", "-b", "feature")
    commit(root, "b.txt", "work")
    return root


def body(sha: str, size: int = 87255, lines: int = 1302) -> str:
    # Issue #845: a bot PR body records the base (the same origin/main sha the AGENTS line cites)
    # — the hygiene gate now requires the BASE line, so the reachability fixtures carry both.
    return f"Closes #792.\n\nAGENTS: {sha} {size}b {lines}l\n\nBASE: {sha} (== origin/main at open)\n\nBody text.\n"


def test_a_cited_rulebook_reachable_from_both_sides_passes(repo: Path):
    base = git(repo, "rev-parse", "main")
    assert hy.agents_line_findings(repo, "feature", base, body(base)) == []


def test_a_citation_that_is_not_an_ancestor_of_the_head_is_refused(repo: Path):
    git(repo, "checkout", "-q", "main")
    elsewhere = commit(repo, "c.txt", "not on the feature branch")
    git(repo, "checkout", "-q", "feature")
    items = hy.agents_line_findings(repo, "feature", "main", body(elsewhere))
    assert [i["key"] for i in items] == ["agents-line"]
    assert "not an ancestor of feature" in items[0]["detail"]


def test_a_citation_the_base_lacks_is_refused(repo: Path):
    head = git(repo, "rev-parse", "feature")
    git(repo, "checkout", "-q", "--detach", "main")
    items = hy.agents_line_findings(repo, "feature", "main", body(head))
    assert items and "not an ancestor of main" in items[0]["detail"]


def test_a_body_with_no_agents_line_is_refused(repo: Path):
    items = hy.agents_line_findings(repo, "feature", "main", "Closes #792.\n\nNo citation here.\n")
    assert items and "run `make bot-preflight`" in items[0]["detail"]


def test_a_sha_that_is_not_a_commit_is_refused(repo: Path):
    items = hy.agents_line_findings(repo, "feature", "main", body("0" * 40))
    assert items and "not a commit in this clone" in items[0]["detail"]


def test_a_base_recorded_as_a_shorter_prefix_of_the_same_commit_passes(repo: Path):
    """Issue #3350: prefix length is spelling, not identity — one commit satisfies #845.

    The logged failure (run 46243919429, job 141286658136) was exactly this shape:
    `AGENTS: 945fcb4f3` beside `BASE: 945fcb4f3c9b45089…`, two prefixes of one commit.
    """
    base = git(repo, "rev-parse", "main")
    assert len(base) == 40
    shorter = f"AGENTS: {base[:9]} 87255b 1302l\n\nBASE: {base} (== origin/main at open)\n"
    assert hy.agents_line_findings(repo, "feature", base, shorter) == []


def test_a_base_naming_a_different_commit_is_still_refused(tmp_path: Path):
    """The #3350 fix must not turn the #845 pair into a rubber stamp."""
    root = tmp_path / "two-main-commits"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
    first = commit(root, "a.txt", "first")
    second = commit(root, "b.txt", "second")          # main tip; both are ancestors of the head below
    git(root, "checkout", "-q", "-b", "feature")
    commit(root, "c.txt", "work")

    text = (f"Closes #792.\n\nAGENTS: {first[:12]} 87255b 1302l\n\n"
            f"BASE: {second} (== origin/main at open)\n\nBody.\n")
    items = hy.agents_line_findings(root, "feature", "main", text)
    assert [i["key"] for i in items] == ["base-line"]
    assert "same origin/main commit" in items[0]["detail"]


def test_a_malformed_base_line_is_named_as_malformed(repo: Path):
    """The defect the 13 red lanes actually had: a BASE line present, but stamped twice.

    `BASE_LINE` is strict, so before this fix a duplicated annotation matched nothing and the
    gate said "no BASE line" — sending the lane to add a line it already had.
    """
    base = git(repo, "rev-parse", "main")
    doubled = (f"Closes #792.\n\nAGENTS: {base} 87255b 1302l\n\n"
               f"BASE: {base} (== origin/main at open) (== origin/main at open)\n\nBody.\n")
    items = hy.agents_line_findings(repo, "feature", base, doubled)
    assert [i["key"] for i in items] == ["base-line"]
    assert "malformed" in items[0]["detail"]
    assert "(== origin/main at open) (== origin/main at open)" in items[0]["detail"]
    assert "no `BASE:" not in items[0]["detail"]


def test_a_base_line_with_no_annotation_is_still_refused_as_malformed(repo: Path):
    base = git(repo, "rev-parse", "main")
    bare = f"Closes #792.\n\nAGENTS: {base} 87255b 1302l\n\nBASE: {base}\n\nBody.\n"
    items = hy.agents_line_findings(repo, "feature", base, bare)
    assert [i["key"] for i in items] == ["base-line"]
    assert "malformed" in items[0]["detail"]


def test_a_body_with_no_base_line_at_all_still_says_it_is_missing(repo: Path):
    """The absent-line finding must not be swallowed by the new malformed branch."""
    base = git(repo, "rev-parse", "main")
    items = hy.agents_line_findings(repo, "feature", base, f"Closes #792.\n\nAGENTS: {base} 87255b 1302l\n")
    assert [i["key"] for i in items] == ["base-line"]
    assert "no `BASE: <sha> (== origin/main at open)` line" in items[0]["detail"]


def test_a_range_with_one_bot_commit_is_a_bot_pr_even_beside_a_human_commit(repo: Path):
    """The hole: `all()` made a mixed range look human, so a bot body with no `AGENTS:` line passed."""
    (repo / "human.txt").write_text("human work\n")
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=Andy", "-c", "user.email=andy.holst@protonmail.com", "commit", "-q", "-m", "human")
    (repo / "bot.txt").write_text("bot work\n")
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=Asimov Agent", "-c", "user.email=support@docondee.com", "commit", "-q", "-m", "bot")

    authors = hy.range_authors(repo, "main", "feature")          # newest first, and the fixture's own commit is here
    assert "support@docondee.com" in authors and "andy.holst@protonmail.com" in authors, authors
    assert hy.is_bot_pr(repo, "main", "feature") is True
    items = hy.pr_agents_line_findings(repo, "feature", "main", "Closes #792.\n\nNo citation here.\n")
    assert items, "a mixed range must still be gated"


def test_a_human_only_range_is_skipped_not_failed(repo: Path):
    git(repo, "checkout", "-q", "-b", "human-only", "main")
    (repo / "h.txt").write_text("human\n")
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=Andy", "-c", "user.email=andy.holst@protonmail.com", "commit", "-q", "-m", "human only")
    assert hy.is_bot_pr(repo, "main", "human-only") is False
    assert hy.pr_agents_line_findings(repo, "human-only", "main", "no citation, and that is fine\n") == []


def test_the_cli_exits_non_zero_for_an_unreachable_citation(repo: Path, tmp_path: Path):
    git(repo, "checkout", "-q", "-b", "scratch", "main")     # never commit onto main: it must stay put
    elsewhere = commit(repo, "d.txt", "somewhere else")
    git(repo, "checkout", "-q", "feature")
    f = tmp_path / "body.md"
    f.write_text(body(elsewhere))
    git(repo, "-c", "user.name=Asimov Agent", "-c", "user.email=support@docondee.com",
        "commit", "-q", "--allow-empty", "-m", "a bot leg commits here")     # the gate only holds bot PRs
    rc = hy.main(["agents-line", "--root", str(repo), "--head", "feature", "--base", "main",
                  "--body-file", str(f)])
    assert rc == 1
    f.write_text(body(git(repo, "rev-parse", "main")))
    assert hy.main(["agents-line", "--root", str(repo), "--head", "feature", "--base", "main",
                    "--body-file", str(f)]) == 0


def test_the_agents_gate_is_wired_into_both_guard_docs_and_full_ci():
    """The #792 preflight must actually RUN on a PR — not just exist as a subcommand (issue #1675).

    Before this fix the `agents-line` subcommand was invoked nowhere: `make check-pr-hygiene` runs
    `check` + `changes-index` only, neither of which reads a PR body, and `agents-line` needs the
    LIVE PR body (--head/--base/--body-file) that no hermetic chain passes. So a bot PR merged green
    with no `AGENTS:` line. Both the full pipeline's `guard` job (ci.yml) and the always-present
    docs gate (scope.yml, which is what a docs-only PR lands on) must drive it beside
    `check-pr-closing`, with the same live-body fetch (issue #1589) and the pair of refs the
    ancestry read needs.
    """
    for rel in (".github/workflows/ci.yml", ".github/workflows/scope.yml"):
        txt = (REPO / rel).read_text()
        assert "make check-pr-agents-line" in txt, f"{rel} must run the #792 AGENTS preflight"
        # the gate step sits directly after a make check-pr-closing step that fetches the live body
        step_from = txt.index("make check-pr-closing")
        between = txt[step_from:txt.index("make check-pr-agents-line")]
        assert "gh api" in between, rel
        assert "PR_HEAD:" in txt and "PR_BASE: origin/main" in txt, rel
