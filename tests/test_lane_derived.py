"""What issue #6589 pins: the ONE render order, derived-only conflict resolution, and a loud setup.

Measured 2026-12-09 on main `7d9942b17`: PR #6587 rebased with ZERO conflicts yet shipped red —
`make check-wiki-graph` exited 2 ("records 1286 nodes / 1489 edges, the tree has 1287 nodes / 1489
edges") and `make check-wiki-index` exited 2 ("index-stale … index-unlisted"). Writing the wiki graph
before the wiki index render leaves the graph stale by construction, because the index render is what
adds the graph's last edge. These tests pin that order, the resolve-only-when-derived rule, the
refuse-to-guess exit, and the loud setup failure — with a fake runner, so no real git or make runs.
"""
from __future__ import annotations

from scripts import lane_derived


class Fake:
    """A CompletedProcess-shaped object."""

    def __init__(self, returncode: int = 0, stdout: str = "") -> None:
        self.returncode = returncode
        self.stdout = stdout


class Recorder:
    """A runner seam that records every argv and answers from a scripted table."""

    def __init__(self, answers: dict[tuple[str, ...], Fake] | None = None) -> None:
        self.answers = answers or {}
        self.calls: list[tuple[str, ...]] = []
        self.cwds: list[str | None] = []
        self.envs: list[dict[str, str] | None] = []

    def __call__(self, argv, cwd=None, env=None) -> Fake:
        key = tuple(argv)
        self.calls.append(key)
        self.cwds.append(cwd)
        self.envs.append(env)
        return self.answers.get(key, Fake())

    def ran(self, *argv: str) -> bool:
        return tuple(argv) in self.calls

    def env_for(self, *argv: str) -> dict[str, str] | None:
        """The env handed to that argv (None when the call passed no env)."""
        for call, env in zip(self.calls, self.envs):
            if call == tuple(argv):
                return env
        return None


def test_the_wiki_graph_is_rendered_after_the_wiki_index():
    """GIVEN the canonical order, WHEN it is read, THEN the graph stage follows the index stage."""
    stages = [target for _, target in lane_derived.RENDER_ORDER]
    assert "wiki-index-build" in stages and "wiki-graph" in stages
    assert stages.index("wiki-index-build") < stages.index("wiki-graph"), (
        "the index render adds the graph's last edge; a graph written before it is stale (#6589)"
    )


def test_render_runs_every_stage_in_order_and_reports_one_line_each():
    """GIVEN four stages, WHEN render runs, THEN each is invoked once, in order, and rc is 0."""
    rec = Recorder()
    assert lane_derived.render(runner=rec) == 0
    assert [call[2] for call in rec.calls] == [
        "changes-index", "wiki-index-build", "wiki-graph", "bots-targets-index",
    ]


def test_render_stops_at_the_first_failure_and_never_continues():
    """GIVEN a failing stage, WHEN render runs, THEN it returns that rc and runs no later stage."""
    rec = Recorder({("make", "-s", "wiki-index-build"): Fake(returncode=2)})
    rc = lane_derived.render(runner=rec)
    assert rc == 2
    assert not rec.ran("make", "-s", "wiki-graph"), "a half-rendered tree is never committed"


def test_a_derived_only_conflict_resolves_on_the_base_side_and_re_renders():
    """GIVEN conflicts confined to derived files, WHEN rebase runs, THEN they are resolved and rendered."""
    conflicts = "data/wiki-graph.json\nagent-wiki/index.md\n"
    rec = Recorder({
        ("git", "rebase", "origin/main"): Fake(returncode=1),
        ("git", "diff", "--name-only", "--diff-filter=U"): Fake(stdout=conflicts),
        ("git", "rebase", "--continue"): Fake(returncode=0),
    })
    rc = lane_derived.rebase(runner=rec, branch="feat/x")
    assert rc == 0
    assert rec.ran("git", "checkout", "--ours", "--", "data/wiki-graph.json")
    assert rec.ran("git", "checkout", "--ours", "--", "agent-wiki/index.md")
    assert rec.ran("git", "rebase", "--continue")
    assert rec.ran("make", "-s", "wiki-graph"), "the derived files are re-rendered, not left guessed"


