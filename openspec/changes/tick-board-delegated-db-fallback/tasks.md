# Tasks: tick-board-delegated-db-fallback

- [x] 1. Wire the read-only `KANBAN_DB` fallback into `tick_board.sh` section C's `KANBAN_SRC` seam
      when `HERMES_DELEGATED_CHILD_CONTEXT` is set, in the CLI shape sections C/D already consume;
      keep the CLI primary in normal shells and `KANBAN_JSON` highest priority.
- [x] 2. Add discriminating tests in `tests/test_tick_board.py` (delegated+populated DB → nonzero
      counts in C and D; empty DB → zeros; normal shell → CLI source; explicit `KANBAN_JSON` wins).
- [x] 3. Negative control: run the new tests against the pre-fix script (they fail with an all-zero
      board), restore the fix (they pass), and record both counts.
- [x] 4. Run the make gates (`test-unit`, `lint`, `check-docs`, `check-wiring`, `check-workflows`,
      `openspec-validate`) and tick each task only when verified.
- [x] 5. Commit atomically with `Issue:/Fix:/Benefit:/Technical:/AGENTS:` and ticked `Acceptance:`;
      open one ready-for-review PR closing #3421. No merge, no push to main, no worktree prune.
