# Tasks: cross-branch dead-head sweep

- [x] Measure the residue on the live board: 98 queued engine-build dispatches, 72 of them parked on
      superseded heads of other open PRs (`453f9edbc4` x22, `7a9f9399f8` x19, `e8676e4f27` x18,
      `c45b707ff7` x12, `8de22dc66d` x1) against 26 on live heads (`c6ab46b688ce` x14, `1586f700173b` x12),
      0 orphan — measured 2026-12-03 from the workflow-runs API
- [x] `scripts/check_zero_job_pending.py`: `open_pr_head_shas(repo)` reads every OPEN PR's live head
      (`gh pr list --json headRefName,headRefOid`)
- [x] `scripts/check_zero_job_pending.py`: `queued_dispatch_rows` + `dead_head_rows` (pure predicate) +
      `sweep_dead_heads` + `render_sweep`, cancelling through `cancel_stranded`'s jobs re-read
- [x] `scripts/check_zero_job_pending.py`: `--sweep-dead-heads` / `--sweep-workflow` flags wired into
      `main`, sweep failures exiting 3
- [x] `mk/bots.mk`: `SWEEP=1` knob on `check-zero-job-pending`
- [x] `.github/workflows/zero-job-pending.yml`: the lane invokes the sweep (`SWEEP=1`) and its header
      comment states which residue the sweep reaches
- [x] `tests/test_check_zero_job_pending.py`: 6 tests — pure predicate, cancelled dead head while the
      live head holds the group, live head never swept, jobs-instantiated dead head skipped, benign
      "already completed" not a failure, real cancel failure exits 3, sweep off without the knob
- [x] `docs/BOTS.md`, `docs/changes.d/2026-12-03-cross-branch-dead-head-sweep.md`,
      `agent-wiki/2026-12-03-cross-branch-dead-head-sweep.md` document the sweep, citing issue #5055
      and the PR
- [x] Pre-push proofs, replayable at the head: `make lint` rc=0, `make check-wiring` rc=0,
      `make openspec-validate NAME=cross-branch-dead-head-sweep` rc=0, `make check-docs` rc=0,
      `make check-workflows` rc=0, `pytest tests/test_check_zero_job_pending.py` 27 passed rc=0,
      `make lane-preflight` rc=0
