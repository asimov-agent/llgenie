# Registry probe classification (#5014)

## What was verified against the spec

- `scripts/engine_image.py` now classifies every manifest-probe failure:
  `MANIFEST_UNKNOWN = "manifest unknown"` (the registry answered 404 — definitive) and
  `UNREACHABLE = "registry unreachable"` (token fetch failed, connection dropped, non-404
  status — no verdict). `probe_digest()` retries only the unreachable case, a bounded number
  of times (`ENGINE_PROBE_ATTEMPTS`, default 3) with an increasing backoff
  (`ENGINE_PROBE_BACKOFF`, default 2.0 s); a malformed knob warns and falls back to the
  default instead of silently disabling retries, following the #2973 patience-parse precedent.
- `scripts/check_engine_pins_published.py` reports `UNREACHABLE`, `ALIAS-UNREACHABLE` and
  `LATEST-UNREACHABLE` refs in an `inconclusive` bucket. The gate still exits 1 (it cannot
  certify them), but it emits **no** `[select]`/`[aliasmove]` dispatch line for them —
  dispatching a build for a probe that never observed a gap is the wrong repair (#2996).
- `scripts/check_engine_launchers.py` judges reachability through the same classifier
  (`manifest_probe(tag)`) instead of a bare container-runtime exit code.
- The `registry-liveness` tracking-issue filer names the inconclusive refs and exits 0 when
  the only red is inconclusive, instead of failing with "gate red but no NOT PUBLISHED named".

## Key decisions

- Classification, not patience: the scheduled fleet sweep runs with `ENGINE_PINS_PATIENCE_SECONDS=0`
  and `check_committed` "never defers" (#3051), so a single dropped connection was fatal by design.
- The gate is red for an inconclusive run; the workflow step is green, because the step's
  success signal is "an issue was filed for a real gap".

## Measured proof

Run 46931005969 (job 143639300768) failed with `fleet_rc=2` on
`ollama:8ae8acb8-ed2893f5-vulkan` and `sglang:7df5dd09-7da30d41-cuda`, both for
`Remote end closed connection without response`. At this head the same sweep returns
rc=0: `every committed engine image (29) is published and every arch alias and engine
:latest matches its committed tag`. `pytest tests/test_check_engine_pins_published.py
tests/test_check_engine_launchers.py -q` → 82 passed, all hermetic (stubbed probes, no
network). Issue: #5014, PR #5016.
