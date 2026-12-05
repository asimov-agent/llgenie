# Tasks

- [x] OpenSpec change `engine-base-tags-internal-only` written (proposal + `specs/engine-base-tags-internal-only/spec.md` + tasks); `make openspec-validate NAME=engine-base-tags-internal-only` exits 0.
- [x] `scripts/engine_skills.py::render_base_dockerfile` emits a header that names the internal buildx stage folded by `_combine_base_stage` (#2891) and drops the "CI: engine-base job, cached and published" claim.
- [x] `make -s generate-engine-params` regenerates the four `containers/engines/base/Dockerfile.<backend>` files and every engine Dockerfile whose `FROM llgenie/base-<backend>:<hash>` pin moves with the base content hash (28 files, 12 engine ids).
- [x] `mk/engines.mk` help line for `build-engine-base` states internal-only + manual `PUSH=1`.
- [x] `docs/ARCHITECTURE.md` (engine-image step) and `docs/ENGINES.md` (target list) record the internal-only decision instead of "CI publishes it".
- [x] `tests/test_engine_skills.py::test_base_tags_are_internal_stages_not_published_artifacts` and `::test_no_ci_lane_publishes_engine_base_tags` prove the header truth and the no-publish guard.
- [x] Pre-push proofs ticked at head: `pytest tests/test_engine_skills.py -q` green, `make -s lint` rc=0, `make -s check-docs` rc=0, `make -s check-wiring` rc=0, `ENGINE_PINS_PR_PENDING=1 make -s check-engine-pins-published` rc=0 (`PINS DEFERRED 22 repinned ref(s)` - the lane's own producer publishes them; on main the same finding is a failure, issue #3051), `make lane-preflight` prints `preflight: OK`.
