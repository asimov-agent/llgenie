# Engine pin-validity + serving-drift re-audit at `a560253b4f` (audit home #1245 / #1774)

## Change

The engine lane's empty-queue own-domain audit was reproduced at freshly fetched canonical
`origin/main=a560253b4f2e39239d7100b9424260377fb18f5e` (1602-line `AGENTS.md`, 109563 bytes), in a
worktree off that sha. Nothing in the engine tree was changed by this pass: it is a measurement and a
committed record of the result. The audit-home issue #1245 was already CLOSED when this pass ran and
stays closed; this record does not reopen or re-close it.

## What was enumerated (command, population, result)

1. **Committed engine pins** — `containers/engines/params/*.json`, 15 files, each `repo` + `ref` +
   `pinned` measured at the audited sha. Each pin was checked with `gh api -i
   repos/<slug>/commits/<pinned>` (200 = the commit exists, 422 = an annotated tag object) plus
   `git ls-remote <repo> refs/heads/<ref> refs/tags/<ref> refs/tags/<ref>^{}`. Result:
   **15/15 resolvable**. Five pins are annotated tag objects (422 on `commits/{sha}` by design),
   settled against their peeled commits (`sglang 297e54fd`, `strata c7757280`, `surogate 1cb3af5b`,
   `tensorfold 12ebd414`, `vllm 62d4bc3c`); the other ten answered 200 directly. Three moving branch
   pins sit behind their branch heads by design — `edge0 main` pinned `2e5d284983e3` (head
   `64d30fd497b8`), `llama.cpp-prism prism` pinned `d12ca13bb9f2` (head `43f31f400c66`),
   `llama.cpp master` pinned `239242322dc2` (head `db1165480c21`) — and each pinned commit answered
   200 from the upstream API, so none is a missing pin. An initial probe that reported three 404s
   was a defect in the auditing script's slug regex (dotted repo `llama.cpp` truncated to `llama`),
   not a real gap; it was fixed and the pins re-probed to 200 before any conclusion was drawn.
2. **Published cells** — `make check-engine-pins-valid` uses the repo's own resolver over the exact
   committed tag scheme `llgenie/<engine>:<pin8>-<hash8>-<variant>` and GHCR manifest probes. Result:
   `[pins] every committed engine image (29) is published`, 29/29 `PUBLISHED`, no 404/MANIFEST_UNKNOWN.
   No hand-rolled `curl` probe was used (it returns a false 403 for dotted/dashed image names).
   `make check-engine-pins-published` reported `no engine this change repins; nothing to check` — a
   change-scoped gate, not part of the population census.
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
   `make check-trend-list-matrix` (81 cases), all rc=0. `git diff 3dbc890bd..HEAD --
   containers/engines/params data/engine-capabilities.json skills/engines scripts/engine_image.py` is
   empty: the audited engine params, capability map, skills and image resolver are byte-identical to
   the preceding audit; the only commits in this interval are `c5c9fa5eb` (a registry test fix) and
   `a560253b4f` (the previous audit record), neither an engine change.
5. **Base-image version claim** — scanned every variant's `base` against its `ref`. The vLLM ROCm cell
   still uses an AMD-baked `vllm-0.29.0` base under a `v0.34.0` pin, the documented owner decision for
   the thin-prebuilt AMD base (`agent-wiki/2026-11-08-vllm-rocm-thin.md`,
   `openspec/changes/vllm-rocm-thin-prebuilt`, #2429/#2553), not serving drift. `sglang v0.5.23`,
   `vllm cuda v0.34.0` and `tensorrt-llm 1.3.0` bases track their pins. No other base tag contradicted
   its engine ref.

## Findings

None. `re-audited at a560253b4f, no findings` — 15/15 pins resolvable, 29/29 exact tags published,
14/14 launchers fresh, 0 stale params, 0 capability drift, 2 already-tracked source exceptions.

The engine-bump gate-script defect #3267 (`_resolve_tag --refs` stores tag-object SHAs rather than
peeled commits) was OPEN at the previous audit and is now CLOSED: owner-closed at
2026-11-29T10:00:55Z with `state_reason=completed` and no fixing PR in its timeline (its only
cross-references are the two audit record PRs #3269 and #3293, which merely name it). Its premise
still reproduces at this sha — calling `_resolve_tag("https://github.com/sgl-project/sglang",
"v0.5.23")` returns the tag object `7df5dd09bc2f0e7e1509a1f7c2a40dff00ad8a01` while the peeled
commit is `297e54fd105e974cdf401e5b4d20253a22c16f90` — so the five annotated-tag pins above remain
tag-object SHAs. It is a gate-script defect in `scripts/engine_bump.py`, routed to
ci-pipelines-maintainer by the #2270 map, NOT to this lane: it was already filed once, this pass does
not re-file it and does not reopen it. Any *new* finding from this domain would be filed as a refined
six-section issue and routed to the normal queue — engine scaffold/params/rebuild to this lane,
gate-script defects to ci-pipelines-maintainer — never implemented by the lane that found it, and
never by this measurement-and-record pass.

## Not covered

No engine image was built locally and no server was run: CI owns `engine-build.yml`, this host only
pulls and runs, and a t/s claim needs a real `/v1/chat/completions` payload. No PR was merged, no
branch was rebased onto another lane's work, and nothing was pushed to `main`. No pin was changed by
hand and no image was republished locally. The audit-home issue #1245 is already closed and stays
closed; this record does not close #3267 (already closed) because this is a measurement-and-record
change.
