# Rebase at worktree start — the first-edit pre-flight (fleet rule, #1891)

The canonical rule is the #1891 bullet in `agents/standing-rules.md` — this file is the operative
pointer for this lane. It complements line 28 (branch NEW work from the just-fetched sha): the
fetch+rebase here is MANDATORY when RESUMING or UPDATING any existing worktree/branch too.

**The pre-flight, every task, no exceptions.** Before the first edit of ANY task — starting a new
issue/PR OR updating an existing one — `git fetch` the canonical upstream `main`
(`asimov-agent/llgenie`, never a fork named `origin`), then `git rebase origin/main` the worktree's
branch (resolving conflicts) onto the just-fetched sha. When this lane picks up a PR to rebase, or
resumes a sweep, the base must be the freshly-fetched `main` tip — a paused branch otherwise brings
stale-base drift here (the #1878→#1877 shape).

**Constraints, all load-bearing:**
- Never rebase or force-push a **MERGED** branch — its ref on `main` is read-only (#1696).
- A main-based pull request that is behind is rebased and pushed even when a check run is in
  progress at the old head (owner 2026-11-29). The push may cancel that run; that cost is accepted.
  The next sweep pushes again when the head still does not contain the sha fetched in that sweep.
  Do not cancel a run by hand to clear a queue.
- Never disturb a **shared** worktree owned by the progressive sweep — use a fresh worktree.
- The rebase is on **your own branch only**, force-pushed/pushed with
  plain `--force-with-lease` after a fresh fetch (#1960: a rebased head does NOT contain the old remote tip, so the stricter includes-guarded lease would rightly refuse it), preserving commit authors (#840),
  never opening a second vehicle (#824). A branch another lane repaired is read-only.