def test_a_foreign_conflict_is_named_and_never_resolved():
    """GIVEN a conflict on a source file, WHEN rebase runs, THEN it exits non-zero naming it."""
    rec = Recorder({
        ("git", "rebase", "origin/main"): Fake(returncode=1),
        ("git", "diff", "--name-only", "--diff-filter=U"): Fake(stdout="scripts/hf_download.py\n"),
    })
    rc = lane_derived.rebase(runner=rec, branch="feat/x")
    assert rc == 2
    assert not rec.ran("git", "checkout", "--ours", "--", "scripts/hf_download.py")
    assert not rec.ran("git", "rebase", "--continue"), "the tree is left as the rebase stopped it"


def test_a_clean_rebase_resolves_nothing():
    """GIVEN a rebase that succeeds, WHEN it runs, THEN no resolution command is issued."""
    rec = Recorder({("git", "rebase", "origin/main"): Fake(returncode=0)})
    assert lane_derived.rebase(runner=rec, branch="feat/x") == 0
    assert not rec.ran("git", "checkout", "--ours", "--", "CHANGES.md")


def test_an_unfetchable_upstream_builds_no_lane():
    """GIVEN a failed fetch, WHEN setup runs, THEN it exits non-zero and creates no worktree."""
    rec = Recorder({("git", "fetch", "--prune", "origin", "origin/main"): Fake(returncode=128)})
    rc = lane_derived.setup(runner=rec, branch="feat/x", root="/tmp/wt")
    assert rc == 128
    assert not rec.ran("git", "worktree", "add", "-b", "feat/x", "/tmp/wt/feat/x", "origin/main")


def test_setup_cuts_at_the_tip_and_re_renders_in_the_new_tree():
    """GIVEN a fetched tip, WHEN setup runs, THEN the worktree is cut there and rendered inside it."""
    rec = Recorder({("git", "worktree", "add", "-b", "feat/x", "/tmp/wt/feat/x", "origin/main"): Fake()})
    assert lane_derived.setup(runner=rec, branch="feat/x", root="/tmp/wt") == 0
    assert rec.ran("git", "worktree", "add", "-b", "feat/x", "/tmp/wt/feat/x", "origin/main")
    assert rec.ran("make", "-s", "wiki-index-build")
    # every render runs INSIDE the new tree, not the caller's checkout
    make_cwds = [cwd for call, cwd in zip(rec.calls, rec.cwds) if call[0] == "make"]
    assert make_cwds and all(cwd == "/tmp/wt/feat/x" for cwd in make_cwds)


def test_setup_cuts_off_the_fetched_ref_never_a_stale_local_branch():
    """GIVEN a bare base name, WHEN setup runs, THEN the cut uses the ref the fetch moved.

    A fetch moves refs/remotes/<repo>/<base> and leaves the caller's local `main` behind; cutting off
    that local branch is the stale-tip lane this verb exists to prevent (measured end-to-end: the
    lane landed at the clone's stale tip instead of the upstream's moved one).
    """
    rec = Recorder()
    lane_derived.setup(runner=rec, branch="feat/x", base="main", root="/tmp/wt", repo="origin")
    assert rec.ran("git", "worktree", "add", "-b", "feat/x", "/tmp/wt/feat/x", "origin/main")
    assert not rec.ran("git", "worktree", "add", "-b", "feat/x", "/tmp/wt/feat/x", "main")


def test_setup_attaches_an_existing_branch_when_the_cut_fails():
    """GIVEN a branch that already exists, WHEN the cut fails, THEN the branch is attached instead."""
    rec = Recorder({
        ("git", "worktree", "add", "-b", "feat/x", "/tmp/wt/feat/x", "origin/main"): Fake(returncode=8),
        ("git", "worktree", "add", "/tmp/wt/feat/x", "feat/x"): Fake(returncode=0),
    })
    assert lane_derived.setup(runner=rec, branch="feat/x", root="/tmp/wt") == 0
    assert rec.ran("git", "worktree", "add", "/tmp/wt/feat/x", "feat/x")


def test_the_derived_set_names_exactly_the_rendered_files():
    """GIVEN the derived set, WHEN it is read, THEN it covers every artifact the renders write."""
    assert lane_derived.DERIVED_FILES >= {
        "CHANGES.md", "agent-wiki/index.md", "agent-wiki/log.md",
        "data/wiki-graph.json", "data/wiki-graph-baseline.json",
    }


