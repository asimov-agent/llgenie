# cell-build-routes-use-base-seam

## Why

Issue #5049 (deferred half of #5022, landed by PR #5048): every generated cell Dockerfile carries
`FROM llgenie/base-<backend>:<content-hash>`, a tag no lane publishes. `scripts/engine_image.py`
rewrites that line into the internal stage `FROM llgenie-base` through `_combine_base_stage`
(`scripts/engine_image.py:453-477`) before buildx ever sees it, so the tag is a readable pin, not a
registry dependency. That safety rests entirely on the seam: RUN 41971301136 / job 127060077658 is the
measured failure that happens when a `FROM llgenie/base-cpu:<sha>` reaches the builder unrewritten and
falls through to docker.io with `insufficient_scope`.

Nothing today proves that no cell build route can reach buildx with the unrewritten line. `build()` has
three ways to produce the text handed to the context dir (verification path, publish path, and a cell
that does not `FROM` the base at all), and `build_base()` copies a Dockerfile straight into a context.
A future route that writes the committed file into a context without the seam would build from an image
that does not exist in the registry.

## What changes

- `scripts/engine_image.py` gains one guard, `_no_unpublished_base_ref(text, route)`, that raises
  `SystemExit` when the Dockerfile text about to be written into a build context still contains an
  unqualified `FROM llgenie/base-` line (a registry-qualified `FROM <host>/.../llgenie/base-...` is a
  published reference and is allowed). The guard is applied at every context write in the module: the
  cell route in `build()` and the base route in `build_base()`.
- The module names the routes the guard covers in a `CELL_BUILD_ROUTES` tuple so the coverage is
  inspectable rather than implied.
- `tests/test_engine_image_base_seam.py` proves, hermetically (no container, no network): every
  committed cell Dockerfile that references the base tag, run through `_combine_base_stage`, yields text
  with no unqualified `FROM llgenie/base-`; the raw committed text DOES contain it (so the guard has
  something to catch); the guard raises on raw text and accepts the combined text; and every name in
  `CELL_BUILD_ROUTES` is a real function in the module.

## Out of scope

- Publishing the internal base tags to GHCR. That decision is #5022/PR #5048: the base is an internal
  buildx stage and stays unpublished.
- Reworking `_combine_base_stage` itself; its shape is unchanged, only guarded.
