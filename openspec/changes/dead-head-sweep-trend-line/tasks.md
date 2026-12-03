# Tasks: dead-head-sweep-trend-line

- [x] `sweep_dead_heads` returns the roster plus the queued count read before the cancels.
- [x] The after-count is a fresh `queued_dispatch_rows` read after the cancels, not arithmetic.
- [x] `render_sweep` prints `<before> queued -> <after> queued` in its verdict line.
- [x] Tests assert both numbers in the line, including the `already-concluded` phantom-row case
  (`pytest tests/test_check_zero_job_pending.py` rc=0, 29 passed).
- [x] `docs/BOTS.md` documents the before/after pair in the zero-job-pending entry.
- [x] Pre-push proofs measured on this tree: `make lint` rc=0, `make check-docs` rc=0,
  `pytest tests/test_check_zero_job_pending.py` rc=0 (29 passed),
  `make openspec-validate NAME=dead-head-sweep-trend-line` rc=0.
