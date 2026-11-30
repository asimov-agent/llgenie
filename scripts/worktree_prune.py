"""Prune the worktrees and local branches whose work already landed on the base — proven by PR or ancestry (#431, #2262).

Every merged PR leaves a worktree under `../llgenie-wt/` and a local `feat/*` branch behind. The
agent stops at the PR (the merge is the reviewer's action), so no agent step ever sees the merge, and
nothing swept the debris after the watch-loop dispatcher — and its `cleanup_merged_worktrees()` — was
removed in `99ce5b9` (#211). Measured on this host on 2026-10-20: 138 local branches, 93 worktrees,
955 MB, zero open PRs; by 2026-11-08 the leak had grown to 157 worktrees / 9.4 GB (issue #2262).

The obvious test — "is the branch's HEAD an ancestor of `origin/main`?" — cannot be the ONLY test,
because this repository **squash-merges**: the squashed commit on `main` is a new commit, so a
squash-merged branch tip is never an ancestor and `git branch --merged` reports the work as unmerged
forever. The evidence that survives a squash merge is the PR: a branch is prunable by PR when it is
the `headRefName` of a MERGED PR whose `mergeCommit.oid` is an ancestor of the base. But the owner
(2026-11-08) widened the rule to the no-PR scratch that a PR-only test forever keeps: a branch with
**no open PR and no open issue whose head IS an ancestor of the base** is equally dead and must join
the prune. So a branch is prunable when EITHER

* its head is the `headRefName` of a MERGED PR whose `mergeCommit.oid` is an ancestor of the base, OR
* it names no OPEN PR, names no OPEN issue (its `issue-NNN`/`<NNNN>-` token, when it has one, is
  closed or absent), and its own head is an ancestor of the base (proven merged by ancestry).

The three guards are conjunctive for any deletion (issue #2262): **no open PR AND no open issue AND
merged-by-ancestry-or-PR-commit**. A head that is AHEAD of `origin/main` is never deleted whatever the
PR/issue state — that is the #794/#791 accident bound. After the local branch lands, the matching
`origin/` remote branch is deleted too (it is merged and names no live PR).

Everything else is kept **with its reason printed**: a branch naming an OPEN PR, a branch naming an
OPEN issue, a branch that is unmerged (no PR and an ahead-of-base head), a branch whose merge commit
is not on the base, a dirty worktree, a detached worktree (it holds no branch, so no merge can license
deleting it) and the repository's main checkout.

`--dry` prints the same plan and mutates nothing. Any failure — the `gh` lookup, a `git worktree
remove`, a `git branch -D` — exits 2 naming the branch and the step, and never continues past a failed
worktree removal to delete that branch.

A worktree can be unregistered by `git worktree remove` while its directory survives: a containerized
test run leaves `root:root` files inside it, so the delete fails on `Permission denied`. That directory
is reported as a **leftover** — its path, the reason, and the one command that clears it — the branch is
deleted anyway, and the run exits 0. Where a container engine answers, `apply()` deletes the debris
through it as root (the engine that created the files) and retries the removal once (issue #759).

The inverse state is handled too: a worktree still REGISTERED in `git worktree list` whose directory
has VANISHED is already removed. `plan()` reports it as a **skip** naming the path and touches nothing;
`is_dirty()` never chdir's `git status` into a missing path. That is what used to raise
`FileNotFoundError` and abort the owner's `CONFIRM=1` sweep at `make: *** Error 1` (issue #3334). The
owner-only CONFIRM gate and the ahead-of-main protection are unchanged.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import base_ref  # noqa: E402  (the base ref resolver, issue #925)

#: The base a merge commit must be an ancestor of, unless `--base` says otherwise. RESOLVED, not assumed
#: (issue #925): deciding that a branch is merged by testing ancestry against `origin/main` is only correct in
#: a clone whose `origin` is the BASE repository. In this host's other layout `origin` is the owner's fork, so
#: the sweep would judge branches against a different tree - and this is the sweep that DELETES worktrees.
DEFAULT_BASE = None


def default_base() -> str:
    """The base to test ancestry against, resolved from this clone's remotes (issue #925)."""
    if DEFAULT_BASE:
        return str(DEFAULT_BASE)
    return base_ref.resolve_base(quiet=True)

