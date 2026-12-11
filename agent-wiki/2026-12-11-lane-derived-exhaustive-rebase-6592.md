# The derived-only rebase resolution is exhaustive, not one detected set (issue #6592)

## Verified against the spec

`openspec/changes/lane-derived-exhaustive-rebase` — capability `lane-derived-exhaustive-rebase`. The
rebase resolution is exhaustive: after resolving the detected conflict set it re-reads
`git diff --name-only --diff-filter=U` and keeps resolving every remaining path in `DERIVED_FILES`
until that list is empty; a path that is NOT derived is named and exited non-zero, never guessed.

## The root cause, not the symptom

`lane_derived.rebase` resolved ONE detected conflict set, then ran `git rebase --continue` once. Measured
on PR #6499: the rebase left three unmerged DERIVED paths and printed `[rebase] FAILED: git rebase
--continue did not finish — resolve by hand`, naming neither the file nor git's reason.

## What changed

- `scripts/lane_derived.py` — the resolution loop is exhaustive; exit non-zero only for a non-derived
  unmerged path, naming it; the failure message carries `git rebase --continue`'s stderr.
- `tests/test_lane_derived.py` — drives a rebase stopping with several derived unmerged paths and asserts
  the loop resolves them and completes.

See the wiki contract in [SCHEMA.md](agent-wiki/SCHEMA.md) for the page types this record follows.
