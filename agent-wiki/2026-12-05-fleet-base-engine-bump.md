# 2026-12-05 fleet base and engine bump (CUDA 13.5.0 / ROCm 7.2.4-complete, 10 engine pins)

Implements issue #6148 on branch `feat/fleet-base-engine-bump` through pull request #6152.

## Verified against the spec

`openspec/changes/fleet-base-engine-bump` (validated: `make openspec-validate NAME=fleet-base-engine-bump` rc=0):

- **Base refs move to the newest published release.** `DEFAULT_BASE` now renders
  `nvidia/cuda:13.5.0-devel-ubuntu24.04` / `13.5.0-runtime-ubuntu24.04` and
  `rocm/dev-ubuntu-24.04:7.2.4-complete`; `RUNTIME_BASE` follows the same release, so a cell's
  runtime layer is the same upstream image as its build layer. `make refresh-base-pins` resolved
  the digests into `containers/base-pins.json` (rc=0) and `make check-base-pins` is green.
  `base_pins.refresh()` now also drops pins for refs no base Dockerfile builds on, so a bump
  cannot leave a dead pin behind.
- **Every inherited distro is refreshed.** `DISTRO_REFRESH` is emitted for each engine stage that
  starts from an image the fleet does not build (vllm's `docker.io/vllm/vllm-openai:v0.34.0`,
  strata-rocm's `rocm/pytorch:rocm7.2.4_*`) and for the runtime stage. `make
  check-engine-distro-refresh` (new, hermetic, wired into `scripts/ci_unit.py`) reports "OK: every
  apt stage of 33 engine Dockerfile(s) refreshes the distro snapshot before installing".
- **The pins are current, with one deliberate hold.** The daily bump applied 10 moves (edge0
  `31cd70cf->4d83fa7a`, freetoken `94938a6a->8e670eee`, litert `95df4c2a->12e5b654`, llama.cpp
  `779b413a->7f6ead10`, llama.cpp-prism `43f31f40->ba8becbe`, ollama `8ae8acb8->e0e73013`, sglang
  `7df5dd09->c7703591`, surogate `3b8d8789->831ea8aa`, tensorfold `7ad9c145->8702fea0`, dflash2
  `07ebd93d->1a3834c3`). **Strata stays at `v0.2.15`/`0a80d5e5`**: every release from v0.2.24
  SIGSEGVs on `--help` (issue #5944, runs 47518022959 / 47518057860), so the bump was reverted and
  the hold is asserted by `tests/test_engine_pins_hold.py`.
- **The tags actually move.** Recomputing the content-addressed tags from the committed tree (hash
  of variant params + Dockerfile + `containers/engines/entrypoint.sh` + `scripts/engine_runner.py`)
  moves all 33 engine x variant tags and all four base tags (cuda `1b71d06483->ab74cf8ea4`, rocm
  `90e23144e7->1e81e89351`, vulkan `f661233e81->39385a34fa`, cpu `a688cabab2->93de87f8b2`). That is
  what makes `engine-build-pr-trigger.yml` rebuild and publish the fleet.
- **The old names are reported, not deleted.** `make registry-tag-gc` (new; `GC=1` deletes,
  `PACKAGES=`/`OWNER=` restrict, `ALL=1` widens the sweep) is dry by default and deliberately not
  wired into any workflow, matching `registry-cache-gc` (#2914, #746). It sweeps the namespace the
  manifests name — `asimov-agent/llgenie`, where `engine-build.yml` pushes as
  `ghcr.io/<repository_owner>`, the one every launcher, roster and scan reads — and scopes every
  DELETE to the namespace the version came from. Measured dry run at this head: **739 superseded
  versions, 333 kept, 24 packages inspected**; the 220 dead tags a fork lane left in the token's own
  namespace are reachable with `ALL=1`, and 6 packages there are refused because no committed tag
  names them. Deletion is ordered after the fleet republishes:
  `main`'s committed params still name the old tags, so pruning before the new images land would
  break the launchers, the scan roster and any cell CI still pulls.

## Decisions

- Bump the **tag**, not just the digest: `refresh-base-pins` alone moved 0 pins, because the tag
  strings were the stale part; only a `DEFAULT_BASE` tag change moves the base tag and therefore
  every engine tag.
- ROCm is held at the newest `-complete` (7.2.4). 10.x exists only as `-full`, which lacks the
  hipBLAS/rocBLAS dev libraries llama.cpp's HIP build needs.
- The distro-refresh layer is the root-cause fix: `apt-get install` never upgrades an inherited
  package, which is why `linux-libc-dev 6.8.0-117.117` (fixed in 6.8.0-136.136) survives every
  rebuild and keeps 329 `security` issues open.

## Guard added after the first sweep (issue #6166)

Measured 2026-12-05: the first human sweep deleted 736 GHCR versions, and 33 of them (10 primary
engine tags plus 23 of their `-buildcache` tags) are tags `origin/main` (`008ae88b6d09`) still
derives — `make -s check-engine-pins-published ALL=1` rc=2 with ten `manifest unknown` lines, and
`linux / top-tier (run)` went red on the same landing. The cause is structural: the engine tag is
`<pin8>-<hash8>-<variant>` and the hash half is *computed* by `image_spec()`
(`scripts/engine_skills.py:1258`), so a branch whose params moved reports the landed tree's tags as
superseded while its own replacements have not been built yet.

`candidates()` therefore now requires the cell — pin plus variant, hash ignored, cache kept apart —
to already have a published tag in the keep set before any version of it is pruned, and the report
names every deferral. 10 tests in `tests/test_registry_tag_gc.py` cover both directions.

## Current status

Pushed as #6152 against `main`. Hermetic gates green on the branch (lint, wiring, docs, base-pins,
engine-params, distro-refresh, skills, 24 targeted tests). The 30 unpublished tags are built by the
PR-trigger lane; the 959 superseded registry versions need a human with `delete:packages` scope
(#6149). The CVE board clears only after a scan of the rebuilt images (#6150), and the host's
`~/bin/llgenie-engine-*` launchers refresh after the tags publish (#6151).
