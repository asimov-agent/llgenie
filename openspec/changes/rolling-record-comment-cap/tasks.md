## Tasks

- [x] Read the tracker's comment count before posting the sweep record (`scripts/auto_merge.py`).
- [x] Rotate to an open rolling-record tracker with headroom; file a fresh one when none exists.
- [x] Make a refused record post a `WARN` + log dump, never a `SystemExit`.
- [x] Register the new tracker-body producer in `scripts/issue_body.py::PRODUCERS`.
- [x] Extend the fake `gh` harness with `issue view --json comments`, `issue list`, `issue create`.
- [x] Add tests: cap rotation, fresh-tracker creation, unwritable record exits 0.
- [x] Prove at the live head: `make check-issue-bodies`, `make check-workflows`, the auto-merge test
  module, and `make lane-preflight`.