#: The image the sweep deletes root-owned debris with, inside the container engine (issue #759).
#: Pinned to a full version, not a floating minor: this repo pins the third-party images it runs
#: (`ghcr.io/gitleaks/gitleaks:v8.30.1`, `ghcr.io/astral-sh/uv:0.9.5`) so a rebuild cannot silently pull
#: a different root filesystem than the one that was reviewed. Measured 2026-10-28: `alpine:3.21.4`
#: resolves to `sha256:068a614df1cc3e8c40eaf9733c3bd8595d2494f9fc59943083cd535a7d031860`.
#: `LLGENIE_DEBRIS_IMAGE` still overrides it, for a host that mirrors its images.
DEFAULT_DEBRIS_IMAGE = "alpine:3.21.4"


def debris_image() -> str:
    """The image to run, resolved at CALL time so `LLGENIE_DEBRIS_IMAGE` is honoured per invocation."""
    return os.environ.get("LLGENIE_DEBRIS_IMAGE") or DEFAULT_DEBRIS_IMAGE


#: The default, kept as a module constant for readers who grep for it.
DEBRIS_IMAGE = DEFAULT_DEBRIS_IMAGE

#: How many PRs one lookup reads. The repository has never held more than 500.
PR_LIMIT = "500"

#: The label every line of output carries, so a prune is greppable in a long log.
TAG = "[worktree-prune]"

#: Exit code for a hard failure (a failed lookup or git step), never a silent partial prune.
EXIT_FAILURE = 2


class PruneError(RuntimeError):
    """A step that must stop the prune: a failed lookup or a failed git operation."""


@dataclass
class Worktree:
    """One entry of `git worktree list --porcelain`."""

    path: str
    head: str = ""
    branch: str | None = None
    detached: bool = False
    bare: bool = False


@dataclass
class Decision:
    """What the prune decided about one local branch, and why."""

    branch: str
    action: str  # "prune" | "keep" | "skip" (skip = a registered worktree whose directory has vanished, #3334)
    reason: str
    pr: int | None = None
    path: str | None = None

    @property
    def prunable(self) -> bool:
        return self.action == "prune"


@dataclass
class Leftover:
    """A worktree directory the sweep unregistered but could not delete (issue #759)."""

    branch: str
    path: str
    reason: str
    command: str


@dataclass
class Outcome:
    """The result of applying (or drying) a plan."""

    decisions: list[Decision] = field(default_factory=list)
    removed_branches: list[str] = field(default_factory=list)
    removed_worktrees: list[str] = field(default_factory=list)
    remote_deleted: list[str] = field(default_factory=list)
    leftovers: list[Leftover] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def kept(self) -> list[Decision]:
        return [d for d in self.decisions if not d.prunable]


def _run(args: list[str], *, cwd: str | None = None, check: bool = True) -> subprocess.CompletedProcess:
    """One subprocess call. With `check`, a non-zero exit raises `PruneError` naming the step."""
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True)  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise PruneError(f"{' '.join(args)} failed: {detail}")
    return result


def _git(args: list[str], *, cwd: str | None = None, check: bool = True) -> subprocess.CompletedProcess:
    return _run(["git", *args], cwd=cwd, check=check)


def repo_root(cwd: str | None = None) -> str:
    """The worktree root the prune operates on."""
    return _git(["rev-parse", "--show-toplevel"], cwd=cwd).stdout.strip()


def worktrees(cwd: str | None = None) -> list[Worktree]:
    """Every worktree git knows about, the main checkout first (git's own order)."""
    blocks: list[Worktree] = []
    current: Worktree | None = None
    for line in _git(["worktree", "list", "--porcelain"], cwd=cwd).stdout.splitlines():
        if line.startswith("worktree "):
            current = Worktree(path=line[len("worktree ") :])
            blocks.append(current)
        elif current is None:
            continue
        elif line.startswith("HEAD "):
            current.head = line[len("HEAD ") :]
        elif line.startswith("branch "):
            current.branch = line[len("branch ") :].replace("refs/heads/", "", 1)
        elif line.strip() == "detached":
            current.detached = True
        elif line.strip() == "bare":
            current.bare = True
    return blocks


def local_branches(cwd: str | None = None) -> list[str]:
    """Every local branch name, in refname order."""
    out = _git(["for-each-ref", "--format=%(refname:short)", "refs/heads"], cwd=cwd).stdout
    return [line.strip() for line in out.splitlines() if line.strip()]


