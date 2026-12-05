# Change: Bump the fleet to the latest bases and engines, and retire the superseded tags

## Why

Every published engine image carries a frozen distro and toolchain snapshot. Measured 2026-12-05 against the live board: 694 open `security` issues, 445 filed by trivy and 244 by grype, and the packages they name are the ones the base images baked in — `linux-libc-dev` 329, Go `stdlib` 36, `pillow` 31, `nltk` 25, `libcurl4t64`/`libcurl3t64-gnutls`/`curl` 20 each, `tar` 19, `ffmpeg` 15. The advisories never clear because nothing rebuilds: `containers/base-pins.json` pins `nvidia/cuda:13.0.2` when the registry serves `13.5.0`, `rocm/dev-ubuntu-24.04:7.0-complete` when `7.2.4-complete` exists, and `make engine-bump-daily DRY=1` reports **11 engine pins moved** upstream while no lane applies them. `make -s refresh-base-pins` moves 0 pins because the *tag strings* are old, not the digests.

There is a second, quieter defect: the generated engine Dockerfiles that build straight off an upstream base (`FROM rocm/pytorch:…@sha256:…`, `FROM nvidia/cuda:…`) only `apt-get install`. `apt-get install` never upgrades a package the base already shipped, so even a rebuild of a cell keeps the distro packages the upstream image baked in — the four shared `containers/engines/base/Dockerfile.*` are the only places that `apt-get upgrade`.

And nothing removes the tags a bump supersedes: `llgenie/strata` alone carries 32 GHCR versions, most of them unreachable from any committed manifest.

## What Changes

- `DEFAULT_BASE`/`RUNTIME_BASE` in `scripts/engine_skills.py` move to the newest upstream base tags: `nvidia/cuda:13.5.0-devel-ubuntu24.04`, `nvidia/cuda:13.5.0-runtime-ubuntu24.04`, `rocm/dev-ubuntu-24.04:7.2.4-complete`; `make refresh-base-pins` then writes the live digests.
- Every generated engine Dockerfile carries a distro-refresh layer (`apt-get update && apt-get upgrade -y`) **before** its install layer, so a cell built on an upstream base ships the patched distro packages.
- `make generate-engine-params` regenerates every Dockerfile, which moves every published tag (`<pin8>-<hash8>-<variant>`), so CI rebuilds and republishes the fleet.
- Engine pins follow the latest upstream release, with an explicit hold when the newest release cannot answer the engine's documented flags — strata stays at `0a80d5e5` because `v0.2.24+` segfaults on `--help` (issue #5944).
- A new seam, `make registry-tag-gc` (`scripts/registry_tag_gc.py`), lists — and with `GC=1` deletes — GHCR versions whose tags are superseded by the committed manifest. Dry by default, never run by the unit suite, wired to the weekly engine lane.

## Impact

The fleet ships current distro packages, so the daily scan stops re-filing the same advisories and the reconcile loop (#1693) closes them. Old tags stop accumulating in the registry. Nothing in this change dispatches a privileged build: the bump moves the committed tags, and `engine-build-pr-trigger.yml` — a GitHub event, not an agent dispatch — is what builds and publishes them.
