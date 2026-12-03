# Cell build routes use the base seam (issue #5049)

## What was verified

Issue #5049 is the deferred half of the #5022 decision (landed by PR #5048): the base tag written into
every committed cell Dockerfile, `llgenie/base-<backend>:<content-hash>`, is internal and never
published. The safety of that decision rests on `_combine_base_stage` rewriting the line before the
builder sees it, and nothing proved no other route could skip the seam.

This change makes the seam provable:

- `scripts/engine_image.py` defines `UNPUBLISHED_BASE_REF` (`^FROM llgenie/base-`), the
  `CELL_BUILD_ROUTES` tuple naming every route that can put a Dockerfile into a build context
  (`build_base`, `build`, `collect`), and `_no_unpublished_base_ref(text, route)`, which raises
  `SystemExit` naming the route, the line number and issue #5049 when a text still carries the internal
  tag. A registry-qualified `FROM <host>/.../llgenie/base-<backend>:<tag>` is a published image and is
  allowed.
- The guard runs at both context writes: `build_base` (which now writes the guarded text instead of
  `shutil.copy2`) and `build` (the cell route; `collect` delegates to it).

## Key decisions

- The pin stays in the committed Dockerfile for readability; the guard is a runtime assertion at the
  seam, not a rewrite of the rendered files.
- Coverage is named, not implied: `CELL_BUILD_ROUTES` is inspectable, and a test asserts every name is a
  real function and that each route's own source calls the guard.

## Status

Hermetic tests only (no container, no network): 8 tests in `tests/test_engine_image_base_seam.py` cover
the raw pin, the seam output, the refusal message, the allowed registry-qualified form, the base route,
and the wiring. The internal-only publishing decision itself is unchanged.