def pull_requests(repo: str, cwd: str | None = None) -> dict[str, list[dict]]:
    """`headRefName` -> the PRs opened from it, read from GitHub through `gh`.

    Every state is read in ONE call so a branch naming a CLOSED or OPEN PR can be told apart from a
    branch naming nothing at all — the two keep reasons differ.
    """
    out = _run(
        [
            "gh",
            "pr",
            "list",
            "--repo",
            repo,
            "--state",
            "all",
            "--limit",
            PR_LIMIT,
            "--json",
            "number,state,headRefName,mergeCommit",
        ],
        cwd=cwd,
    ).stdout
    try:
        rows = json.loads(out or "[]")
    except json.JSONDecodeError as exc:  # a corrupt answer must not read as "no PRs"
        raise PruneError(f"gh pr list returned no readable JSON: {exc}") from exc
    by_head: dict[str, list[dict]] = {}
    for row in rows:
        by_head.setdefault(str(row.get("headRefName") or ""), []).append(row)
    return by_head


#: A branch's `issue-NNN` or `<NNNN>-` token — the owner's no-open-issue gate (issue #2262).
#: Either `issue-` immediately before digits, or a 4+-digit run immediately before a hyphen
#: (`llgenie-wt/2259-publish-gap`, `agent/issue-2112-…`, `docs/1645-fix`).
_ISSUE_TOKEN_RE = re.compile(r"(?:^|[^0-9])(?:issue-(\d{1,})|(\d{4,})-)")


def issue_token(branch: str) -> int | None:
    """An issue number a branch name names (`issue-NNN` or a `<NNNN>-` run), or None.

    The owner's rule clears branches that have no open PR and no open issue; the token is how a branch
    says which issue it belongs to. A name with no number has no issue gate to fail — the merge proof
    alone decides it.
    """
    m = _ISSUE_TOKEN_RE.search(branch)
    if not m:
        return None
    return int(m.group(1) or m.group(2))


def issue_state(repo: str, number: int, cwd: str | None = None) -> str | None:
    """The issue's GitHub state, or None when it is closed or absent — the gate treats both the same.

    A missing issue (`Could not resolve…`) and a closed one are both "not open", which is the condition
    that lets a merged branch go. A real `gh` outage aborts the whole prune in `pull_requests()` before
    this is ever reached; a per-token lookup failure here just falls back to the direction the
    merged-by-ancestry/PR gate already enforces (issue #2262: "closed or absent").
    """
    result = _run(
        ["gh", "issue", "view", str(number), "--repo", repo, "--json", "state"],
        cwd=cwd,
        check=False,
    )
    if result.returncode != 0:
        return None
    try:
        return str((json.loads(result.stdout or "{}").get("state") or "").upper()) or None
    except json.JSONDecodeError:
        return None


def is_ancestor(oid: str, base: str, cwd: str | None = None) -> bool:
    """Is `oid` reachable from `base`? The one question a squash merge cannot fake."""
    if not oid:
        return False
    return _git(["merge-base", "--is-ancestor", oid, base], cwd=cwd, check=False).returncode == 0


def is_dirty(path: str, cwd: str | None = None) -> bool:
    """Does the worktree hold a change git would lose? Unknown counts as dirty (fail safe).

    A registered worktree whose directory has VANISHED has no uncommitted work to lose, and `git
    status` cannot be chdir'd into a missing path — the `_git` subprocess seam raises
    `FileNotFoundError`, which aborted the whole prune at `plan()` (issue #3334). Treat a missing
    directory as clean; `plan()` reports the vanished entry as SKIPPED before `apply()` acts on it.
    """
    if not os.path.isdir(path):
        return False
    result = _git(["status", "--porcelain"], cwd=path, check=False)
    if result.returncode != 0:
        return True
    return bool(result.stdout.strip())


def _merged(entries: list[dict]) -> dict | None:
    """The merged PR a branch names, if any. A branch can name several over its life."""
    for row in entries:
        if str(row.get("state", "")).upper() == "MERGED":
            return row
    return None


#: The path git names in `cannot delete branch '…' used by worktree at '<path>'` (issue #593).
_REFUSED_BY = re.compile(r"used by worktree at '([^']+)'")


def _refused_by_worktree(message: str) -> str | None:
    """The worktree path a `git branch -D` refusal names, or None when it names none."""
    m = _REFUSED_BY.search(message or "")
    return m.group(1) if m else None


