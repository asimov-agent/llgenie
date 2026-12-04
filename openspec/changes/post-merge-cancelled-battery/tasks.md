# Tasks: post-merge-cancelled-battery

- [x] Measure the supersession on live `main` runs and record it in issue #5886 (proven: `gh api repos/asimov-agent/llgenie/actions/workflows/registry-liveness.yml/runs?branch=main` shows 47310773975 `completed/cancelled` with job `ci-verdict` `completed success`, cancelled at 09:57:46Z one second after successor 47311398526 was created at 09:57:45Z)
- [x] Replace the newest-completed-run seam with `main_runs` (all main runs, newest first) plus a `jobs_failed` read (proven: `pytest tests/test_post_merge_live_check.py -q` rc=0, 15 passed)
- [x] Classify each battery as green / red / pending, walking past superseded runs and naming them (proven: `pytest tests/test_post_merge_live_check.py -q` rc=0, 15 passed)
- [x] A cancelled run with a failed job of its own is still red; only-superseded runs is red, never a silent pass (proven: `pytest tests/test_post_merge_live_check.py -q` rc=0, 15 passed)
- [x] Document the three exit codes on the make target (proven: `make -s post-merge-live-check` rc=3 printing `PENDING` on live main runs 47317423286 / 47317423195)
- [x] Verify the read against the real batteries on `main` (proven: `make -s post-merge-live-check` rc=3 `state=pending` for both batteries, `check-trend-list-matrix green=1`)
