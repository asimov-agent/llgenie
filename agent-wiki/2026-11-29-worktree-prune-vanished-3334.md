# worktree-prune-vanished — 2026-11-29

## What changed

- `scripts/worktree_prune.py`: a worktree still registered in `git worktree list` whose directory has
  VANISHED is no longer an error. `plan()` emits a new `"skip"` decision naming the path before it
  calls `is_dirty()` or `apply()`; `Decision.action` gains `"skip"`; `render()` prints one
  `skip <branch> — registered worktree <path> has vanished; treated as already removed and skipped`
  line and a `skipped N vanished` summary count.
- `is_dirty()` returns clean when the path is not a directory. `subprocess.run(cwd=<gone>)` was the
  raise site; a directory that no longer exists cannot hold uncommitted work, so there is nothing to
  protect there.
- `tests/test_worktree_prune.py`: new sabotage test
  `test_a_vanished_worktree_path_is_reported_as_skipped_and_exits_zero` registers a worktree, removes
  its directory by hand, and asserts exit 0 + a named skip + no branch deletion.
  `test_a_branch_ahead_of_main_is_never_pruned` now carries a real ahead-of-main worktree so the
  protection is measured on a tree, not only on a branch ref.

## Why

`make worktree-prune CONFIRM=1` aborted at `Makefile:387` with
`FileNotFoundError: [Errno 2] No such file or directory: '<worktree path>'` on two consecutive
orchestrator passes (2026-11-29). The prune chdir'd `git status` into a registered worktree whose
directory had already vanished, before the conservative keep-rules ran. It deleted nothing, but it
blocked the only owner-authorized cleanup path and left the stale-worktree count unmanaged (#3334).

## Decisions

- **A vanished registered directory is already removed, not dirty and not prunable.** Reporting it as
  a skip keeps the sweep's exit code meaningful ("every planned action happened or was named") and
  leaves the branch alone — the #794/#791 boundary stays intact.
- **Skip is emitted in `plan()`, not as a side effect in `apply()`.** `plan()` is where the OPEN PR,
  OPEN issue and head-ahead gates run; a skip produced after those filters can never silently remove
  work that is in flight or unmerged.
- **No change to the CONFIRM gate.** `scripts/worktree_prune_guard.py` is untouched; only the owner's
  explicit `CONFIRM=1` sweep can reach the prune, as before.
- **Negative control before trust.** The sabotage test fails on the unfixed tree with the exact
  `FileNotFoundError` traceback (rc=1) and passes at the fix; the suite is 32/32 green.

## Gates

- `pytest tests/test_worktree_prune.py -q` (Docker `llgenie/test:latest`) — 32 passed, rc=0.
- `make check-docs`, `make check-wiring` — rc=0 after this note and its `docs/changes.d` row landed.
- `check-pr-acceptance`, `check-pr-hygiene acceptance-form/commit-checkboxes`, `check-pr-closing`,
  `check-pr-authors` — rc=0.

## Related

- Issue [#3334](https://github.com/asimov-agent/llgenie/issues/3334) · #2262 (owner-mandated sweep) ·
  #794 / #791 (ahead-of-main is never deleted) · #759 (the inverse shape: unregistered, directory
  survives) · #1123 (change -> note -> fragment loop).
