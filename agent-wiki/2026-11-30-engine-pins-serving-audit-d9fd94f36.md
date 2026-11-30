# Engine pin-validity + serving-drift re-audit at `d9fd94f36` (audit home #1245 / #1774)

## Change

The engine lane's empty-queue own-domain audit was measured again at the sha named by harness task
`t_a479f5e1`, canonical `origin/main=d9fd94f361d70e12c06c3707465da73a6c8e444e`, freshly fetched
this turn with `git fetch origin +refs/heads/main:refs/remotes/origin/main`. `AGENTS.md` at that sha
is 1602 lines / 109563 bytes, sha256 `24a4d602809cd829fac8c214f963ed95b79754e09cf3f53a200ae8d6c0a48280`,
and was re-read in the fresh worktree before the first edit. The record branch
`docs/1245-engine-audit-d9fd94f36` was cut from that same sha. Nothing in the engine tree changed:
this is a measurement plus its committed record. #1245 is CLOSED and stays closed; it is the
collection point for the audit, not something this record reopens.

## What was enumerated (command, population, result)

1. **Committed engine pins** — all 15 `containers/engines/params/*.json` files at the audited sha.
   The `repo` field is a full URL, so a slug must be parsed (`urlparse(...).path.strip('/')`) before
   calling `gh api repos/<slug>/commits/<pinned>`; a first pass that passed the full URL to `gh api`
   returned 15 false `UNRESOLVED` rows and was discarded as a probe-encoding fault, not a finding.
   With the parsed slug, **15/15 pins resolve**: 10 plain commit shas answered `200`; 5 annotated
   tag objects answered `422` by design and were settled with
   `git ls-remote <repo> refs/heads/<ref> refs/tags/<ref> 'refs/tags/<ref>^{}'` — each pinned SHA
   equals the tag-object line exactly (`sglang 7df5dd09 -> 297e54fd`, `strata 0a80d5e5 -> c7757280`,
   `surogate ad6c0bbf -> 1cb3af5b`, `tensorfold 950c50fe -> 12ebd414`,
   `vllm 0c57b419 -> 62d4bc3c`). No missing or moved pin.
2. **Published cells** — `make check-engine-pins-valid` rc=0, using the repository's own resolver
   (`scripts/engine_image.py`) and its exact tag scheme `llgenie/<engine>:<pin8>-<hash8>-<variant>`,
   no hand-rolled `curl` (dotted image names give false 403). Result: `[pins] every committed engine
   image (29) is published` — 29/29 `PUBLISHED`, no `404/MANIFEST_UNKNOWN` publish gap.
3. **Cell population** — `make check-engine-source` rc=0: 33 cells (29 `prebuilt=false`,
   4 `prebuilt=true`); 27 of the 29 source cells run their own build, and 2 are dated, tracked wheel
   exceptions (`litert-lm` #615, `surogate` cu130 #1962). `make engine-build-matrix` rc=0 emits
   the 27-cell include list consumed by CI.
4. **Serving drift** — `make check-engine-params` rc=0 (0 stale), `make check-engine-capabilities`
   rc=0 (every skill backend / format / params variant is a docs-cited subset of
   `data/engine-capabilities.json`; ternary tensor types route only to the ternary engine),
   `make check-engine-launchers` rc=0 (14 ok, 0 stale, 0 missing at arch cuda),
   `make check-engine-serving-drift` rc=0 (0 stale, 0 not published, 0 REQUIRED missing at arch cuda),
   `make check-engine-coverage` rc=0 (18 shipped skills: 14 built, 3 deliberately not-an-image,
   1 unbuilt `exllamav3-rocm`, tracked #103), `make check-engine-skill-gap` rc=0 (50 registry
   engines, 18 skills, 32 known-unsupported with dated decisions, 0 unresolved, 13 models never
   offered), `make check-registry` rc=0 (120 models, generated_utc 2026-11-17T08:25:02Z),
   `make skills-validate` rc=0 (18 skills, 0 errors), `make check-quant-catalog` rc=0 (309 notes
   for the next sync), `make check-trend-list-matrix` rc=0 (81 cases) and
   `make check-trend-list-fresh` rc=0 (fixture agrees with live trending in all 81 cells,
   fingerprint `8b5bb053568fd9f1`).
5. **Base-image version claim and #2270 routing** — variant `base` strings that name an engine were
   compared with the params `ref`: `sglang:v0.5.23`, `tensorrt-llm:1.3.0` and `vllm-openai:v0.34.0`
   track their pins; the vLLM ROCm cell's `rocm/vllm:...vllm-0.29.0` base under a `v0.34.0` pin is
   the documented owner decision for the thin-prebuilt AMD base (#2429/#2553,
   `agent-wiki/2026-11-08-vllm-rocm-thin.md`), not serving drift. Under the #2270 map, a
   new-engine scaffold/params/rebuild or an engine-bump PR repair would route to this lane; a
   gate-SCRIPT defect in `engine-bump.yml` would route to ci-pipelines-maintainer. `make check-wiring`
   rc=0 and `make check-workflows` rc=0; the open engine-related PR list at this sha held only docs
   audit #3335 and security #3277 — no engine-bump PR awaiting repair.

## Findings

None. `engine re-audited at d9fd94f36, no findings` — 15/15 pins resolvable, 29/29 exact GHCR tags
published, 14/14 host launchers fresh, 0 stale params, 0 capability drift, 2 already-tracked source
exceptions, 81/81 trend cells fresh. Any finding from these domains would be filed as a refined
six-section issue with `## Acceptance criteria` checkboxes and routed to the normal queue, never
implemented by the lane that found it.

## Not covered

No engine image was built locally and no inference server was run: CI owns `engine-build.yml`, this
host only pulls and runs, and a t/s claim needs a real `/v1/chat/completions` payload. No pin was
changed by hand, no workflow was dispatched, no PR was merged, nothing was pushed to `main`, and no
other lane's branch, worktree or run was touched. This record does not close #1245 or #1774.
