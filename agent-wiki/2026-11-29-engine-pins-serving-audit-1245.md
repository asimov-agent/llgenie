# Engine pin-validity + serving-drift re-audit at `8d638b4c6` (issue #1245 / #1774)

## Change

The engine lane's empty-queue own-domain audit was reproduced at freshly fetched canonical
`origin/main=8d638b4c689b0286ca130ac2f4d2ed041b2bbc62` (1602-line `AGENTS.md`, 109563 bytes), in a
worktree off that sha. Nothing in the engine tree was changed by this pass: it is a measurement and a
committed record of the result. The audit-home issue #1245 stays open as the collection point for
re-audits; this record does not close it.

## What was enumerated (command, population, result)

1. **Committed engine pins** — `containers/engines/params/*.json`, 15 files, each `repo` + `ref` +
   `pinned` measured at the audited sha. `git ls-remote <repo> refs/heads/<ref> refs/tags/<ref>
   refs/tags/<ref>^{}` settles tag objects against their peeled commits; `gh api
   repos/<slug>/commits/<pinned>` confirms each pinned object exists upstream. Result: **15/15
   resolvable** — 10 plain commit shas answered `EXISTS`, 5 annotated tag objects answered 422 on
   `commits/{sha}` by design and their peeled commits (`sglang 297e54fd`, `strata c7757280`,
   `surogate 1cb3af5b`, `tensorfold 12ebd414`, `vllm 62d4bc3c`) all answered `OK`. Three moving
   branch pins (`edge0 main`, `llama.cpp-prism prism`, `llama.cpp master`) are intentionally behind
   their branch heads; their pinned commits still exist, so this is not a pin gap.
2. **Published cells** — `make check-engine-pins-valid` uses the repo's own resolver over the exact
   committed tag scheme `llgenie/<engine>:<pin8>-<hash8>-<variant>` and GHCR manifest probes. Result:
   `29/29 PUBLISHED`, one row per enabled engine × arch, no 404/MANIFEST_UNKNOWN, no hand-rolled
   `curl` probe (which would return a false 403 for dotted/dashed image names).
3. **Committed cell population** — `make check-engine-source` measured 33 cells (29 `prebuilt=false`,
   4 `prebuilt=true`) and found 2 tracked source-build exceptions (`litert-lm` wheel #615, surogate
   cu130 wheel #1962), already recorded in the skills; 27 of 29 source cells run their own build.
4. **Serving drift** — `make check-engine-params` (0 stale param files), `make check-engine-capabilities`
   (every skill backend, skill format and params variant is a docs-cited subset of
   `data/engine-capabilities.json`; ternary tensor types route only to the ternary engine),
   `make check-engine-launchers` (14/14 host launchers match the committed tag for the host arch,
   0 stale, 0 missing), `make check-engine-coverage`, `make check-registry` and
   `make check-trend-list-matrix`, all rc=0. The capability census covers 18 entries.
5. **Base-image version claim** — scanned every variant's `base`. The vLLM ROCm cell uses
   `docker.io/rocm/vllm:...vllm-0.29.0` while its pin is `v0.34.0`; this is the documented owner
   decision for the thin-prebuilt AMD base (`agent-wiki/2026-11-08-vllm-rocm-thin.md`,
   `openspec/changes/vllm-rocm-thin-prebuilt`, #2429/#2553): the cell adds only the llgenie
   entrypoint and healthcheck over AMD's baked vllm + ROCm runtime. It is a known exception, not
   serving drift. No other base tag contradicted its engine ref.

## Findings

None. `re-audited at 8d638b4c6, no findings` — 15/15 pins resolvable, 29/29 exact tags published,
14/14 launchers fresh, 0 stale params, 0 capability drift, 2 already-tracked source exceptions.

No finding was produced by this pass, so nothing was routed. Any finding from this domain would be
filed as a refined six-section issue and routed to the normal queue (engine scaffold/params/rebuild
to the engine lane, engine-bump gate-script defects to ci-pipelines-maintainer, #2270) — never
implemented in the lane that found it, and never by this measurement-and-record pass.

## Not covered

No engine image was built locally and no server was run: CI owns `engine-build.yml`, this host only
pulls and runs, and a t/s claim needs a real `/v1/chat/completions` payload. No PR was merged, no
branch was rebased, and nothing was pushed to `main`. The audit-home issue #1245 remains open; this
record does not close it because this is a measurement-and-record change.
