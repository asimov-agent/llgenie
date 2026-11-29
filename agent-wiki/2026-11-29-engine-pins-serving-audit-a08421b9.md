# Engine pin-validity + serving-drift audit at `a08421b97` (audit home #1245 / #1774)

## Change

The engine lane's empty-queue own-domain audit was reproduced at freshly fetched canonical
`origin/main=a08421b973ce52d6de3c2dbe6044f9901207f59a` (1602-line `AGENTS.md`, 109563 bytes), in a
worktree off that sha. Nothing in the engine tree was changed by this pass: it is a measurement and a
committed record of the result. The audit-home issue #1245 was already CLOSED when this pass ran
(2026-11-02T13:43:09Z); this record does not reopen or re-close it, and it does not close the finding
issue #3267, which is a measurement-and-record change rather than its implementation.

## What was enumerated (command, population, result)

1. **Committed engine pins** — `containers/engines/params/*.json`, 15 files, each `repo` + `ref` +
   `pinned` measured at the audited sha. A 15-pin sweep used `gh api repos/<slug>/commits/<pinned>`
   plus `git ls-remote <repo> refs/heads/<ref> refs/tags/<ref> refs/tags/<ref>^{}`. Result: **15/15
   resolvable** — 10 plain commit shas answered `OK`, 5 annotated tag objects answered 422 on
   `commits/{sha}` and were settled by their peeled commits (`sglang 297e54fd`, `strata c7757280`,
   `surogate 1cb3af5b`, `tensorfold 12ebd414`, `vllm 62d4bc3c`). Three moving branch pins
   (`edge0 main`, `llama.cpp-prism prism`, `llama.cpp master`) remain behind their branch heads by
   design; their pinned commits exist, so this is not a pin gap.
2. **Published cells** — `make check-engine-pins-valid` uses the repo's own resolver over the exact
   committed tag scheme `llgenie/<engine>:<pin8>-<hash8>-<variant>` and GHCR manifest probes. Result:
   `29/29 PUBLISHED`, one row per enabled engine × arch, no 404/MANIFEST_UNKNOWN. No hand-rolled
   `curl` probe was used (it returns a false 403 for dotted/dashed image names).
3. **Committed cell population** — `make check-engine-source` measured 33 cells (29 `prebuilt=false`,
   4 `prebuilt=true`) and found 2 tracked source-build exceptions (`litert-lm` wheel #615, surogate
   cu130 wheel #1962), already recorded in the skills; 27 of 29 source cells run their own build.
4. **Serving drift** — `make check-engine-params` (0 stale param files), `make check-engine-capabilities`
   (every skill backend, skill format and params variant is a docs-cited subset of
   `data/engine-capabilities.json`; ternary tensor types route only to the ternary engine),
   `make check-engine-launchers CHECK_REGISTRY=1` (14/14 host launchers match the committed tag for
   the host arch cuda, 0 stale, 0 missing, 0 not published), `make check-engine-skill-gap`,
   `make check-engine-coverage`, `make check-registry` and `make check-trend-list-matrix`, all rc=0.
   The capability census covers 18 entries; registry 120 models and trend matrix 81 cases.
5. **Base-image version claim** — the vLLM ROCm cell still uses an AMD-baked `vllm-0.29.0` base under
   a `v0.34.0` pin. That is the documented owner decision for the thin-prebuilt AMD base
   (`agent-wiki/2026-11-08-vllm-rocm-thin.md`, `openspec/changes/vllm-rocm-thin-prebuilt`, #2429/#2553),
   not serving drift. No other base tag contradicted its engine ref.

## Findings

One finding, measured at `a08421b97`: **#3267 — engine-bump stores annotated tag-object SHAs as
`pinned`, not peeled commits**. `scripts/engine_bump.py::_resolve_tag` promises a peeled sha (line 114)
but calls `git ls-remote --tags --refs` (line 116), which suppresses the `refs/tags/<ref>^{}` peel.
Five of the 15 pins above are tag objects; `tests/test_engine_bump.py::test_plan_tag_picks_highest_stable_same_shape`
uses only lightweight tags and cannot detect it. All current gates are green because git peels tag
objects for `git show` / `checkout` / `diff`, so the defect is visible only to commit-identity
consumers (the 422s above). Filed as a refined six-section issue and **routed to the normal queue,
not implemented by this lane**: engine-bump script/gate defects belong to ci-pipelines-maintainer
(#2270). This record PR cites #3267 without closing it.

Serving drift itself is clean: `re-audited at a08421b97, no serving-drift findings`.

## Not covered

No engine image was built locally and no server was run: CI owns `engine-build.yml`, this host only
pulls and runs, and a t/s claim needs a real `/v1/chat/completions` payload. No PR was merged, no
branch was rebased onto another lane's work, and nothing was pushed to `main`. The pinned values were
not changed by hand and no image was republished locally; that is the routed finding's work. The
audit-home issue #1245 is already closed and stays closed; this record does not close #3267 because
this is a measurement-and-record change.
