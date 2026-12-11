#!/usr/bin/env python3
"""The lane's derived-artifact owner: one render order, one rebase resolution, one setup (issue #6589).

A lane that adds an `agent-wiki/` note ships red CI unless the derived artifacts are re-rendered, and
every rebase onto main conflicts on those same files. Measured 2026-12-09 on main `7d9942b17`: PR
#6587 rebased with ZERO conflicts yet `make check-wiki-graph` exited 2 ("records 1286 nodes / 1489
edges, the tree has 1287 nodes / 1489 edges") and `make check-wiki-index` exited 2 ("index-stale ...
index-unlisted"). The order is load-bearing: `wiki-index-build` is what adds the graph's last edge,
so a graph written BEFORE the index render is stale by construction (measured — the graph wrote 1491
edges, the index render added one, 1492, and the gate stayed red until the graph was re-written).

This module is the ONE owner of that knowledge, in three verbs:

- `render` runs the canonical order — change index, wiki index, wiki graph, bot-target table — one
  verdict line per stage, stopping at the first failure so a half-rendered tree is never committed.
- `rebase` resolves a conflict ONLY when every conflicted file is in the derived set (base side, then
  re-render); ANY other conflict is named and exited non-zero, never resolved by invention.
- `setup` fetches the upstream main, cuts or attaches the worktree at that tip, and renders in the
  new tree, so a lane never begins stale; an unfetchable upstream is loud, not a stale lane.

Stdlib only plus `scripts/proc.py` (the ONE subprocess policy seam, issue #797).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Callable, Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from proc import ProcError, bounded_env, run_ok  # noqa: E402  the subprocess policy seam (issue #797)

#: The files no human edits and every rebase conflicts on. A conflict confined to this set resolves
#: itself (base side + re-render); anything else is a real conflict a human or agent must resolve.
DERIVED_FILES: frozenset[str] = frozenset({
    "CHANGES.md",
    "agent-wiki/index.md",
    "agent-wiki/log.md",
    "data/wiki-graph.json",
    "data/wiki-graph-baseline.json",
})

#: The exhaustive-resolution loop is bounded so a pathological conflict chain fails loudly
#: instead of spinning (#6592). A real lane converges in a handful of passes.
_MAX_RESOLVE_PASSES: int = 12

#: The canonical render order. The wiki graph comes AFTER the wiki index because the index render is
#: what adds the graph's last edge; reversing them leaves the graph stale by construction (#6589).
RENDER_ORDER: tuple[tuple[str, str], ...] = (
    ("change-index", "changes-index"),
    ("wiki-index", "wiki-index-build"),
    ("wiki-graph", "wiki-graph"),
    ("bot-targets", "bots-targets-index"),
)

#: A runner seam: `(argv, cwd, env) -> CompletedProcess`-shaped object with `.returncode`/`.stdout`.
Runner = Callable[..., object]

#: `git rebase --continue` opens an EDITOR for the commit message when conflicts were resolved, and a
#: non-interactive caller then waits forever (measured 2026-12-09 on PR #6584's lane: the rebase hung
#: until the 300 s wall and left the worktree mid-rebase on a detached HEAD). Suppressing both editors
#: is what makes the resolution finish unattended.
NO_EDITOR: dict[str, str] = {"GIT_EDITOR": "true", "GIT_SEQUENCE_EDITOR": "true"}


def _default_runner(argv: Sequence[str], cwd: str | None = None,
                    env: dict[str, str] | None = None) -> object:
    # `env=` REPLACES the child's environment, so the inherited env must be carried in explicitly
    # (bounded against E2BIG by the seam's own helper, issue #3166).
    return run_ok(list(argv), cwd=cwd, env=None if env is None else {**bounded_env(), **env})


def render(*, runner: Runner = _default_runner, cwd: str | None = None,
           order: tuple[tuple[str, str], ...] = RENDER_ORDER) -> int:
    """Run the canonical derived-render order; one verdict line per stage, stop on the first failure."""
    for stage, target in order:
        res = runner(["make", "-s", target], cwd)
        rc = int(getattr(res, "returncode", 1))
        if rc != 0:
            print(f"[{stage}] FAILED: make {target} rc={rc} — the sequence stops here, "
                  f"a half-rendered tree is never committed")
            return rc
        print(f"[{stage}] rendered: make {target} rc=0")
    return 0


def _conflicted(runner: Runner, cwd: str | None) -> list[str]:
    res = runner(["git", "diff", "--name-only", "--diff-filter=U"], cwd)
    text = str(getattr(res, "stdout", "") or "")
    return [line.strip() for line in text.splitlines() if line.strip()]


def rebase(*, branch: str, base: str = "origin/main", runner: Runner = _default_runner,
           cwd: str | None = None) -> int:
    """Rebase `branch` onto `base`, resolving derived-only conflicts EXHAUSTIVELY (#6592).

    One detected set is not enough: a lane can stop with derived conflicts in several files at
    once, and `git rebase --continue` can surface a further set from the next commit. After
    resolving the detected conflicts the unmerged list is re-read and every remaining DERIVED path
    is resolved, looping until nothing is unmerged. A non-derived unmerged path is the only hard
    failure, and it is named; the failure message carries git's reason, not a bare 'did not finish'.
    """
    res = runner(["git", "rebase", base], cwd)
    if int(getattr(res, "returncode", 1)) == 0:
        print(f"[rebase] clean: {branch} onto {base}")
        return 0

    resolved: list[str] = []
    for _ in range(_MAX_RESOLVE_PASSES):
        conflicts = _conflicted(runner, cwd)
        if not conflicts:
            # Nothing unmerged, but the rebase may still be mid-way: finish it.
            res = runner(["git", "rebase", "--continue"], cwd, NO_EDITOR)
            if int(getattr(res, "returncode", 1)) == 0:
                break
            detail = _stderr_of(res)
            print(f"[rebase] FAILED: `git rebase --continue` did not finish — {detail}")
            return 2

        foreign = sorted(path for path in conflicts if path not in DERIVED_FILES)
        if foreign:
            print("[rebase] REFUSED: these conflicts are not derived artifacts and are never guessed:\n  "
                  + "\n  ".join(foreign))
            print("[rebase] the tree is left as the rebase stopped it; resolve them, then re-run")
            return 2

        for path in conflicts:
            runner(["git", "checkout", "--ours", "--", path], cwd)
            resolved.append(path)
        runner(["git", "add", "--", *conflicts], cwd)
        res = runner(["git", "rebase", "--continue"], cwd, NO_EDITOR)
        if int(getattr(res, "returncode", 1)) == 0:
            break
        # --continue failed: a further conflict set may be waiting; loop re-reads it.
        continue
    else:
        print("[rebase] FAILED: resolution did not converge")
        return 2

    if resolved:
        print("[rebase] resolved derived conflict(s) on the base side: " + ", ".join(resolved))
    rc = render(runner=runner, cwd=cwd)
    print("[rebase] OK" if rc == 0 else f"[rebase] rendered with rc={rc}")
    return rc


def _stderr_of(res: object) -> str:
    """The runner result's stderr (or stdout when the seam only carries stdout), stripped."""
    for attr in ("stderr", "stdout"):
        text = str(getattr(res, attr, "") or "").strip()
        if text:
            return text
    return "no reason given"


def setup(*, branch: str, base: str = "origin/main", root: str, repo: str | None = None,
          runner: Runner = _default_runner, cwd: str | None = None) -> int:
    """Fetch the upstream main, cut or attach the worktree at that tip, and render in the new tree.

    The cut uses the FETCHED remote ref, never the caller's local branch of the same name: a fetch
    moves `refs/remotes/<repo>/<base>` and leaves a stale local `main` behind, and cutting off that
    local branch is exactly the stale-tip lane this verb exists to prevent (issue #6589).
    """
    remote = repo or "origin"
    fetch = runner(["git", "fetch", "--prune", remote, base], cwd)
    if int(getattr(fetch, "returncode", 1)) != 0:
        print(f"[setup] FAILED: cannot fetch `{remote} {base}` — no lane is built off a stale tip")
        return int(getattr(fetch, "returncode", 1))

    # base is already a remote ref ("origin/main") -> use it as given; a bare branch name -> the ref
    # the fetch just moved.
    tip = base if "/" in base else f"{remote}/{base}"

    target = f"{root.rstrip('/')}/{branch}"
    add = runner(["git", "worktree", "add", "-b", branch, target, tip], cwd)
    if int(getattr(add, "returncode", 1)) != 0:
        attach = runner(["git", "worktree", "add", target, branch], cwd)
        if int(getattr(attach, "returncode", 1)) != 0:
            print(f"[setup] FAILED: cannot create or attach the worktree at {target}")
            return 2
        print(f"[setup] attached the existing branch {branch} at {target}")
    else:
        print(f"[setup] cut {branch} off {tip} at {target}")

    rc = render(runner=runner, cwd=target)
    print("[setup] OK" if rc == 0 else f"[setup] rendered with rc={rc}")
    return rc


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    p_render = sub.add_parser("render", help="run the canonical derived-render order")
    p_render.add_argument("--cwd")

    p_rebase = sub.add_parser("rebase", help="rebase a lane, resolving derived-only conflicts")
    p_rebase.add_argument("--branch", required=True)
    p_rebase.add_argument("--base", default="origin/main")
    p_rebase.add_argument("--cwd")

    p_setup = sub.add_parser("setup", help="cut a lane worktree off the fetched upstream tip and render")
    p_setup.add_argument("--branch", required=True)
    p_setup.add_argument("--base", default="origin/main")
    p_setup.add_argument("--root", required=True)
    p_setup.add_argument("--repo")
    p_setup.add_argument("--cwd")

    args = parser.parse_args(argv)
    try:
        if args.command == "render":
            return render(cwd=args.cwd)
        if args.command == "rebase":
            return rebase(branch=args.branch, base=args.base, cwd=args.cwd)
        return setup(branch=args.branch, base=args.base, root=args.root, repo=args.repo, cwd=args.cwd)
    except ProcError as exc:
        print(f"[lane-derived] {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