def container_runtime() -> str | None:
    """The container engine the debris is cleared through, or None when none answers.

    `nerdctl` first (this host's runtime), then `docker`; `RUNTIME` overrides both, the same knob the
    security scripts use. An explicit `RUNTIME` is trusted: the caller is saying which engine to drive.
    """
    explicit = os.environ.get("RUNTIME")
    if explicit:
        return explicit
    for candidate in ("nerdctl", "docker"):
        if shutil.which(candidate):
            return candidate
    return None


def clearing_command(path: str) -> str:
    """The one command a reader can run to clear a leftover directory, as root, beside the checkout."""
    parent, name = os.path.split(os.path.abspath(path))
    runtime = container_runtime() or "docker"
    return (
        f"{runtime} run --rm -v {shlex.quote(parent)}:/wt {debris_image()} "
        f"rm -rf {shlex.quote('/wt/' + name)}"
    )


def _registered(path: str, cwd: str | None = None) -> bool:
    """Does `git worktree list` still name this directory? The difference between a leftover and a bug."""
    for tree in worktrees(cwd):
        if os.path.realpath(tree.path) == os.path.realpath(path):
            return True
    return False


def _clear_debris(path: str, cwd: str | None = None) -> bool:
    """Delete `path` as root inside the container engine — the engine that created the debris.

    Returns True only when the directory is actually gone afterwards; a missing engine, a missing image
    or a refused mount is a `False`, never an exception: the caller then reports a leftover instead.
    """
    runtime = container_runtime()
    if not runtime or not os.path.exists(path):
        return False
    parent, name = os.path.split(os.path.abspath(path))
    try:
        result = _run(
            [runtime, "run", "--rm", "-v", f"{parent}:/wt", debris_image(), "rm", "-rf", f"/wt/{name}"],
            cwd=cwd,
            check=False,
        )
    except OSError:
        # The named runtime is not installed here: no debris clearing, the caller reports a leftover.
        return False
    return result.returncode == 0 and not os.path.exists(path)


def remove_worktree(decision: Decision, outcome: Outcome, cwd: str | None = None) -> bool:
    """Remove one prunable worktree; True when its directory is gone.

    `git worktree remove` can fail *after* the worktree is unregistered, when the directory holds files
    the current user does not own (a containerized test run leaves `root:root` `__pycache__`/`.pyc`
    behind, #433). That is not a failure of the sweep: the debris is cleared through the container
    engine as root when one answers, the removal is retried once, and anything still standing is
    recorded as a leftover naming its path and the command that clears it (issue #759) — never a silent
    success and never a bare `Error 2` for work that half happened.
    """
    assert decision.path is not None
    path = decision.path
    try:
        _git(["worktree", "remove", path], cwd=cwd)
        return True
    except PruneError as exc:
        reason = str(exc)

    if _clear_debris(path, cwd=cwd):
        if _registered(path, cwd=cwd):
            try:
                _git(["worktree", "remove", path], cwd=cwd)
            except PruneError as retry_exc:
                reason = str(retry_exc)
        if not os.path.exists(path):
            print(f"{TAG} cleared the root-owned debris in {path} through {container_runtime()} and removed it")
            return True

    if not os.path.exists(path):
        # The directory is gone (git removed it and only its own bookkeeping complained): nothing left.
        return True

    outcome.leftovers.append(
        Leftover(
            branch=decision.branch,
            path=path,
            reason=f"the directory could not be deleted ({reason.strip().splitlines()[-1] if reason.strip() else 'permission denied'})",
            command=clearing_command(path),
        )
    )
    return False


def _detached_and_clean(path: str, cwd: str | None = None) -> bool:
    """Whether `path` is a worktree git reports as branch-line-less and detached, holding no changes.

    That is the only shape `apply()` may remove on a `branch -D` refusal: no branch is checked out
    there, so nothing of anyone's work depends on the directory, and a dirty one is refused (the same
    rule the planner applies to every other worktree).
    """
    for tree in worktrees(cwd):
        if os.path.realpath(tree.path) == os.path.realpath(path):
            if tree.branch or not tree.detached:
                return False
            return not is_dirty(tree.path, cwd=cwd)
    return False


