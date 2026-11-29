# Engine pins, serving drift and mock-grid completeness at `1acfd50fe` (dispatch #228; audit home #1245 / #1774)

## Change

The engine lane's empty-queue own-domain audit was reproduced at the sha named by orchestrator
dispatch #228, canonical `origin/main=1acfd50fed43a33eb56b4696eea28287d019a415` (1602-line
`AGENTS.md`, 109563 bytes, sha256 `24a4d602…48280`, re-read in the worktree before the first edit).
Measurement ran in a fresh detached worktree at that sha; nothing in the engine tree was changed.
The record branch was cut from the freshly fetched canonical `origin/main=87115b4d1069e6bf634b95e2c0dc20144125dce8`
(main advanced during the run; `AGENTS.md` is byte-identical between the two shas). This is a
measurement and a committed record of the result. Audit home #1245 and continuous-improvement home
#1774 stay open; this record does not close either.

## What was enumerated (command, population, result)

1. **Committed engine pins** — `containers/engines/params/*.json`, 15 files, each `repo` + `ref` +
   `pinned` measured at the audited sha. Each pin was settled against its OWN upstream (not the
   llgenie repo): `gh api repos/<slug>/commits/<pinned>` (200 = commit; 422 = annotated tag object)
   and `git ls-remote <repo> refs/heads/<ref> refs/tags/<ref> 'refs/tags/<ref>^{}'` to peel tags.
   Result: **15/15 resolvable** — 10 plain commit shas answered 200; 5 tag objects answered 422 by
   design (`sglang 7df5dd09`, `strata 0a80d5e5`, `surogate ad6c0bbf`, `tensorfold 950c50fe`,
   `vllm 0c57b419`) and their peeled commits `297e54fd`, `c7757280`, `1cb3af5b`, `12ebd414`,
   `62d4bc3c` all resolved. No missing or moved pin. A first probe against `asimov-agent/llgenie`
   alone returned 422 for all 15 (that repo carries no tags) — a probe-encoding fault, discarded,
   not publish-gap evidence.
2. **Published cells** — `make check-engine-pins-valid` (`check_engine_pins_published.py check --all`)
   uses the repo resolver and GHCR manifest probes over the committed
   `llgenie/<engine>:<pin8>-<hash8>-<variant>` tags. Result: `[pins] every committed engine image (29)
   is published` — 29/29 `PUBLISHED`, no 404/MANIFEST_UNKNOWN. No hand-rolled `curl` probe.
3. **Cell population** — `make check-engine-source`: 33 cells (29 `prebuilt=false`, 4 `prebuilt=true`);
   27 of 29 source cells run their own build; 2 tracked exceptions (`litert-lm` wheel #615,
   surogate cu130 wheel #1962).
4. **Serving drift** — `make check-engine-params` (0 stale), `make check-engine-capabilities`
   (docs-cited subsets; ternary tensor types route only to the ternary engine),
   `make check-engine-launchers` (14 ok, 0 stale, 0 missing, 0 not published at arch cuda),
   `make check-engine-serving-drift` (0 stale, 0 not published, 0 REQUIRED missing),
   `make check-engine-coverage` (18 shipped skills: built 14, not-an-image 3, unbuilt 1),
   `make check-engine-skill-gap` (registry 50 engines, 18 skills, 0 unresolved, 13 models never
   offered), `make check-registry` (120 models, generated_utc `2026-11-17T08:25:02Z`),
   `make check-quant-catalog` (309 notes for the next sync) and `make skills-validate`, all rc=0.
5. **Mock grid completeness against `docs/VISION.md`** — `scripts/trend_list_matrix.py` defines
   `ARCHS=(cuda,rocm,vulkan,metal,cpu)`, `VRAMS=(8,16,24,48)`, `RAMS=(8,32,60,64)` plus the pinned
   real case `(cuda, 15.9921875, 62)` = **81 cases** (per arch: cpu 16, cuda 17, metal 16, rocm 16,
   vulkan 16). `tests/fixtures/trend-list-matrix.json` carries all 81 in the same order, its
   `generated_utc` equals the vendored registry's, and `make check-trend-list-matrix` is rc=0.
   Served rows in the fixture: llama.cpp 1701, MLX 1034, llama.cpp (PrismML fork) 391, vLLM 292,
   Ollama 162, TensorFold 25, SGLang 17, FreeToken 14, Strata 13; unserved rows carry a reason
   (no downloadable weights, no image for that arch, stream too large for the card). The
   tier-boundary, RAM-sensitive and same-hardware-vs-faster-other-card cases have named unit tests
   (`test_trend_list_matrix.py`, `test_pick_matrix*.py`, `test_card_aware_rank.py`,
   `test_trend_pick.py`), all in the hermetic unit suite.
6. **Per-engine ranking (#228 Q2)** — `data/engine-skill-gap.json` now carries `top_engine`: for
   each of 50 registry engines, the models it wins on per arch (11 engines with at least one win,
   449 wins across `cpu/cuda/metal/rocm/vulkan`), stamped with the registry's `generated_utc`.
   `scripts/engine_skill_gap.py::check` compares the whole rendered artifact to a freshly computed
   gap, so the list is CI-checked (`make check-engine-skill-gap`, rc=0), the weekly sync regenerates
   it with `make render-engine-skill-gap`, and `tests/test_engine_skill_gap.py` asserts both wiring
   and content. Owner's 2026-10-14 answer on #228 ("Q2 is still open") was true at `01c9944`; at
   `1acfd50fe` the artifact exists and is gated. The issue boxes remain unticked and the issue open;
   that is an existing tracker's state, not a new engine defect, so this pass files no duplicate.

## Findings

None. `audited at 1acfd50fe, no findings` — 15/15 pins resolvable, 29/29 exact tags published,
14/14 launchers fresh, 0 stale params, 0 capability drift, 81/81 grid cases present and matched,
449 per-engine wins in a CI-checked artifact, 2 already-tracked source exceptions. Gate-script
finding #3267 (`_resolve_tag --refs` stores tag-object SHAs as pins) was already owner-closed and
routed under the #2270 map; the `pinned` shape still reads at the audited sha, but this pass
neither re-files nor re-opens it. Any *new* finding from this domain would be filed as a refined
six-section issue and routed to the normal queue — engine scaffold/params/rebuild to this lane,
gate-script defects to ci-pipelines-maintainer — never implemented by the lane that found it, and
never by this measurement-and-record pass.

## Not covered

No engine image was built locally and no server was run: CI owns `engine-build.yml`, this host only
pulls and runs, and a t/s claim needs a real `/v1/chat/completions` payload. No PR was merged, no
branch was rebased onto another lane's work, nothing was pushed to `main`, no pin was changed by
hand and no image was republished locally. This record does not close #1245, #1774, #228 or #3267
because it is a measurement-and-record change.
