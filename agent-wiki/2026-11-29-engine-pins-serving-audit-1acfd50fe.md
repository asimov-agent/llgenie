# Engine pin-validity + serving-drift audit at `1acfd50fe` (harness task t_d662b3ac, dispatch #1684 / tick #3294)

## Change

The engine lane's empty-queue own-domain audit was reproduced at the freshly fetched canonical
`origin/main=1acfd50fed43a33eb56b4696eea28287d019a415` (the merge of record PR #3328 for the preceding
audit at `05d98213f`). It was measured in a fresh worktree cut from that exact sha; `AGENTS.md` was
re-read there (1602 lines, 109563 bytes, sha256
`24a4d602809cd829fac8c214f963ed95b79754e09cf3f53a200ae8d6c0a48280`, byte-identical to the audited
sha). The primary checkout at `$HOME/repository/git/llgenie` was left untouched. Nothing in the engine
tree was changed by this pass: it is a measurement plus a committed record of the result.

## What was enumerated (command, population, result)

1. **Committed engine pins** — `containers/engines/params/*.json`, 15 files, each `repo` + `ref` +
   `pinned`. Each pin was settled with `gh api repos/<slug>/commits/<pinned>` (200 = commit exists; 422
   = annotated tag object) plus `git ls-remote <repo> refs/heads/<ref> refs/tags/<ref>
   'refs/tags/<ref>^{}'` to peel tag objects. Result: **15/15 resolvable** — 10 plain commit shas
   answered 200; 5 annotated tag objects answered 422 by design and their peeled commits
   (`sglang 297e54fd`, `strata c7757280`, `surogate 1cb3af5b`, `tensorfold 12ebd414`,
   `vllm 62d4bc3c`) all answered 200. No missing or moved pin.
2. **Published cells** — `make check-engine-pins-valid` (`check_engine_pins_published.py check --all`)
   drives the repo's own resolver over the exact committed tag scheme
   `llgenie/<engine>:<pin8>-<hash8>-<variant>` and GHCR manifest probes. Result: `[pins] every
   committed engine image (29) is published` — 29/29 `PUBLISHED`, no 404/MANIFEST_UNKNOWN. No
   hand-rolled `curl` probe was used (it returns a false 403 for dotted/dashed image names).
3. **Committed cell population** — `make check-engine-source` measured 33 cells (29 `prebuilt=false`,
   4 `prebuilt=true`) and found 2 tracked source-build exceptions (`litert-lm` wheel #615, surogate
   cu130 wheel #1962), already recorded in the skills; 27 of 29 source cells run their own build.
4. **Serving drift** — `make check-engine-params` (0 stale param files), `make check-engine-capabilities`
   (every skill backend, skill format and params variant is a docs-cited subset of
   `data/engine-capabilities.json`; ternary tensor types route only to the ternary engine),
   `make check-engine-launchers` (14 ok, 0 stale, 0 missing at arch cuda),
   `make check-engine-serving-drift` (0 stale, 0 not published, 0 REQUIRED missing at arch cuda),
   `make check-engine-coverage` (18 shipped skills: built 14, deliberately not-an-image 3, unbuilt 1 —
   `exllamav3-rocm`, no buildable CI cell, rocm #103), `make check-engine-skill-gap` (registry 50
   engines, 18 skills, 0 unresolved, 13 models never offered), `make check-registry` (120 models,
   generated_utc 2026-11-17T08:25:02Z), `make check-trend-list-matrix` (81 cases) and
   `make skills-validate` (18 skills, 0 errors), all rc=0.
5. **Base-image version claim** — scanned every variant's `base` against its `ref`. The vLLM ROCm cell
   uses `docker.io/rocm/vllm:rocm10.1.0_ubuntu24.04_py3.14-pytorch_2.13.0_vllm-0.29.0` under a
   `v0.34.0` pin: the documented owner decision for the thin-prebuilt AMD base
   (`agent-wiki/2026-11-08-vllm-rocm-thin.md`, `openspec/changes/vllm-rocm-thin-prebuilt`, #2429/#2553),
   not serving drift. `sglang v0.5.23`, `vllm cuda v0.34.0` and `tensorrt-llm 1.3.0` bases track their
   pins; the remaining version-differing rows are toolchain bases (`cuda:13.0.2-devel`, `ubuntu:24.04`,
   `rocm/dev-ubuntu-24.04:7.0-complete`, pinned `rocm/pytorch` digests), not engine-version claims.
6. **Engine tree delta since the preceding audit** — `git diff --stat
   05d98213f4dd8b7f13801a713c880ea80f0a78d5..1acfd50fe -- containers/engines/params
   data/engine-capabilities.json skills/engines scripts/engine_image.py` is empty. The four commits in
   the interval are the preceding audit record and three issue-bot / bot-claims / claim-reader fixes,
   none an engine change.

## Findings

None. `audited at 1acfd50fe, no findings` — 15/15 pins resolvable, 29/29 exact tags published,
14/14 launchers fresh, 0 stale params, 0 capability drift, 2 already-tracked source exceptions.

The audit-home issues #1245 (lane split) and #1774 (own-domain audit contract) were already CLOSED
before this pass; #3267 (`_resolve_tag --refs` stores tag-object SHAs as pins) was owner-closed at the
preceding audit with no fixing PR. None is re-filed or reopened here. Any *new* finding from this domain
would be filed as a refined six-section issue and routed through the normal queue — engine
scaffold/params/rebuild to this lane, gate-script defects to ci-pipelines-maintainer — never implemented
by the lane that measured it, and never by this measurement-and-record pass.

## Not covered

No engine image was built locally and no server was run: CI owns `engine-build.yml`, this host only
pulls and runs, and a t/s claim needs a real `/v1/chat/completions` payload. PR #3296 (the earlier
`a560253b4f` audit record) was left untouched in `REVIEW_REQUIRED`; no branch of another lane was
edited. No PR was merged, no branch rebased onto another lane's work, and nothing pushed to `main`.
No pin was changed by hand and no image republished locally. This record does not close #1245, #1774,
#3267 or #3294, because it is a measurement-and-record change.
