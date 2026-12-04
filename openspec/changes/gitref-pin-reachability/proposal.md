## Why

Issue #3529: the engine-pin gates (`make check-engine-pins-published`, `make check-engine-pins-valid`) prove a pinned engine IMAGE is published in GHCR, but never reach upstream git to prove the pinned SOURCE commit (`repo` + `ref` + `pinned` in `containers/engines/params/*.json`) still exists. A published tag can never unpublish, so a force-push or prune upstream leaves a dangling pin that stays green until the next image rebuild fails mid-`git clone` — the #1252/#1262 class restated for git-ref engine pins. Measured at `222e346f`: 15 params carry git-ref pins (5 mutable branches: edge0/main, exllamav3-rocm/main, llama.cpp/master, llama.cpp-laurentzuijdwijk/perf/strix-vulkan, llama.cpp-prism/prism); all resolve today, and nothing checks them.

## What Changes

- `scripts/check_engine_pins_published.py` gains a source-reachability assertion: for every committed git-ref engine pin, probe the pinned commit on its GitHub repo (anonymous `GET /repos/<owner>/<name>/commits/<sha>`). A 404 is a DANGLING pin — the gate reddens naming engine, repo, ref and sha. A non-404, non-200 answer (rate limit, network) is reported as inconclusive and does NOT dress a transient as a dangling pin.
- The assertion runs inside both `check` (repin diff) and `check --all` (committed sweep), so `make check-engine-pins-published` and `make check-engine-pins-valid` both carry it. It is additive: the GHCR manifest probe stays exactly as it is.
- Deterministic pytest controls with an injected probe (no live network in the unit lane): dangling 404 → rc 1 naming the pin; resolving pin → rc 0.

## Impact

- Affected: `scripts/check_engine_pins_published.py`, `tests/test_check_engine_pins_published.py`, docs.
- No policy weakening: `data/security-policy.json`, digests, allow-lists and workflow triggers untouched (issue #3529 AC 4).
- Dependencies: none new (stdlib `urllib`, the same transport `engine_image._digest_http` uses).
