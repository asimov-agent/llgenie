## Why

The weekly `engine-bump — bumps pinned engines to their newest upstream release and opens the PR`
run 45242135444 (job `bump-strata`, head `19f22f6daf41`) failed in step
`make engine-bump (pin + derive + apply + regen)` with the logged error line

```
FileNotFoundError: [Errno 2] No such file or directory: '/tmp/tmp874qra4g/strata/setup.py'
```

from `scripts/strata_models.py::load_setup` → `extract` → `main`. Strata moved its model map from the
checkout root to `terminal/setup.py` from tag v0.2.16 onward, while `load_setup()` hard-codes
`src / "setup.py"` and `vendor()` copies from that same root path. `engine_bump.py` pins FIRST and
only then runs `sync-strata-models` against the NEW pin, so every strata bump since that upstream
move dies before a PR can be opened. The committed pin is older (v0.2.15), so `main` stays green and
only the scheduled lane reddens.

## What Changes

- `scripts/strata_models.py` gains one source-of-truth resolver for the Strata model map: the root
  `setup.py` when present, otherwise `terminal/setup.py`; a tree with neither is a named error.
- `load_setup()` puts the DIRECTORY HOLDING the file it read on `sys.path` (so `terminal/`-relative
  sibling imports resolve), and `vendor()` copies the file it actually read, discovers the import
  surface from that same directory, and records its checkout-relative path in the vendor manifest.
- Provenance in the generated map stays the canonical `setup.py` path so the hermetic #519 `check`
  compares identical text whether it reads the live tree or the flattened vendor tree.
- A negative-control test builds a tree whose map is at `terminal/setup.py` (with a sibling package
  import) and asserts extraction, vendoring and hermetic check all work; it fails on the pre-fix
  tree with the logged `FileNotFoundError` and passes after the fix.

## Impact

- Affected specs: `strata-model-map` (the map source is resolved, not assumed at the checkout root)
- Affected code: `scripts/strata_models.py`, `tests/test_strata_terminal_setup.py` (new)
- Affected lanes: the weekly `engine-bump` strata leg (failing job id `137929500185`); `make
  sync-strata-models`, `make check-strata-models`, `make check-strata-models-live`