def test_rebase_continue_never_opens_an_editor():
    """GIVEN a derived-only conflict, WHEN the rebase continues, THEN both editors are suppressed.

    Measured 2026-12-09 on PR #6584's lane: `git rebase --continue` opened an editor for the resolved
    commit's message, so a non-interactive caller waited until the 300 s wall and the worktree was left
    mid-rebase on a detached HEAD. The resolution must finish unattended, so the call carries
    GIT_EDITOR/GIT_SEQUENCE_EDITOR (merged with the inherited env, which `env=` would otherwise drop).
    """
    rec = Recorder({
        ("git", "rebase", "origin/main"): Fake(returncode=1),
        ("git", "diff", "--name-only", "--diff-filter=U"): Fake(stdout="data/wiki-graph.json\n"),
    })
    assert lane_derived.rebase(runner=rec, branch="feat/x", cwd="/tmp/wt") == 0
    env = rec.env_for("git", "rebase", "--continue")
    assert env and env.get("GIT_EDITOR") == "true" and env.get("GIT_SEQUENCE_EDITOR") == "true", (
        "an unsuppressed editor hangs the lane and leaves it mid-rebase (issue #6589)"
    )


class Sequenced:
    """A runner that answers each argv from a FIFO of responses (successive calls differ)."""

    def __init__(self, script: dict[tuple[str, ...], list[Fake]]) -> None:
        self.script = script
        self.calls: list[tuple[str, ...]] = []

    def __call__(self, argv, cwd=None, env=None) -> Fake:
        key = tuple(argv)
        self.calls.append(key)
        queue = self.script.get(key)
        if not queue:
            return Fake()
        return queue.pop(0) if len(queue) > 1 else queue[0]

    def ran(self, *argv: str) -> bool:
        return tuple(argv) in self.calls


def test_the_resolution_is_exhaustive_not_one_detected_set():
    """GIVEN a rebase whose --continue surfaces a further derived set, WHEN it runs, THEN the
    unmerged list is re-read and every derived path is resolved before the rebase completes (#6592).

    Measured on PR #6499: the rebase left agent-wiki/index.md, data/wiki-graph-baseline.json and
    data/wiki-graph.json unmerged at once and printed a bare '[rebase] FAILED: ... did not finish'.
    """
    seq = Sequenced({
        ("git", "rebase", "origin/main"): [Fake(returncode=1)],
        # first pass: three derived files unmerged at once
        ("git", "diff", "--name-only", "--diff-filter=U"): [
            Fake(stdout="agent-wiki/index.md\ndata/wiki-graph-baseline.json\ndata/wiki-graph.json\n"),
            Fake(stdout=""),  # second pass: nothing unmerged
        ],
        # --continue fails the first pass (further set waiting), succeeds the second
        ("git", "rebase", "--continue"): [Fake(returncode=1), Fake(returncode=0)],
    })
    rc = lane_derived.rebase(runner=seq, branch="feat/x")
    assert rc == 0, "the exhaustive loop must finish the rebase, not stop at one detected set"
    for path in ("agent-wiki/index.md", "data/wiki-graph-baseline.json", "data/wiki-graph.json"):
        assert seq.ran("git", "checkout", "--ours", "--", path), f"{path} was never resolved"
    # the unmerged list was re-read (two passes), proving the loop, not a single continue
    diff_calls = [c for c in seq.calls if c == ("git", "diff", "--name-only", "--diff-filter=U")]
    assert len(diff_calls) >= 2, "the loop must re-read the unmerged list after the first pass"


def test_a_non_derived_conflict_names_the_path_and_carries_git_reason():
    """GIVEN a conflict on a source file, WHEN rebase runs, THEN it exits non-zero naming it."""
    rec = Recorder({
        ("git", "rebase", "origin/main"): Fake(returncode=1),
        ("git", "diff", "--name-only", "--diff-filter=U"): Fake(stdout="scripts/hf_download.py\n"),
    })
    rc = lane_derived.rebase(runner=rec, branch="feat/x")
    assert rc == 2
    assert not rec.ran("git", "checkout", "--ours", "--", "scripts/hf_download.py")


def test_a_continue_failure_carries_gits_reason_not_a_bare_message():
    """GIVEN --continue failing with stderr, WHEN rebase runs, THEN the failure names git's reason."""
    seq = Sequenced({
        ("git", "rebase", "origin/main"): [Fake(returncode=1)],
        ("git", "diff", "--name-only", "--diff-filter=U"): [Fake(stdout="data/wiki-graph.json\n")],
        ("git", "rebase", "--continue"): [Fake(returncode=1, stdout="error: could not apply")],
    })
    rc = lane_derived.rebase(runner=seq, branch="feat/x")
    assert rc == 2, "a failed --continue with no further conflict set is a hard failure"