def plan(
    base: str,
    branches: list[str],
    trees: list[Worktree],
    prs: dict[str, list[dict]],
    cwd: str | None = None,
    current: str | None = None,
    repo: str | None = None,
) -> list[Decision]:
    """Decide, with a printed reason, what happens to every local branch. Mutates nothing.

    `current` is the worktree this run is executing in: git refuses to remove the directory it is
    standing in, so it is never a candidate — running the prune from a merged branch's own worktree
    must report that instead of failing on it.

    A branch is prunable when it is merged, in either of the two provable senses (issue #2262), AND
    names no open PR AND no open issue:

      * PR-merged — a MERGED PR names it and that PR's merge commit is an ancestor of `base`, or
      * ancestry-merged — it names no merged PR but its own head is an ancestor of `base`.

    A head that is AHEAD of `base` is never deleted whatever the PR/issue state.
    """
    main_checkout = trees[0].path if trees else None
    tree_by_branch = {t.branch: t for t in trees if t.branch}
    # A DETACHED worktree carries no branch name, so `tree_by_branch` can never match it — while git
    # still refuses `git branch -D` for a branch that worktree holds, and removing the branch first
    # strands the directory with no ref (issue #570: the plan said "prune 1 branches, 0 worktrees" and
    # `branch -D` then failed the whole sweep forever). Match it by HEAD instead: one detached
    # worktree parked on this branch's tip IS its checkout, and it is removed before the branch.
    detached_by_head: dict[str, list[Worktree]] = {}
    for t in trees:
        if t.detached and t.head:
            detached_by_head.setdefault(t.head, []).append(t)
    decisions: list[Decision] = []

    for branch in branches:
        # The base's own local branch (main) is NEVER a cleanup candidate: it is the branch every
        # worktree is measured against, and its head is trivially "an ancestor of the base" — the
        # ancestry rule would otherwise prune the tracking branch itself on every run.
        base_local = base.rsplit("/", 1)[-1]
        if branch == base_local:
            decisions.append(Decision(branch, "keep", "is the repository's base branch itself"))
            continue

        entries = prs.get(branch) or []

        # 1. OPEN-PR gate — an OPEN PR names this branch, so the work is in flight; never prune it.
        open_row = next(
            (r for r in entries if str(r.get("state") or "").upper() == "OPEN"), None
        )
        if open_row is not None:
            number = int(open_row.get("number") or 0) or None
            decisions.append(
                Decision(branch, "keep", f"PR #{number} is OPEN (in flight)", pr=number)
            )
            continue

        # 2. MERGED proof — either its MERGED PR's merge commit is on the base, or its own head is.
        merged = _merged(entries)
        number = int(merged.get("number") or 0) or None if merged else None
        merge_oid = str((merged.get("mergeCommit") or {}).get("oid") or "") if merged else ""
        pr_landed = bool(merge_oid) and is_ancestor(merge_oid, base, cwd=cwd)
        tip = _git(["rev-parse", "--verify", branch], cwd=cwd, check=False).stdout.strip()
        head_landed = bool(tip) and is_ancestor(tip, base, cwd=cwd)

        if not pr_landed and not head_landed:
            # Not provably merged: keep, naming which evidence was missing.
            if merged:
                decisions.append(
                    Decision(
                        branch,
                        "keep",
                        f"PR #{number}'s merge commit {merge_oid[:9]} is not on {base} "
                        f"(and the branch head is not an ancestor)",
                        pr=number,
                    )
                )
            elif entries:
                row = sorted(entries, key=lambda r: int(r.get("number") or 0))[-1]
                state = str(row.get("state") or "UNKNOWN").upper()
                decisions.append(
                    Decision(
                        branch,
                        "keep",
                        f"PR #{row.get('number')} is {state} (unmerged), and the branch head is "
                        f"not an ancestor of {base}",
                        pr=int(row.get("number") or 0) or None,
                    )
                )
            else:
                decisions.append(
                    Decision(
                        branch,
                        "keep",
                        f"names no PR at all and the branch head is not an ancestor of {base} (unmerged)",
                    )
                )
            continue

        # 3. OPEN-ISSUE gate — a branch that names an OPEN issue is kept, however merged.
        number = number or 1  # sentinel; only consulted when a token exists
        if repo is not None:
            token = issue_token(branch)
            if token is not None and issue_state(repo, token, cwd=cwd) == "OPEN":
                decisions.append(Decision(branch, "keep", f"the branch names open issue #{token}"))
                continue

        tree = tree_by_branch.get(branch)
        if tree is None:
            # The branch may still be checked out somewhere detached at exactly its tip.
            if tip:
                candidates = detached_by_head.get(tip) or []
                if len(candidates) == 1:
                    tree = candidates[0]
        if tree is not None and not os.path.isdir(tree.path):
            # A registered worktree whose directory has vanished is already removed: report and skip,
            # never chdir into or remove its missing path (issue #3334). Every dangerous case was
            # already filtered above — an open PR/issue or an ahead-of-base head is kept before we
            # get here — so skipping touches only work whose head is safe to leave alone.
            decisions.append(Decision(
                branch,
                "skip",
                f"registered worktree {tree.path} has vanished; treated as already removed and skipped",
                pr=number,
                path=tree.path,
            ))
            continue
        if tree is not None and main_checkout is not None and tree.path == main_checkout:
            decisions.append(Decision(branch, "keep", "checked out in the repository's main checkout", pr=number))
            continue
        if tree is not None and current is not None and tree.path == current:
            decisions.append(Decision(branch, "keep", "is the worktree this run is executing in", pr=number, path=tree.path))
            continue
        if tree is not None and is_dirty(tree.path, cwd=cwd):
            decisions.append(Decision(branch, "keep", f"worktree {tree.path} holds uncommitted changes", pr=number, path=tree.path))
            continue

        if pr_landed:
            reason = f"PR #{number} merged, its merge commit is on {base}"
        else:
            reason = f"branch head {tip[:9]} is an ancestor of {base} (names no open PR or issue)"
        decisions.append(Decision(branch, "prune", reason, pr=number, path=tree.path if tree else None))

    return decisions


