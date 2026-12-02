# Proposal: registry-tag-prune

## Why

GHCR keeps every version ever pushed. Measured 2026-12-02 across the 24 container
packages under `asimov-agent/llgenie`: **7,917 versions total, 2,154 created before
2026-11-01**. The scanner-tool images alone carry 2,315 (trivy), 2,330 (grype) and
2,310 (semgrep) versions; engine images accumulate one digest tag per publish
(llama-cpp 163, ollama 155, strata 71). Nothing prunes superseded tags, so old
vulnerable images stay pullable and the registry's per-package exposure keeps
growing (issue #4986; the rebuild side is issue #4984, the roster-owner side is
#4985).

## What Changes

- Add `scripts/registry_tag_prune.py`: lists every container package version via
  the GitHub packages API, classifies each against a retention rule, and (only
  with `--gc`) deletes the pruned versions through the same API.
- Retention rule, per package: keep every version whose tags intersect the
  currently-pinned engine image tags (from the frozen params + `engine_skills.image_spec`),
  keep the `:latest` alias version, and keep the newest `--tool-keep` (default 5)
  versions. Everything else is pruned.
- Wire the script as a make target, **DRY by default** (`make registry-tag-prune`
  reports; `make registry-tag-prune GC=1` deletes), with a per-package
  `keep=/delete=` verdict line.
- Hermetic tests cover the rule (pinned kept, superseded pruned, delete only under `--gc`).

## Out of Scope

- Rebuilding images with patched snapshots (#4984) and naming roster owners
  (#4985) — separate issues.
- Deleting `:latest` aliases or the registry index.
