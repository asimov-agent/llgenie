# Tasks: engine-build-push-group-per-engine

- [x] Key the `engine-build.yml` publish concurrency group on the engine, keeping `queue: max` and `cancel-in-progress: false` (proven: `make check-workflows` rc=0)
- [x] Evaluate the group expression in `tests/test_ci_concurrency.py` instead of grepping it: different engines differ, one engine matches, a build-only dispatch is keyed by engine and arch (proven: `pytest tests/test_ci_concurrency.py tests/test_engine_build_trigger.py` rc=0, "65 passed")
- [x] Give every spec scenario a `Given`/`When`/`Then` block and a `- **Test:**` line naming a real test (proven: `make openspec-validate NAME=engine-build-push-group-per-engine` rc=0)
- [x] Record the change as a dated note and index it (proven: `make changes-index` rc=0, `make check-docs` rc=0)
- [x] Correct the fan-out comments in `scripts/engine_build_trigger.py` that still describe one global push FIFO, and leave the arithmetic itself untouched for issue #6178 (proven: `make lint` rc=0, `pytest tests/test_engine_build_trigger.py` rc=0)
- [x] Prove, on this tree: `make lint`, `make check-workflows`, `make check-wiring`, `make check-docs`, `make openspec-validate NAME=engine-build-push-group-per-engine`, `make lane-preflight` — all rc=0
