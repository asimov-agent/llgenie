# Tasks: battery-concurrency-policy

- [x] Key each live battery's concurrency group to the head it measures (`github.sha` on push, `github.run_id` on schedule), with the policy written in the comment above the block.
- [x] Add `check_battery_concurrency` to `scripts/check_workflows.py`, derived from `scripts/post_merge_live_check.py::BATTERIES`, and wire it into `findings()` and the OK render line.
- [x] Cover the validator rule in a test: green on the committed tree, red on a battery whose group is a bare literal.
- [x] Report the cited run's `head_sha` in `scripts/post_merge_live_check.py` and exit 1 when it is not the current `main` tip.
- [x] Cover the head mismatch in `tests/test_post_merge_live_check.py`.
- [x] Write the docs trio (`agent-wiki/` note, `docs/changes.d/` row, `make changes-index`) and pass `make check-docs`.
- [x] Measure the pre-push proofs: `make -s check-workflows`, `make -s lane-preflight`, the two test modules, and a live `make -s post-merge-live-check`.
- [x] Make the verdict tests hermetic: patch `main_tip` in the two tests that call `main([])` outside the `_runs` helper, and add `test_no_live_seam_is_left_unpatched_in_the_live_check_tests` as the guard (proven: `pytest tests/test_workflows_valid.py tests/test_post_merge_live_check.py -q` 71 passed rc=0 in `llgenie/test:latest`, the CI image, which has no `gh`).