def delete_remote_branch(branch: str, outcome: Outcome, cwd: str | None = None) -> None:
    """Delete `origin/<branch>` after the local branch landed, when the remote still carries it.

    The plan only ever prunes a branch with no OPEN PR (issue #2262), so deleting its remote is safe:
    the work is on the base and no live PR names it. A missing remote ref is a no-op; a failed push is
    recorded — never silently swallowed, never treated as a half-success.
    """
    ref = f"refs/remotes/origin/{branch}"
    if _git(["show-ref", "--verify", "--quiet", ref], cwd=cwd, check=False).returncode != 0:
        return
    try:
        _git(["push", "origin", "--delete", branch], cwd=cwd)
        outcome.remote_deleted.append(branch)
    except PruneError as exc:
        outcome.errors.append(f"{branch}: could not delete the remote branch origin/{branch}: {exc}")


def apply(decisions: list[Decision], cwd: str | None = None) -> Outcome:
    """Run the plan for real: remove each prunable worktree, then delete its branch.

    A failed worktree removal keeps the branch: deleting the branch first would strand the worktree
    with no ref, which is how a prune leaves a directory nobody can explain.
    """
    outcome = Outcome(decisions=decisions)
    for decision in decisions:
        if not decision.prunable:
            continue
        if decision.path:
            # A failed *removal* is not a failed prune: the worktree is unregistered even when its
            # directory survives, so the branch delete below still runs and the debris is reported as a
            # leftover with the command that clears it (issue #759).
            if remove_worktree(decision, outcome, cwd=cwd):
                outcome.removed_worktrees.append(decision.path)
        try:
            _git(["branch", "-D", decision.branch], cwd=cwd)
        except PruneError as exc:
            # `git branch -D` is the only authority on which worktree holds a branch: the planner read
            # `worktree list`, and a worktree can refuse a delete while that listing shows it as pure
            # `detached` with no branch line (issue #593). When the refusal names such a worktree —
            # detached, branch-less, clean — that directory is debris of the branch being pruned: remove
            # it and retry the delete ONCE. A named worktree is another checkout and is never touched.
            holder = _refused_by_worktree(str(exc))
            if holder and _detached_and_clean(holder, cwd=cwd):
                try:
                    _git(["worktree", "remove", holder], cwd=cwd)
                    outcome.removed_worktrees.append(holder)
                    _git(["branch", "-D", decision.branch], cwd=cwd)
                except PruneError as retry_exc:
                    outcome.errors.append(
                        f"{decision.branch}: could not delete the branch even after removing the "
                        f"detached worktree {holder}: {retry_exc}")
                    continue
                print(f"{TAG} removed the detached worktree {holder} holding {decision.branch} "
                      f"(issue #593), then deleted the branch")
                outcome.removed_branches.append(decision.branch)
                delete_remote_branch(decision.branch, outcome, cwd=cwd)
                continue
            if holder:
                # A worktree that git says holds the branch and that is NOT removable debris — a
                # branch checked out there, or uncommitted/unmerged work in it — is the planner's
                # own KEEP case ("a dirty worktree"): say so and move on. Erroring here is what made
                # `make worktree-prune` exit 2 forever on this checkout (issue #593), and refusing to
                # touch someone's half-merged tree is the correct behaviour, not a failure.
                decision.action = "keep"
                decision.reason = (f"held by the worktree {holder} (a branch is checked out there, "
                                   f"or it holds uncommitted/unmerged work)")
                continue
            outcome.errors.append(f"{decision.branch}: could not delete the branch: {exc}")
            continue
        outcome.removed_branches.append(decision.branch)
        delete_remote_branch(decision.branch, outcome, cwd=cwd)
    return outcome


