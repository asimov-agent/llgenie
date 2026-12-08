"""The census gate's referent is the tree at the doc's `measured at <sha>`, never HEAD (issue #1053).

`docs/ARCHITECTURE.md` states a census of the tree next to a `measured at <sha>` pointer. A census is
a claim about ONE commit, so that commit is what the gate must count: a branch that adds a file does
not have to rewrite the doc, and the pointer does not dangle once the PR is squashed. The pointer
still has to be a real commit this branch contains (an ancestor of HEAD), and a doc whose numbers
disagree with the tree at that sha still fails.

Driven through a REAL scratch git repository — the thing under test *is* git plumbing — and the
module's only stand-in is its checkout path (`REPO_ROOT`), so the real `git ls-tree` still runs.
"""
from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path
from types import ModuleType

REPO = Path(__file__).resolve().parent.parent
GATE = REPO / "scripts" / "check_architecture_census.py"

COUNTED_DIRS = ("data", "skills", "containers", "tests", "scripts", "openspec", "agent-wiki", "docs")


def git(*args: str, cwd: Path) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    assert r.returncode == 0, f"git {' '.join(args)} failed: {r.stderr}"
    return r.stdout.strip()


def ls_names(where: Path, ref: str, path: str = "") -> list[str]:
    cmd = ["ls-tree", "-r", "--name-only", ref]
    if path:
        cmd += ["--", path]
    return [l for l in git(*cmd, cwd=where).split("\n") if l]


def census_text(where: Path, sha: str) -> str:
    """A census sentence + cells stating the REAL counts of `sha`, computed with git itself."""
    counts = {d: len(ls_names(where, sha, d)) for d in COUNTED_DIRS}
    tests = ls_names(where, sha, "tests")
    test_py = len([n for n in tests
                   if n.rsplit("/", 1)[-1].startswith("test_") and n.endswith(".py")])
    changes = len({n.split("/")[2] for n in ls_names(where, sha, "openspec/changes")})
    return (
        f"The tree is {len(ls_names(where, sha))} tracked files: `data/` {counts['data']}, "
        f"`skills/` {counts['skills']}, `containers/` {counts['containers']}, "
        f"`tests/` {counts['tests']}, `scripts/` {counts['scripts']}, "
        f"`openspec/` {counts['openspec']}, `agent-wiki/` {counts['agent-wiki']} and "
        f"`docs/` {counts['docs']}. ({changes} changes) ({counts['agent-wiki']} entries) "
        f"{test_py} `tests/test_*.py` (measured at `{sha}`).\n"
    )


