# Tasks: agent-image-landing-gate

- [x] Read the lane's trigger and the tag's inputs, and derive the wiring set from `scripts/ci_images.py` (proven: `pytest tests/test_post_merge_live_check.py` rc=0, 26 passed)
- [x] Add `lane_verdict` (green/red/pending) to `scripts/post_merge_live_check.py` and print it in the landing record (proven: `make -s post-merge-live-check` rc=1 naming `lane publish-agent-image.yml run=46387492045 conclusion=success state=red head=483b38d29742 wiring=fadb7c4f23e9`)
- [x] Lock the workflow `paths` filter against the derived wiring set in a test (proven: `pytest tests/test_post_merge_live_check.py` rc=0, 26 passed)
- [x] Cover the five spec scenarios with hermetic tests in `tests/test_post_merge_live_check.py` (proven: `pytest tests/test_post_merge_live_check.py` rc=0, 26 passed)
- [x] Record the landing in `agent-wiki/` and index it in `docs/changes.d/` (proven: `make -s check-docs` rc=0)
- [x] Prove the change with the hermetic gates before pushing: `make lint` rc=0, `make check-docs` rc=0, `make check-wiring` rc=0, `make check-proc-gate` rc=0, `make check-package-layers` rc=0, `make openspec-validate NAME=agent-image-landing-gate` rc=0, `make openspec-tasks-check` rc=0
