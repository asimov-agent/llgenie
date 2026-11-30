# Tasks: stale-behind-readout-3316

- [x] 1. `scripts/rebase_bot_sweep.py`: full pre-decision read-only scan emitting one
      `deferred=stale-behind` line per qualifying PR with read-time fields and named owner/event;
      fork sha fallback; suppression for live claims, landing tasks, fresh heads and live runs;
      no coupling to the rebase decision.
- [x] 2. `scripts/rebase_sweep_record.py` and `.github/workflows/rebase-bot.yml`: copy the lines
      verbatim into the sweep artifact and report `stale-behind=N` on the fixed first line.
- [x] 3. Regression tests: read-time fields and next owner/event; all four negative controls;
      two-PR early-pick case; fork sha fallback; artifact persistence of owner/event.
- [x] 4. Re-measure the ten PRs from issue #3316 at read time against freshly fetched canonical
      main, with #3300's audit-time exclusion shown and explained; run a live read-only sweep
      proving zero pushes by this lane.
- [x] 5. Dated `agent-wiki/` note, `docs/changes.d/` index row, and gates: 103 targeted tests,
      `make check-workflows`, `make check-docs`, `make check-package-layers`,
      `make check-pr-commit-checkboxes`, `make check-pr-openspec-change`.
