## Why

An engine bump that moves a wheel fetched from a GitHub release URL leaves the old URL in
`containers/engines/pin_exceptions.json`, so the lane's own unit run fails 'undeclared unpinned
lines' (issue #6544, measured on PR #6497).

## What Changes

- `scripts/engine_pins.py::declare_release_url_wheels` rewrites the stale record to the new URL
  (owner and reason preserved) or writes a standard record when none exists.
- `scripts/engine_bump.py::bump` calls it after the final generation, so the declaration lands in
  the same commit as the params.

## Impact

Affected spec: `engine-bump`. Affected code: the two scripts, `scripts/package-layers.json` (one
allowed edge).
