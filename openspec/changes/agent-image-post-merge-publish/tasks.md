# Tasks: agent-image-post-merge-publish

- [x] `.github/workflows/publish-agent-image.yml` declares a `push` trigger on `main` with a `paths` filter equal to the agent tag's own inputs.
- [x] The lane publishes the base test image before the agent image, so the agent build never races the ci-images job that publishes it.
- [x] The workflow header states the real trigger surface (merge to main + human dispatch override).
- [x] `scripts/check_ci_discipline.py`'s `AGENT_LANES` rationale names the merge trigger.
- [x] `tests/test_ci_images.py` locks the four spec scenarios (trigger, filter==inputs, unrelated merge, guard precedes publish) with Given/When/Then markers.
- [x] `agent-wiki/2026-12-05-agent-image-post-merge-publish-5915.md` and its `docs/changes.d/` row exist and `make changes-index` regenerates CHANGES.md.
- [x] `make check-workflows`, `make check-ci-discipline`, `make check-wiring`, `make lint`, `make check-docs` all exit 0 at the head.
- [x] `make openspec-validate NAME=agent-image-post-merge-publish` exits 0.
- [x] `make test-unit` is green at the head.
