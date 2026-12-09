# llgenie-status-keeper

Compiled by `make wiki-entity-build` from `agents/manifest.json`, this lane's own
instruction files and the wiki records that mention it (issue #6215). Do not hand-edit:
`make check-wiki-entities` reddens a committed page that does not match the render.

## What the lane is

- Tree copy: `agents/llgenie-status-keeper/` - SOUL.md (54 lines), 1 skill(s)
- Standing rules its SOUL must state: `never-implement`, `never-merge`

## Entry points

The make targets this lane's instruction files name that the Makefile defines:

- `make check-docs`
- `make check-wiki-index`
- `make lint`
- `make sync-agent-profile`
- `make tester-fold-live`
- `make wiki-log-append`

## Lanes it works with

- [[llgenie-business-analyst]]
- [[llgenie-issse-implementer]]
- [[llgenie-planner]]
- [[llgenie-pr-reviever]]
- [[llgenie-product-manager]]

## Sources

- [index](../index.md)
- [2026-12-07-soul-names-its-targets-6221](../2026-12-07-soul-names-its-targets-6221.md)
- [2026-11-27-agent-image-source-stale-2935](../2026-11-27-agent-image-source-stale-2935.md)
- [2026-11-23-agent-image-runtime-proof-3015](../2026-11-23-agent-image-runtime-proof-3015.md)
- [2026-11-20-agent-image-source-stamp-2968](../2026-11-20-agent-image-source-stamp-2968.md)
- [2026-11-19-agent-image-ci-verify-2934](../2026-11-19-agent-image-ci-verify-2934.md)
- [2026-11-09-status-keeper-fold-live-2179](../2026-11-09-status-keeper-fold-live-2179.md)
- [2026-11-05-status-keeper-acceptance-form-contract-1812](../2026-11-05-status-keeper-acceptance-form-contract-1812.md)
- [2026-11-02-agents-role-profiles-fold-1341](../2026-11-02-agents-role-profiles-fold-1341.md)
