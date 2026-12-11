# Change: make the derived-only rebase resolution exhaustive, not one detected set

## Why

`lane_derived.rebase` resolves ONE detected conflict set, then runs `git rebase --continue` once. A lane whose rebase stops with derived conflicts in `agent-wiki/index.md`, `data/wiki-graph-baseline.json` and `data/wiki-graph.json` at once can leave paths still unmerged after that single continue, and the failure message names neither the file nor git's reason. Measured on PR #6499: the rebase left three unmerged DERIVED paths and printed `[rebase] FAILED: `git rebase --continue` did not finish — resolve by hand`.

## What Changes

- The resolution loop is exhaustive: after resolving the detected conflicts, re-read `git diff --name-only --diff-filter=U` and loop until it is empty, resolving every remaining path in `DERIVED_FILES`.
- Exit non-zero only for a path that is NOT derived, naming it.
- The failure message carries `git rebase --continue`'s stderr instead of the bare 'did not finish'.
