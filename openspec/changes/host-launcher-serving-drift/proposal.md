# Proposal: host-launcher-serving-drift

## Why

At `main@12d4f1ce2` the host's `~/bin/llgenie-engine-*` launchers named 11 different image tags
than the committed params compute (`1 ok, 11 stale, 2 missing (arch cuda)`). The committed exact
tags were all published, so this was neither a pin defect nor a publish gap: it was serving drift —
a host quietly running an older engine while `--version` still reported success. The existing
`check-engine-launchers` gate could name the drift, but only in a verbose pin/params breakdown on
stderr; no make-reachable host gate named each launcher's exact old tag and expected committed tag,
and the gate is a `ci-unit` step where CI has no launchers at all, so a scheduled pipeline staying
green says nothing about a real host.

Issue: #3172.

## What Changes

- `scripts/check_engine_launchers.py`: add a `drift` subcommand (host-side serving-drift gate)
  which compares `~/bin` with `install_plan()` on the host's detected backend, checks that every
  expected tag resolves in GHCR, prints one `SERVING DRIFT <engine> <old-tag> -> <new-tag>` line
  per stale launcher on stdout, a `0 stale` verdict when clean, and exits 1 on any stale,
  unpublished, or required-missing row. This is a reporting/exit-code surface only; the existing
  `check`/`report` behaviour and the one tag formula are untouched.
- `mk/engines.mk` + `Makefile`: add the host-only make target `check-engine-serving-drift`, driven
  by that subcommand. It is deliberately NOT part of `ci-unit` (a runner has no host launchers, so
  adding it there would prove nothing and mislabel CI's state).
- `docs/ENGINES.md`: document the host gate and the fact that only a host run can prove launcher
  freshness.
- Tests: hermetic drift-gate fixtures (stale, clean, unpublished, make wiring, host-only
  placement) using the real launcher writer, plus issue/PR/docs records.

## Impact

- Affected specs: `host-launcher-serving-drift` (new capability).
- Affected code: `scripts/check_engine_launchers.py`, `tests/test_check_engine_launchers.py`,
  `Makefile`, `mk/engines.mk`, `docs/ENGINES.md`.
- Affected gates: `check-engine-serving-drift` (host-side, NOT a CI gate); `check-engine-launchers`
  keeps its current CI semantics unchanged.
- No engine pin, params file, Dockerfile, entrypoint, engine runner, or image is changed; no
  engine is rebuilt. The host launchers are refreshed from the already-published committed tags.
  On the measured host the five remaining cuda images were multi-GB pulls still in flight, so the
  installer's own writer was run with its local-image predicate bridged to this gate's
  registry-manifest probe — `make engine-launchers ENGINES=all ARCH=cuda` resolves and pulls those
  same exact tags; no launcher is written for an unpublished tag.
