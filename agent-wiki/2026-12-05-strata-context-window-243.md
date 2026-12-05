# Strata's model map now carries each family's context window (issue #243, PR #5907)

## What was verified against the spec (`openspec/changes/strata-context-window/`)

- **The window is derived from the pin, not remembered.** `scripts/strata_models.py` gained
  `trained_window(mod, src)` and `context_ladder(mod)`. The trained length is read from the pinned
  `setup.py` itself — a `TRAINED_CONTEXT`-style constant if the pin has one, otherwise the `trained`
  default of `derived_factor`/`resolve_rope`, the functions that decide when a context needs rope
  scaling. At the current pin `0a80d5e5ed2f3c7602efb9d697be71a6321abf62` that yields 262,144, and
  `CONTEXTS` becomes `context_options`. A pin that names no trained length exits loudly naming the
  file it read; there is no llgenie literal to fall back on
  (`tests/test_strata_context_window.py::test_a_source_with_no_named_window_is_refused`).
- **`extract()` writes it for every family.** Each family entry now ends with `"context": <trained
  window>` and `"context_options": <ladder>`; a family whose own table names a window keeps its own
  (`test_the_window_comes_from_the_source_not_from_a_literal`). The key order is fixed in the
  generation code because `check` compares TEXT — `tests/test_strata_missing_hf.py` pins the order.
- **The hermetic check refuses a lost window.** `family_window_problems()` is added to the
  `family_shape_problems()` call in `_verify_against`, so a hand-edited or stale map is red with the
  family named, not silently older (`test_the_shape_rule_requires_a_positive_window`,
  `test_sync_writes_the_window_and_check_accepts_it`). No new CI job: `make check-strata-models` is
  already a `ci-unit` step (`scripts/ci_unit.py`).
- **A consumer can ask without the Hub.** `scripts/model_engine_pick.py::strata_context(family)`
  returns the trained window straight from the committed map and raises on a family with no window
  rather than defaulting (`test_a_consumer_reads_the_window_from_the_map_alone`).

## Key decisions

- The window lives per family, with a per-family override honoured. `data/strata_models.json` gains
  no new top-level key, so every existing reader of the map is unaffected.
- `context_options` is the whole ladder the source offers, in the source's own order; the check
  verifies its shape, not its contents, because the contents are the pin's business.
- The check requires `context` inside `context_options` for the committed map, i.e. the trained
  window must be one of the sizes the engine can actually serve.

## Current status

Implementation, tests and the regenerated map are on `feat/strata-context-window`; the full unit
battery and `lane-preflight` were run before the push. Deriving the *served* context from hardware
and KV budget (issue #245) and writing the cross-engine context policy (issue #244) are separate
issues and were not attempted here.
