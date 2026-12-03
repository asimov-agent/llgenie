# engine-base-tags-internal-only

## Why

Issue #5022: the four shared base images are named like registry artifacts but are never consumed as
one. `scripts/engine_skills.py::base_tag` names `llgenie/base-<backend>:<sha256 of rendered Dockerfile>`,
`scripts/registry_cache_orphans.py` sweeps exactly those refs, and the generated base Dockerfiles say the
toolchain is "built once by `make build-engine-base BACKEND=<b>` (CI: engine-base job), cached and
published". None of that is true today. Measured on `main` `1ce25e05d` (2026-12-03):
`grep -rn 'build-engine-base|build_base' .github/workflows` finds no CI call - the engine lanes call
`make build-engine` / `engine_image.py build`, which folds the base into the SAME buildx invocation as an
internal stage (`scripts/engine_image.py::_combine_base_stage`), and `build_base` is reachable only from a
human who runs `make build-engine-base` explicitly. So the registry carries only pre-2026-11-01 base tags
while the sweep enumerates hashes that were never published: `make check-engine-pins-published` cannot
resolve the names it is handed, and a reader of the generated Dockerfile is told a fact the pipeline does
not honour.

## What changes

Decide the seam as **internal-only** (issue #5022, option B) and make every artifact say so:

- `scripts/engine_skills.py::render_base_dockerfile` emits a header that names the base as an internal
  buildx stage folded into each cell build by `_combine_base_stage` (#2891), not a published tag; the four
  committed `containers/engines/base/Dockerfile.<backend>` files are regenerated to match (the existing
  renderer/committed-file equality test guards the sync).
- `mk/engines.mk`'s `build-engine-base` help text states that `PUSH=1` is the manual publish act and that
  no CI lane calls the target.
- A unit guard scans `.github/workflows/*.yml` for `build-engine-base` and fails if a lane ever calls it,
  so the decision cannot silently drift back to "the engine lane publishes base tags".
- `docs/ARCHITECTURE.md` records the decision in the engine-build paragraph.

No CI lane is changed, and nothing is published: the change is the truthfulness of the seam's own naming.

## Out of scope

- Publishing the four base tags in the engine lane (issue #5022 option A) - the base is folded into the
  same buildx invocation, so a standalone published tag is redundant and GHCR clutter; if the owner wants
  it anyway, it needs its own issue and lane step.
- Retiring the pre-2026-11-01 base tags that are already in GHCR - the orphan sweep (#2914) already
  enumerates them; deleting registry refs is an owner action.
- `containers/base-pins.json` / `scripts/base_ref.py` (PR #5013) - the digest-pin lane is separate.
