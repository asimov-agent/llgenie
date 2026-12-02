# 2026-12-02 — registry tag pruning reports before it deletes (#4986, PR #4989)

## What was verified

- Measured 2026-12-02 via `gh api users/asimov-agent/packages/container/llgenie%2F<pkg>/versions`:
  7,917 published versions across 24 packages, 2,154 created before 2026-11-01. The three
  scanner-tool images carry the biggest pools (trivy 2,315, grype 2,330, semgrep 2,310 — 525
  stale each); engine images publish one digest tag per build (llama-cpp 163, ollama 155,
  strata 71). ghcr.io/v2 rejects the gh CLI token directly — the versions endpoint is the
  only working read path.
- `scripts/registry_tag_prune.py` classifies every version against a retention rule derived
  from the repo: tags resolving from the frozen engine pins (`engine_skills.image_spec`), the
  `:latest` and arch aliases, and the newest `--tool-keep` versions of scanner-tool packages.
  Everything else is pruned.
- **Dry-run by default**: `make registry-tag-prune` prints `keep=/delete=` per package and
  issues no DELETE (exit 0). Deletion happens only with `GC=1`.
- Live dry run at this head: base-vulkan/base-cpu/base-cuda/base-rocm keep=3 delete=0;
  mlx keep=5 delete=49; llama-cpp keep=6 delete=157.
- Pinned by 7 hermetic tests (`tests/test_registry_tag_prune.py`) through injectable
  `gh_json_fn`/`gh_delete_fn` seams: pinned tags kept regardless of age, `:latest` kept,
  superseded digest tags pruned, dry run deletes nothing, GC deletes only pruned versions,
  unreadable package list exits 2, delete failure exits 2.

## Status

- OpenSpec change `registry-tag-prune` validates. GC has never been run against the live
  registry; the merge-to-main CI lane runs the dry report, and GC is an explicit operator
  action (`make registry-tag-prune GC=1`).
