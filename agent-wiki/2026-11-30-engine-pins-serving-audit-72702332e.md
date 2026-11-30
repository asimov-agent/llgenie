# Engine pin-validity + serving-drift audit at `72702332e` (audit home #1245 / #1774, routing family #2270)

## Change

The engine lane's empty-queue own-domain audit was measured at the sha named by kanban task
`t_7911d1bf`, canonical `origin/main = 72702332eea3ddc3e1a5083510d9cee199a5a971`, freshly fetched
with `git fetch origin +refs/heads/main:refs/remotes/origin/main` before the worktree was cut. The
record branch `docs/2270-engine-audit-72702332e` was created from that exact sha; `AGENTS.md` at
that sha is 1602 lines / 109563 bytes, sha256
`24a4d602809cd829fac8c214f963ed95b79754e09cf3f53a200ae8d6c0a48280`, and was re-read in the fresh
worktree before the first edit. This is a measurement plus its committed record: no engine skill,
params file, pin, Dockerfile, workflow, gate, image or launcher changed. The first worktree was
removed externally mid-run; it was recreated in this task's own workspace at the same sha before any
file was written, and every measurement below was rechecked against that tree.

#1245 is the CLOSED collection point for this audit and #2270 is the CLOSED ownership-map issue:
neither is reopened by this record. Under the #2270 map, a new-engine scaffold/params/rebuild or an
engine-bump PR repair routes to this lane, while a gate-SCRIPT defect in `engine-bump.yml` routes to
ci-pipelines-maintainer; none was found here.

## What was enumerated (command, population, result)

1. **Committed engine pins** — all 15 `containers/engines/params/*.json` files at the audited sha
   (edge0, ExLlamaV3-ROCm, FreeToken, LiteRT, the three llama.cpp variants, MLX, Ollama, SGLang,
   Strata, Surogate, TensorFold, TensorRT-LLM, vLLM). The `repo` field is a full URL, so the slug was
   parsed from `urlparse(repo).path` before `gh api repos/<slug>/commits/<pinned>`; a full URL handed
   to `gh api` is a probe-encoding fault, not a missing pin. **15/15 pins resolve**: 10 plain commit
   shas answered HTTP 200, and 5 annotated tag objects answered 422 by design and were settled with
   `git ls-remote <repo> refs/tags/<ref> 'refs/tags/<ref>^{}'` — each pinned sha equals the tag-object
   line exactly, with peeled commits `sglang 7df5dd09 -> 297e54fd`, `strata 0a80d5e5 -> c7757280`,
   `surogate ad6c0bbf -> 1cb3af5b`, `tensorfold 950c50fe -> 12ebd414`, `vllm 0c57b419 -> 62d4bc3c`.
   No missing, moved or force-pushed pin.
2. **Published cells** — `make check-engine-pins-valid` rc=0 using the repository resolver
   (`scripts/engine_image.py`, exact tag `llgenie/<engine>:<pin8>-<hash8>-<variant>`), not a
   hand-rolled curl: `[pins] every committed engine image (29) is published`, 29/29 `PUBLISHED`, no
   `404/MANIFEST_UNKNOWN`. Latest `engine-build` run on `main` at this read was `44935340936`
   (`success`, head `4bd34688e2`); no red engine-build cell was waiting on a fix.
3. **Cell population / builds** — `make check-engine-source` rc=0: 33 cells (29 `prebuilt=false`,
   4 `prebuilt=true`), 27 of the 29 source cells run their own build and 2 are dated, tracked wheel
   exceptions (`litert-lm` #615, `surogate` cu130 #1962). `make check-engine-params` rc=0 (0 stale),
   `make check-engine-coverage` rc=0 (18 shipped skills: 14 built, 3 deliberately not-an-image,
   1 unbuilt `exllamav3-rocm`, #103), `make check-engine-skill-gap` rc=0 (50 registry engines,
   18 skills, 32 dated known-unsupported decisions, 0 unresolved).
4. **Serving drift and hardware fit** — `make check-engine-capabilities` rc=0 (every skill backend,
   format and params variant is a docs-cited subset of `data/engine-capabilities.json`; ternary
   tensor types route only to the ternary engine), `make check-engine-launchers` rc=0 (14 ok,
   0 stale, 0 missing at cuda), `make check-engine-serving-drift` rc=0 (0 stale, 0 not published,
   0 REQUIRED missing at cuda). `make check-trend-list-matrix` rc=0 (81 cases) and
   `make check-trend-list-fresh` rc=0 (fixture agrees with live trending in all 81 cells,
   fingerprint `8b5bb053568fd9f1`). `make test-unit` rc=0 with `4710 passed, 13638 deselected in
   1066.49s`, including `tests/test_detect_server.py` and `tests/test_engine_detect_safety.py`: the
   card-RAM rule (`<= 24 GB` -> Prism, `> 24 GB` -> upstream) and the Metal/CUDA/CPU backend fit in
   `scripts/detect_server.py` are exercised, and no drift between the served engines and the
   committed capability/trend data was measured. `make check-registry` rc=0 (120 models),
   `make skills-validate` rc=0 (18 skills, 0 errors), `make check-quant-catalog` rc=0 (309 notes for
   the next sync).
5. **Base-image claim and routing** — variant `base` strings that name an engine version were
   compared with the params `ref`: `sglang:v0.5.23`, `tensorrt-llm:1.3.0` and `vllm-openai:v0.34.0`
   track their pins. The vLLM ROCm cell's AMD `...vllm-0.29.0` base under a `v0.34.0` pin is the
   documented thin-prebuilt owner decision (`agent-wiki/2026-11-08-vllm-rocm-thin.md`, #2429
   MERGED / #2553 CLOSED), not serving drift. `make check-wiring` rc=0 and `make check-workflows`
   rc=0, so no gate-SCRIPT defect was found to route to ci-pipelines-maintainer; the open
   engine-adjacent PRs (#3343, #3277) belong to the registry/security lanes, not to an engine-bump
   repair awaiting this lane.

## Findings

None. **`engine audited at 72702332e, no findings`** — 15/15 pins resolvable, 29/29 exact GHCR tags
published, 14/14 host launchers fresh, 0 stale params, 0 capability drift, 0 serving-fit drift,
2 already-tracked source exceptions, 81/81 trend cells live-fresh, 4710 unit tests passed. Any
finding in these domains would be filed as a refined six-section issue with `## Acceptance criteria`
checkboxes and routed to the normal queue, never implemented by the lane that measured it. No such
issue was filed because no finding was measured.

## Not covered

No engine image was built locally and no inference server was run: CI owns `engine-build.yml`, this
host only pulls and runs, and a t/s claim needs a real `/v1/chat/completions` payload. No pin was
changed, no workflow dispatched, no run cancelled, no PR merged, nothing pushed to `main`, and no
other lane's branch, worktree or run was touched. #1245 and #2270 keep their recorded states — no
close keyword applies to a measurement-and-record change. The four `registry-sync` runs seen at
older shas (latest `46237280234`, failure at `0116dafa97`) have their own sync-lane home in #3043
and were not re-dispatched here; the CUDA-fit question in #2384 stays owned by that issue.