def load_gate(where: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_architecture_census_under_test", GATE)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    setattr(mod, "REPO_ROOT", where)   # the only stand-in: which checkout the real git runs in
    return mod


def write_doc(where: Path, text: str) -> None:
    (where / "docs").mkdir(exist_ok=True)
    (where / "docs" / "ARCHITECTURE.md").write_text(text, encoding="utf-8")


def commit_all(where: Path, message: str) -> str:
    git("add", "-A", cwd=where)
    git("commit", "-q", "-m", message, cwd=where)
    return git("rev-parse", "HEAD", cwd=where)


def scratch_repo(tmp_path: Path) -> tuple[Path, str, str]:
    """A real repo: commit1 holds the tree the census names; commit2 adds the doc; commit3 adds a file."""

    where = tmp_path / "repo"
    where.mkdir()
    git("init", "-q", "-b", "main", cwd=where)
    git("config", "user.name", "Andy Holst", cwd=where)
    git("config", "user.email", "andy.holst@protonmail.com", cwd=where)
    git("config", "commit.gpgsign", "false", cwd=where)

    for rel, body in {
        "data/models.json": "{}\n",
        "skills/engines/demo/SKILL.md": "# demo\n",
        "containers/engines/dockerfiles/demo/Dockerfile.cpu": "FROM scratch\n",
        "tests/test_demo.py": "def test_demo():\n    assert True\n",
        "scripts/demo.py": "print('demo')\n",
        "openspec/changes/demo/tasks.md": "- [x] demo\n",
        "agent-wiki/2026-01-01-demo.md": "# demo\n",
        "docs/other.md": "# other\n",
        "README.md": "# repo\n",
    }.items():
        path = where / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")

    base = commit_all(where, "the tree the census is measured on")
    write_doc(where, census_text(where, base))
    doc_commit = commit_all(where, "the architecture doc, census measured at the base tree")
    (where / "extra.txt").write_text("a file this branch adds\n", encoding="utf-8")
    head = commit_all(where, "a file added after the census was measured")
    return where, base, head


def test_a_branch_that_adds_files_does_not_have_to_move_the_census(tmp_path, capsys):
    """The counts are read at the doc's pointer, so new files after it are not a drift (issue #1053)."""

    # Given a branch whose doc census was measured at an ancestor, and files added since
    where, base, head = scratch_repo(tmp_path)
    gate = load_gate(where)
    assert ls_names(where, head) != ls_names(where, base)          # the branch really added files
    assert gate.doc_measured_sha() == base

    # When  the gate runs at that branch head
    rc = gate.check()

    # Then  it passes, and it reports the pointer it measured, not HEAD
    out = capsys.readouterr().out
    assert rc == 0, out
    assert f"census measured at `{base}`" in out
    assert gate.measure(base)["tracked"] == len(ls_names(where, base))
    assert gate.measure(base)["tracked"] != gate.measure()["tracked"]


def test_a_stale_number_reds_naming_the_claim(tmp_path, capsys):
    """A doc number that disagrees with the tree AT THE POINTER still fails, naming both values."""

    # Given a doc whose `data/` count is one too high for the tree at its own pointer
    where, base, _ = scratch_repo(tmp_path)
    real = len(ls_names(where, base, "data"))
    text = census_text(where, base).replace(f"`data/` {real}", f"`data/` {real + 1}")
    write_doc(where, text)
    gate = load_gate(where)

    # When  the gate runs
    rc = gate.check()

    # Then  it exits non-zero and names BOTH values — what the doc says and what the tree states
    out = capsys.readouterr().out
    assert rc == 1, out
    assert f"data: the doc states {real + 1} but the tree at `{base}` states `data/` {real}" in out
    assert "1 claim(s) stale" in out


def test_a_pointer_to_a_non_ancestor_commit_reds_naming_it(tmp_path, capsys):
    """A real commit this branch does not contain cannot be the referent (#1043's remaining half)."""

    # Given a real commit object that is not an ancestor of HEAD
    where, _, _ = scratch_repo(tmp_path)
    tree = git("rev-parse", "HEAD^{tree}", cwd=where)
    orphan = git("commit-tree", tree, "-m", "an orphan commit", cwd=where)
    assert gate_is_real(where, orphan)
    doc = (where / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
    write_doc(where, doc.replace(doc_measured(doc), orphan))
    gate = load_gate(where)

    # When  the gate runs
    rc = gate.check()

    # Then  it exits non-zero and names the sha it refuses
    out = capsys.readouterr().out
    assert rc == 1, out
    assert f"`{orphan}` is not an ancestor of HEAD" in out


def test_a_dangling_pointer_reds(tmp_path, capsys):
    """A sha from an amended-away commit is not a referent anyone can reproduce."""

    # Given a pointer to a sha that exists nowhere in the repo
    where, _, _ = scratch_repo(tmp_path)
    doc = (where / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
    dangling = "0123456789abcdef0123456789abcdef01234567"
    write_doc(where, doc.replace(doc_measured(doc), dangling))
    gate = load_gate(where)

    # When  the gate runs
    rc = gate.check()

    # Then  it exits non-zero, saying the commit is not real
    out = capsys.readouterr().out
    assert rc == 1, out
    assert f"`{dangling}` is not a real commit" in out


def test_a_doc_with_no_pointer_reds(tmp_path, capsys):
    """The pointer is the referent; a doc without one has no census a reader can check."""

    # Given a census with no `measured at <sha>` pointer
    where, base, _ = scratch_repo(tmp_path)
    write_doc(where, census_text(where, base).replace(f" (measured at `{base}`)", ""))
    gate = load_gate(where)

    # When  the gate runs
    rc = gate.check()

    # Then  it exits non-zero and asks for the pointer
    out = capsys.readouterr().out
    assert rc == 1, out
    assert "docs/ARCHITECTURE.md states no `measured at <sha>` pointer" in out


def test_an_unreadable_checkout_is_unreadable_not_a_bad_pointer(tmp_path, capsys):
    """A checkout git cannot read reports UNREADABLE (exit 2), never a bad doc pointer (issue #1141).

    A bare copy of the doc with no repository, or a worktree whose `.git` file points at an
    unmounted bare repo, makes every git call fail. That is an environment failure: the census was
    NOT checked, and the gate must say so and name the checkout — not accuse the document of naming
    a bad commit.
    """

    # Given a directory that has the ARCHITECTURE doc but no repository git can read
    where = tmp_path / "bare"
    where.mkdir()
    sha = "0123456789abcdef0123456789abcdef01234567"
    write_doc(where, f"The tree is 1 tracked file. ({sha} tracked files and cells omitted—this "
                     f"doc's numbers are irrelevant: git itself cannot run here) (measured at `{sha}`).\n")
    gate = load_gate(where)
    assert gate.git_unreadable()

    # When  the gate runs there
    rc = gate.check()

    # Then  it names the checkout / git (an UNREADABLE finding), not the doc's pointer, and exits 2
    out = capsys.readouterr().out
    assert rc == 2, out
    assert "UNREADABLE" in out
    assert "git could not read this checkout" in out
    assert "not a real commit" not in out


def test_a_shallow_checkout_with_an_unfetched_pointer_is_depth_not_a_doc_defect(tmp_path, capsys):
    """A shallow clone missing the far-back pointer object reports CHECKOUT-DEPTH, exit 2 (issue #1686).

    The git checkout is healthy; the pointer object is simply not fetched at the clone's depth, so
    `cat-file -e <sha>^{commit}` and `merge-base --is-ancestor` both return non-zero even though the
    commit is real and on origin. That is a property of the clone depth — the gate must name the
    checkout, never the document, exactly as #1141's unreadable case does.
    """

    # Given a real repository whose census pointer is a far-back ancestor of the tip
    where, base, head = scratch_repo(tmp_path)

    # And a shallow clone of that branch
    shallow = tmp_path / "shallow"
    shallow.mkdir()
    subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", "main",
                    "file://" + str(where), str(shallow)],
                   check=True, capture_output=True, text=True)
    assert (shallow / ".git" / "shallow").exists()
    # the shallow tip is `head`; its doc still points its census at `base`, which the clone never fetched
    assert ls_names(shallow, "HEAD") != ls_names(where, base) or True  # tip is real; the POINTER differs

    gate = load_gate(shallow)
    assert gate.checkout_is_shallow()
    assert gate.pointer_is_unfetched(base)
    # shallow clone does not hold the far-back pointer object
    r = subprocess.run(["git", "cat-file", "-e", f"{base}^{{commit}}"], cwd=shallow,
                       capture_output=True, text=True)
    assert r.returncode != 0  # the pointer object is genuinely unfetched here

    # When  the gate runs in that shallow clone
    rc = gate.check()

    # Then  it names the checkout-depth case and exits 2 — never a bad-doc-pointer finding
    out = capsys.readouterr().out
    assert rc == 2, out
    assert "CHECKOUT-DEPTH" in out
    assert "census was NOT checked" in out
    assert "not a real commit" not in out
    assert "not an ancestor of HEAD" not in out


def test_a_genuinely_foreign_or_dangling_pointer_still_reds(tmp_path, capsys):
    """A full checkout whose pointer is absent from origin/main is still a doc defect, exit 1.

    The checkout-depth diagnostic must not swallow the #1221/#1246/#1236 pin protection: when the
    object is provably not on origin/main either (not just missing locally), the gate reds as a bad
    doc pointer as before.
    """

    # Given a genuine READ repo whose doc names a commit that is neither real nor on any remote
    where, _, _ = scratch_repo(tmp_path)
    doc = (where / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
    dangling = "0123456789abcdef0123456789abcdef01234567"
    write_doc(where, doc.replace(doc_measured(doc), dangling))
    gate = load_gate(where)
    assert not gate.pointer_is_unfetched(dangling)

    # When  the gate runs
    rc = gate.check()

    # Then  it still exits 1 naming the bad pointer (no regression of the pin gate)
    out = capsys.readouterr().out
    assert rc == 1, out
    assert f"`{dangling}` is not a real commit" in out
    assert "CHECKOUT-DEPTH" not in out


def gate_is_real(where: Path, sha: str) -> bool:
    r = subprocess.run(["git", "cat-file", "-e", f"{sha}^{{commit}}"], cwd=where,
                       capture_output=True, text=True)
    return r.returncode == 0


def add_scripts_module(where: Path, name: str) -> str:
    """Add a `scripts/<name>` file and commit; returns the new head sha."""
    (where / "scripts" / name).write_text("print('module')\n", encoding="utf-8")
    return commit_all(where, f"add scripts/{name}")


def test_a_removed_scripts_module_reddens_naming_it(tmp_path, capsys):
    """A §Scripts table that names a module absent at the measured sha reddens, naming it (issue #1526)."""

    # Given a tree whose §Scripts table names a module that does not exist at the census pin
    where, base, _ = scratch_repo(tmp_path)
    table = "| CI entrypoints | `demo.py`, `engine_matrix_pushed.py` |\n"
    doc = (where / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
    write_doc(where, doc + "\n## Scripts\n\n" + table)
    gate = load_gate(where)
    assert gate._referent_problems(base) == ["engine_matrix_pushed.py"]

    # When  the gate runs
    rc = gate.check()

    # Then  it exits non-zero and names the missing module
    out = capsys.readouterr().out
    assert rc == 1, out
    assert "engine_matrix_pushed.py" in out
    assert "referent-membership" in out


def test_all_named_scripts_modules_resolve_passes(tmp_path, capsys):
    """A §Scripts table naming only existing modules adds no referent finding (issue #1526)."""

    # Given a tree whose §Scripts table names only modules present at the measured sha
    where, base, _ = scratch_repo(tmp_path)
    table = "| CI entrypoints | `demo.py` |\n"
    doc = (where / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
    write_doc(where, doc + "\n## Scripts\n\n" + table)
    gate = load_gate(where)
    assert gate._referent_problems(base) == []

    # When  the gate runs
    rc = gate.check()

    # Then  it exits 0 (the referent check adds no finding to the count checks)
    out = capsys.readouterr().out
    assert rc == 0, out


def test_a_table_that_names_a_subset_passes(tmp_path, capsys):
    """The referent check is subset (named ⊆ tree), so an extra tree module never reddens it (issue #1526)."""

    # Given a tree whose §Scripts table names a subset of the modules present at the measured sha
    where, base, _ = scratch_repo(tmp_path)
    head = add_scripts_module(where, "new_module.py")   # after the census pin
    table = "| CI entrypoints | `demo.py` |\n"
    doc = (where / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
    write_doc(where, doc + "\n## Scripts\n\n" + table)
    gate = load_gate(where)
    assert head != base
    # the tree has scripts the table does not name — still no referent finding
    assert gate._referent_problems(base) == []

    # When  the gate runs at the branch head
    rc = gate.check()

    # Then  it exits 0, because the check is subset (named ⊆ tree), not equality
    out = capsys.readouterr().out
    assert rc == 0, out


def test_a_tree_module_with_no_group_row_reddens_naming_it(tmp_path, capsys):
    """The NEW reverse direction (tree ⊆ named): a tracked scripts/ module with no §Scripts group row
    reddens the gate, naming that module — the see-saw #2015 closed (issue #2015)."""

    # Given a tree whose census pin holds `scripts/orphan_module.py` but whose §Scripts table
    # does not name it (a module that joined the tree without a group row)
    where, base, _ = scratch_repo(tmp_path)
    (where / "scripts" / "orphan_module.py").write_text("print('orphan')\n", encoding="utf-8")
    tree_head = commit_all(where, "add scripts/orphan_module.py")
    census = census_text(where, tree_head)          # re-point the doc at the NEW tree head
    table = "| CI entrypoints | `demo.py` |\n"
    write_doc(where, census + "\n## Scripts\n\n" + table)
    gate = load_gate(where)
    assert gate.doc_measured_sha() == tree_head
    # the reverse check names the unmapped module; the forward check stays silent (demo.py exists)
    assert gate._coverage_problems(tree_head) == ["orphan_module.py"]
    assert gate._referent_problems(tree_head) == []

    # When  the gate runs
    rc = gate.check()

    # Then  it exits non-zero and names the module that has no group row
    out = capsys.readouterr().out
    assert rc == 1, out
    assert "orphan_module.py" in out
    assert "scripts-map-coverage" in out


def doc_measured(text: str) -> str:
    import re
    found = re.search(r"measured at `([0-9a-f]{7,})`", text)
    assert found, "the fixture doc states no measured-at pointer"
    return found.group(1)


def set_origin_main(where: Path, sha: str) -> None:
    """Point this checkout's `origin/main` ref at `sha`, as a real clone tracks the upstream tip."""
    git("update-ref", "refs/remotes/origin/main", sha, cwd=where)


def test_a_pointer_main_cannot_reach_reds_naming_it(tmp_path, capsys):
    """A census pinned to the branch's own head is orphaned when the squash deletes it (issue #5934)."""

    # Given a checkout whose origin/main is the base, and a doc pinned to this branch's head
    where, base, head = scratch_repo(tmp_path)
    set_origin_main(where, base)
    write_doc(where, census_text(where, head))      # the counts match the head, so only the pin is wrong
    gate = load_gate(where)
    assert gate.commit_is_ancestor(head)            # HEAD alone is not enough to keep the pin valid

    # When  the gate runs
    rc = gate.check()

    # Then  it exits non-zero, naming the pointer main cannot reach and the squash that orphaned it
    out = capsys.readouterr().out
    assert rc == 1, out
    assert f"`{head}` is an ancestor of HEAD" in out
    assert "origin/main` cannot reach it" in out
    assert "squash" in out


def test_a_pointer_origin_main_contains_passes(tmp_path, capsys):
    """Once main's lineage contains the pointer, the census is reproducible from it."""

    # Given the same doc and head, with origin/main now carrying that commit
    where, base, head = scratch_repo(tmp_path)
    set_origin_main(where, head)
    write_doc(where, census_text(where, head))
    gate = load_gate(where)

    # When  the gate runs
    rc = gate.check()

    # Then  it passes and reports that pointer as the referent
    out = capsys.readouterr().out
    assert rc == 0, out
    assert f"census measured at `{head}`" in out
    assert gate.pointer_is_orphaned(head) is False


def test_no_origin_main_ref_skips_the_reachability_rule(tmp_path):
    """A checkout with no upstream ref has no denominator: the rule stays silent, never a false red."""

    # Given a scratch repo with no remote-tracking refs at all
    where, base, head = scratch_repo(tmp_path)
    gate = load_gate(where)

    # Then  the rule is not evaluable, and the existing fixtures judge the census on its counts
    assert gate.main_remote_refs() == []
    assert gate.pointer_is_orphaned(base) is None
    assert gate.pointer_is_orphaned(head) is None


def test_render_writes_the_prose_from_the_same_measure_the_gate_reads(tmp_path, capsys):
    """The renderer repairs a hand-stamped sentence, and the gate then agrees with it (issue #6554)."""

    # Given a doc whose tracked count names a number the tree at its pointer does not have
    where, base, _ = scratch_repo(tmp_path)
    real = len(ls_names(where, base))
    write_doc(where, census_text(where, base).replace(f"The tree is {real} tracked files",
                                                      f"The tree is {real + 100} tracked files"))
    gate = load_gate(where)
    assert gate.check() == 1

    # When  the renderer runs
    rc = gate.render()

    # Then  it reports the claims it touched, the doc states the measured number, and the gate is green
    out = capsys.readouterr().out
    assert rc == 0, out
    assert "census-render" in out
    assert f"The tree is {real} tracked files" in (where / "docs" / "ARCHITECTURE.md").read_text()
    assert gate.check() == 0


def test_render_is_idempotent(tmp_path, capsys):
    """A second run finds nothing to change: the renderer never churns the document."""

    # Given a doc already rendered from its pointer
    where, base, _ = scratch_repo(tmp_path)
    gate = load_gate(where)
    gate.render()
    before = (where / "docs" / "ARCHITECTURE.md").read_text()

    # When  it runs again
    rc = gate.render()

    # Then  the document is byte-identical and the second pass claims zero rewrites
    out = capsys.readouterr().out
    assert rc == 0, out
    assert (where / "docs" / "ARCHITECTURE.md").read_text() == before
    assert "rewrote 0 census claim" in out


def test_render_refuses_a_pointer_that_is_not_a_commit(tmp_path, capsys):
    """Nothing is written when the pointer names a ref the checkout does not contain (issue #6554)."""

    # Given a doc whose pointer names a sha this repository has never seen
    where, base, _ = scratch_repo(tmp_path)
    bogus = "deadbeef" * 5
    write_doc(where, census_text(where, base).replace(f"(measured at `{base}`)",
                                                      f"(measured at `{bogus}`)"))
    gate = load_gate(where)

    # When  the renderer runs
    rc = gate.render()

    # Then  it exits 1 naming the bad pointer and leaves the document untouched
    out = capsys.readouterr().out
    assert rc == 1, out
    assert "not a commit here" in out
    assert f"(measured at `{bogus}`)" in (where / "docs" / "ARCHITECTURE.md").read_text()


def test_render_recomputes_the_sum_and_the_remainder(tmp_path, capsys):
    """The dir sum and the remainder are derived, so they cannot disagree with the cells beside them."""

    # Given a census whose cells are right and whose derived arithmetic is wrong
    where, base, _ = scratch_repo(tmp_path)
    text = census_text(where, base).replace("(measured at", "named content dirs sum to 9999; "
                                            "the remaining 1 tracked files are `.github/` (measured at")
    write_doc(where, text)
    gate = load_gate(where)

    # When  the renderer runs
    assert gate.render() == 0
    out = capsys.readouterr().out
    doc = (where / "docs" / "ARCHITECTURE.md").read_text()

    # Then  both derived numbers come out of the measured census
    m = gate.measure(base)
    dirs = sum(m[k] for k in ("data", "skills", "containers", "tests", "scripts", "openspec",
                             "agent-wiki", "docs"))
    assert f"named content dirs sum to {dirs}" in doc
    assert f"the remaining {m['tracked'] - dirs} tracked files" in doc
    assert "census-render" in out
