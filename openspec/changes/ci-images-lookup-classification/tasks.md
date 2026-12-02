## Tasks

- [x] Classify the manifest lookup in `scripts/ci_images.py` (`manifest_lookup`, `_lookup_once`)
- [x] Retry an inconclusive lookup with the pull knobs (`CI_IMAGE_PULL_ATTEMPTS`, `CI_IMAGE_PULL_BACKOFF`)
- [x] Make `pull()` and `ensure()` report `UNREACHABLE` when the lookup never answers
- [x] Cover the three lookup shapes with hermetic tests in `tests/test_ci_images.py`
- [x] Verify the gates at the head: `make lint`, `make check-workflows`, `make openspec-validate`, `make check-docs`, `make lane-preflight`, and the `tests/test_ci_images.py` battery
- [x] Declare the new `ci_images -> engine_image` edge in `scripts/package-layers.json` so `make check-package-layers`, a step of `make ci-unit`, stays green (issue #795)