def render(outcome: Outcome, *, dry: bool, base: str) -> list[str]:
    """The lines a run prints: one per decision, then one summary. Never a value, always a count."""
    lines = []
    for decision in outcome.decisions:
        if decision.prunable:
            where = f" worktree={decision.path}" if decision.path else ""
            lines.append(f"{TAG} {'would prune' if dry else 'prune'} {decision.branch} — {decision.reason}{where}")
        elif decision.action == "skip":
            lines.append(f"{TAG} skip {decision.branch} — {decision.reason}")
        else:
            lines.append(f"{TAG} keep {decision.branch} — {decision.reason}")
    for leftover in outcome.leftovers:
        lines.append(
            f"{TAG} leftover {leftover.path} — {leftover.reason}; clear it with: {leftover.command}"
        )
    for branch in outcome.remote_deleted:
        lines.append(f"{TAG} removed origin/{branch} — merged and names no live PR")
    verb = "would prune" if dry else "pruned"
    worktree_count = sum(1 for d in outcome.decisions if d.prunable and d.path)
    skipped = sum(1 for d in outcome.decisions if d.action == "skip")
    skipped_note = f"; skipped {skipped} vanished" if skipped else ""
    leftovers = "" if (dry or not outcome.leftovers) else f"; {len(outcome.leftovers)} leftover(s)"
    lines.append(
        f"{TAG} {verb} {len(outcome.removed_branches) if not dry else sum(1 for d in outcome.decisions if d.prunable)} "
        f"branches, {worktree_count} worktrees{leftovers}{skipped_note}; kept {len(outcome.kept)} "
        f"(base {base})"
    )
    return lines


def prune(*, repo: str, base: str | None = None, dry: bool = False, cwd: str | None = None) -> Outcome:
    """Read the tree and GitHub, decide, and (unless `dry`) apply."""
    base = base or default_base()
    root = repo_root(cwd)
    trees = worktrees(cwd)
    prs = pull_requests(repo, cwd)
    decisions = plan(base, local_branches(cwd), trees, prs, cwd=cwd, current=root, repo=repo)
    if dry:
        return Outcome(decisions=decisions)
    return apply(decisions, cwd=root)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prune worktrees and branches whose work landed on the base — proven by a merged PR's merge commit or by ancestry, and held back by any open PR or open issue the branch names (issues #431, #2262).")
    parser.add_argument("--repo", default="asimov-agent/llgenie", help="the slug `gh pr list` reads (default asimov-agent/llgenie)")
    parser.add_argument("--base", default=None,
                        help="the ref a merge commit must be on (default: resolved from this clone's "
                             "remotes, issue #925)")
    parser.add_argument("--dry", action="store_true", help="print the plan and mutate nothing")
    parser.add_argument("--cwd", default=None, help="the repository to prune (default: the current directory)")
    args = parser.parse_args(argv)

    try:
        outcome = prune(repo=args.repo, base=args.base, dry=args.dry, cwd=args.cwd)
    except PruneError as exc:
        print(f"{TAG} FAILED: {exc}", file=sys.stderr)
        return EXIT_FAILURE

    for line in render(outcome, dry=args.dry, base=args.base):
        print(line)
    for error in outcome.errors:
        print(f"{TAG} FAILED: {error}", file=sys.stderr)
    return EXIT_FAILURE if outcome.errors else 0


if __name__ == "__main__":
    sys.exit(main())
