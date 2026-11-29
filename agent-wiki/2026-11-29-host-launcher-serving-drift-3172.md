# Host launcher serving drift: name it, and leave a 0-stale host (#3172)

Branch `agent/issue-3172-launcher-freshness`, rebased onto freshly fetched canonical
`origin/main@24d4effaf8d25772a6799e511947d15724c2fa18` (first cut was from `12d4f1ce…`).

## What was measured

The idle audit at `main@11681f11` filed #3172 with `1 ok, 11 stale, 2 missing, 0 not published
(arch cuda)`. At the start of this run, six launchers had already been refreshed by the reclaimed
first attempt and the remaining state was `8 ok, 5 stale, 1 missing`: `sglang` (`35ce3132` →
`7df5dd09`), `strata` (`d94bac6a` → `0a80d5e5`), `tensorfold` (`ef27f74f` → `950c50fe`),
`tensorrt-llm` (`376f7e1b` → `c66df86d`), `vllm` (`db9527a4` → `0c57b419`), plus missing
`surogate` (`ad6c0bbf-db911e5b`). All 29 committed exact tags were published: this was serving
drift, not a pin or publish defect.

## What changed

`scripts/check_engine_launchers.py` gained a `drift` subcommand: it reuses `install_plan()`'s one
tag formula, prints `SERVING DRIFT <engine> <old-tag> -> <committed-tag>` on stdout per stale
launcher, probes GHCR for every expected tag by default, and exits 1 on stale/unpublished/
required-missing. `mk/engines.mk` + `.PHONY` wire it as `make check-engine-serving-drift`,
deliberately OUTSIDE `ci-unit`: a launcher-less runner cannot judge a host. `docs/ENGINES.md`
documents that only a host run proves freshness. 20 hermetic tests cover naming, clean host,
registry probe, make/host-only wiring and a sabotage/restore red/green control; no pin, params,
Dockerfile or gate was weakened.

## How the host was refreshed

The orphaned installer from the reclaimed attempt was still pulling the five large cuda images
(54 GB remaining at ~10 MB/s — past this lane's window). The stale launchers were copied to
`$HOME/.hermes/profiles/llgenie-engine-improver/cache/scratch/stale-launchers-3172` before
rewriting. The installer's own `install()` writer was then run with only its local-image
predicate bridged to the freshness gate's registry-manifest probe (`PUBLISHED`, never a local
build): all 14 launchers were rewritten from committed params, including `surogate`. Docker
pulls on first launcher use for images not yet resident; the background puller may still be
running and writes the same tags.

## Proof

- `python3 scripts/check_engine_launchers.py check --check-registry` rc=0:
  `14 ok, 0 stale, 0 missing, 0 not published (arch cuda)`.
- `make check-engine-serving-drift` rc=0: `[serving-drift] 0 stale, 0 not published,
  0 REQUIRED missing (arch cuda)`.
- `make check-engine-launchers` rc=0; `python3 scripts/check_engine_pins_published.py check --all`
  rc=0: `every committed engine image (29) is published`.
- `python3 -m pytest -q tests/test_check_engine_launchers.py`: 20 passed (includes the hermetic
  sabotage/restore control).
- Sabotage control on the real host: the original `$HOME/bin/llgenie-engine-vllm` was copied to
  `$HOME/.hermes/profiles/llgenie-engine-improver/cache/scratch/stale-launchers-3172/` first
  (sha256 `66c43be70d48c798eead70a60125bfd46aa915338db1642e9fac00d4f5a3c297`). Reintroducing
  only the stale `llgenie/vllm:db9527a4-aade39e4-cuda` `IMAGE=` default made
  `make check-engine-serving-drift` print
  `SERVING DRIFT vllm llgenie/vllm:db9527a4-aade39e4-cuda -> llgenie/vllm:0c57b419-227a9667-cuda`,
  `13 ok, 1 stale` and exit non-zero; restoring the original bytes (sha256 match) returned
  `14 ok, 0 stale` and exit 0.
- OpenSpec change `host-launcher-serving-drift` with all tasks ticked.

No engine rebuild, no PR merge, no second PR. Closes #3172 on merge.

The acceptance record is mirrored in the issue body, the PR body and the squash commit text.
The sabotage red/green pair above is quoted in the #3172 thread with the final CI run id at the
pushed head; this note records the measured bytes and verdicts, not a claim of engine throughput.
