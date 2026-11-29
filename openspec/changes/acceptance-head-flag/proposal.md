# Change: re-tick a stale acceptance proof when its command still passes

## Why

`scope` stays red with `tick-stale-head-unflagged` when a ticked `(proven: <command> rc=<n> <sha>)` names a commit that is neither the head nor an ancestor of it (issue #3357). Issue #1015 forbids rebasing a pull request that is not conflicting, and a rebase would mint a new head and stale the marker again. The gate already accepts the current head or an ancestor (issue #3108). Nothing rewrites a stale sha onto the head the same command was just re-run against.

## What Changes

- `scripts/acceptance_head_flag.py` classifies each proven sha as current, ancestor, stale, or none.
- A stale command marker is rewritten to the given head only when that command exits with the recorded rc. A failing command is left unchanged. A marker that cites a run id is left unchanged.
- The default is a dry run. `--apply` rewrites the body file. The script does not commit, push, merge, or edit a pull request.
- `make acceptance-head-flag-install` copies the script onto the host script paths.
