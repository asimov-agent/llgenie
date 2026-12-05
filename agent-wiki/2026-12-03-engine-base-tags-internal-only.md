# Engine base tags are internal stages, not registry artifacts (#5022)

## What was measured

`scripts/engine_skills.py::render_base_dockerfile` stamped every generated base Dockerfile with
"built once by `make build-engine-base BACKEND=<b>` (CI: engine-base job), cached and published".
Measured on `main` `1ce25e05d` (2026-12-03):

- `grep -rn 'build-engine-base|build_base' .github/workflows` finds **no** CI call - there is no
  engine-base job.
- `scripts/engine_image.py::_combine_base_stage` (lines 453-477) merges the base into the derived
  Dockerfile **inside the same buildx invocation** and rewrites `FROM llgenie/base-<backend>:<hash>`
  to `FROM llgenie-base`, because on the `docker-container` driver a base left by a previous
  invocation is not resolvable by a later `FROM` (RUN 41971301136, job 127060077658).
- `scripts/registry_cache_orphans.py` sweeps the `llgenie/base-<backend>` refs, and the generated
  engine Dockerfiles pin `FROM llgenie/base-<backend>:<hash>` - names the pipeline never publishes.

## The decision

Option B of issue #5022: the base is an **internal build stage**. No CI lane publishes the tag; the
name labels the stage. Publishing it (option A) would be a redundant second buildx invocation for an
image every cell already builds inline.

## What changed

- The renderer's header now says "folded into each cell build as an internal buildx stage by
  `scripts/engine_image.py::_combine_base_stage` (#2891) ... no CI lane publishes it;
  `make build-engine-base BACKEND=<b> PUSH=1` does (#5022)". `make -s generate-engine-params`
  regenerated the four base Dockerfiles and every engine Dockerfile whose base pin moves with the
  base content hash: 28 files, 12 engine ids.
- `mk/engines.mk`, `docs/ARCHITECTURE.md` and `docs/ENGINES.md` stopped claiming CI publishes the base.
- `tests/test_engine_skills.py::test_base_tags_are_internal_stages_not_published_artifacts` and
  `::test_no_ci_lane_publishes_engine_base_tags` guard the header and the absence of a publish lane.
- The vllm cpu cell's published digest moved `ff61d9c3` -> `800322dc` (a base re-pin re-publishes the
  fleet, the #2839 precedent); the pinned digest in the test was updated in the same commit.

## Status

OpenSpec change `engine-base-tags-internal-only` validated; the repinned cells are published by the
lane's own `engine-build-pr-trigger` producers, and `check-engine-pins-published` defers them as
`PINS DEFERRED` in the PR lane (issue #3051).
