# Probe blips are inconclusive, never a publish gap (#5015)

**Issue:** #5015 · **Follows:** #5014 (probe classification), #5017/#5018 (CI pull retry and lookup classification) · **OpenSpec:** `probe-blip-classification`

## What was wrong
Three engine-image probe sites read a registry transport blip as "this tag is not
published":

- `scripts/engine_build_trigger.py::_published()` called `engine_image._digest_http`
  once. A dead probe returned an empty digest, the cell was treated as unpublished, and
  the gate dispatched a producer run for a tag it could not see (issue #2892's
  published-skip contract inverted).
- `scripts/engine_alias_move.py` used `_digest_http` as its default verification probe.
  A PUT accepted by the registry followed by an unanswered probe printed
  `FAIL ... post-move digest is ... not the committed ...`.
- `scripts/install_engine_launchers.py::wait_published()` polled `_digest_http`, so a
  transport failure during the wait ended up in the `NOT FOUND` verdict path (issue #893).

## Key decisions
- `engine_image.probe_digest` is the single authority: it retries
  `ENGINE_PROBE_ATTEMPTS` (default 3) times with `ENGINE_PROBE_BACKOFF` (default 2.0 s,
  `sleep(backoff * attempt)`) — the patience-parse convention from #2973/#5014.
- `_published()` is tri-state: `True` (published), `False` (registry answered, tag
  absent), `None` (registry never answered). `None` dispatches nothing and prints
  `INCONCLUSIVE`; a summary line reports `N published, M inconclusive probes`.
- Alias-move verification reports `INCONCLUSIVE` for both the variant tag and the
  canonical `:latest` (issue #3080 ownership) when the probe never answered — an
  unverified move is not a digest mismatch.
- `wait_published` keeps failing, but names the cause as `UNREACHABLE ... not a publish
  gap`, so a reader never touches a pin because of a network blip.

## Verified
`pytest tests/test_engine_build_trigger.py tests/test_engine_alias_move.py
tests/test_ci_publish_order.py` — 84 passed, including the four new tests: a blip
retried to a verdict, an inconclusive probe dispatching zero runs, an inconclusive
alias move, an inconclusive canonical `:latest` probe, and the `UNREACHABLE` launcher
verdict.

## Status
Landed on `fix/probe-blip-classification`; the gate battery (`lint`,
`check-workflows`, `openspec-validate`, `check-docs`, `lane-preflight`, `test-unit`)
runs before the PR merges.
