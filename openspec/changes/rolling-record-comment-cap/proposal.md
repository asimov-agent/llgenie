## Why

`make auto-merge-recheck` posts its own sweep record as a comment on the rolling tracker issue
(#2652). That tracker is a permanent record, so it fills up: measured on `origin/main`
`c800cc458`, #2652 carries **2500 comments**, and GitHub refuses further ones —
`GraphQL: Commenting is disabled on issues with more than 2500 comments (addComment)`.
`scripts/auto_merge.py::_gh` turns any non-zero `gh` exit into `SystemExit`, so a record that
cannot be written reddens the whole lane: run 47732804135 on `main` ended
`make: *** [mk/bots.mk:379: auto-merge-recheck] Error 1` / `##[error]Process completed with exit code 2`
while every PR it evaluated was deferred correctly. A lane that exists to land green PRs is
reporting a failure because its diary is full.

## What Changes

- **ADDED**: the sweep picks a tracker with comment headroom. Before posting it reads the seed
  tracker's comment count; at the cap it searches the open trackers of the same title for one with
  headroom, and if none exists it files a fresh tracker issue (rendered through
  `scripts/issue_body.py::render`) and posts there.
- **ADDED**: writing the record is never fatal. If the comment cannot be posted for any reason, the
  sweep prints the record to the run log with a `WARN` line and exits 0 — the deferral decisions are
  still made and still reported.
- **UNCHANGED**: the merge decision itself (green, CLEAN, head-matched, not `do-not-merge`). A record
  is a record, not a gate.

## Impact

- `scripts/auto_merge.py` (record posting, tracker selection)
- `scripts/issue_body.py` (the new producer is registered in `PRODUCERS`)
- `tests/test_auto_merge.py` (fake `gh` gains `issue view --json comments`, `issue list`, `issue create`)
- `.github/workflows/auto-merge.yml` (unchanged invocation; `RECORD=2652` stays the seed)
- Releases the recurring red on `main`'s auto-merge lane.
