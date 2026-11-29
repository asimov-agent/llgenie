# Engine pin-validity + serving-drift re-audit at `3dbc890bd` (audit home #1245 / #1774)

## Change

The engine lane's empty-queue own-domain audit was reproduced at freshly fetched canonical
`origin/main=3dbc890bd0ec39318a9279b00112dea20f053f38` (1602-line `AGENTS.md`, 109563 bytes), in a
worktree off that sha. Nothing in the engine tree was changed by this pass: it is a measurement and a
committed record of the result. The audit-home issue #1245 was already CLOSED when this pass ran and
stays closed; this record does not reopen or re-close it.

## What was enumerated (command, population, result)

1. **Committed engine pins** — `containers/engines/params/*.json`, 15 files, each `repo` + `ref` +
   `pinned` measured at the audited sha. Each pin was checked with `gh api
   repos/<slug>/commits/<pinned>` (200 = the commit exists) plus `git ls-remote <repo>
   refs/heads/<ref> refs/tags/<ref> refs/tags/<ref>^{}`. Result: **15/15 resolvable**. Five pins
   are annotated tag objects (422 on `commits/{sha}` by design) settled against their peeled commits
   (`sglang 297e54fd`, `strata c7757280`, `surogate 1cb3af5b`, `tensorfold 12ebd414`,
   `vllm 62d4bc3c`); six more are lightweight tag objects answered 200 directly. Three moving branch
   pins sit behind their branch heads by design — `edge0 main` pinned `2e5d284983e3` (head
   `64d30fd497b8`), `llama.cpp-prism prism` pinned `d12ca13bb9f2` (head `43f31f400c66`),
   `llama.cpp master` pinned `239242322dc2` (head `db1165480c21`) — and each pinned commit answered
   200 from the upstream API, so none is a missing pin.
2. **Published cells** — `make check-engine-pins-valid` uses the repo's own resolver over the exact
   committed tag scheme `llgenie/<engine>:<pin8>-<hash8>-<variant>` and GHCR manifest probes. Result:
   `[pins] every committed engine image (29) is published`, 29/29 `PUBLISHED`, no 404/MANIFEST_UNKNOWN.
   No hand-rolled `curl` probe was used (it returns a false 403 for dotted/dashed image names).
3. **Committed cell population** — `make check-engine-source` measured 33 cells (29 `prebuilt=false`,
   4 `prebuilt=true`) and found 2 tracked source-build exceptions (`litert-lm` wheel #615, surogate
   cu130 wheel #1962), already recorded in the skills; 27 of 29 source cells run their own build.
   `make check-engine-coverage` measured 18 shipped skills: built 14, deliberately not-an-image 3,
   unbuilt 1 (`exllamav3-rocm`, no buildable CI cell: rocm #103 `cuda_shim` needs torch >= 2.13 ROCm
   headers) — every engine is built by CI or deliberately not an image.
4. **Serving drift** — `make check-engine-params` (0 stale param files), `make check-engine-capabilities`
   (every skill backend, skill format and params variant is a docs-cited subset of
   `data/engine-capabilities.json`; ternary tensor types route only to the ternary engine),
   `make check-engine-launchers` (14/14 host launchers match the committed tag for the host arch cuda,
   0 stale, 0 missing), `make check-engine-serving-drift` (0 stale, 0 not published, 0 REQUIRED
   missing at arch cuda), `make check-engine-skill-gap` (registry 50 engines, 18 skills, 0 unresolved),
   `make check-registry` (120 models, generated_utc 2026-11-17T08:25:02Z) and
   `make check-trend-list-matrix` (81 cases), all rc=0. `git diff a08421b97..HEAD -- containers/engines/params
   data/engine-capabilities.json skills/engines` is empty: the audited engine params, capability map and
   skills are byte-identical to the preceding audit's, so the #3172 launcher refresh is the only engine
   change in this interval and it is reflected in the 14/14 fresh result above.
5. **Base-image version claim** — scanned every variant's `base` against its `ref`. The vLLM ROCm cell
   still uses an AMD-baked `vllm-0.29.0` base under a `v0.34.0` pin, the documented owner decision for
   the thin-prebuilt AMD base (`agent-wiki/2026-11-08-vllm-rocm-thin.md`,
   `openspec/changes/vllm-rocm-thin-prebuilt`, #2429/#2553), not serving drift. `sglang v0.5.23`,
   `vllm cuda v0.34.0` and `tensorrt-llm 1.3.0` bases track their pins. No other base tag contradicted
   its engine ref.

## Findings

None. `re-audited at 3dbc890bd, no findings` — 15/15 pins resolvable, 29/29 exact tags published,
14/14 launchers fresh, 0 stale params, 0 capability drift, 2 already-tracked source exceptions.

The engine-bump script defect filed as #3267 at the previous audit (`_resolve_tag --refs` stores tag-object
SHAs rather than peeled commits) is still OPEN and its premise still holds (the same five tag-object pins
above). It is already routed to ci-pipelines-maintainer by the #2270 map, so this pass does not re-file it
and does not close it. Any *new* finding from this domain would be filed as a refined six-section issue and
routed to the normal queue — engine scaffold/params/rebuild to this lane, gate-script defects to
ci-pipelines-maintainer — never implemented by the lane that found it, and never by this
measurement-and-record pass.

## Not covered

No engine image was built locally and no server was run: CI owns `engine-build.yml`, this host only pulls
and runs, and a t/s claim needs a real `/v1/chat/completions` payload. No PR was merged, no branch was
rebased onto another lane's work, and nothing was pushed to `main`. No pin was changed by hand and no image
was republished locally. The audit-home issue #1245 is already closed and stays closed; this record does
not close #3267 because this is a measurement-and-record change.
