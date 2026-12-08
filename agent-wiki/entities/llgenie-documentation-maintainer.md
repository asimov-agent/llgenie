# llgenie-documentation-maintainer

Compiled by `make wiki-entity-build` from `agents/manifest.json`, this lane's own
instruction files and the wiki records that mention it (issue #6215). Do not hand-edit:
`make check-wiki-entities` reddens a committed page that does not match the render.

## What the lane is

- Tree copy: `agents/llgenie-documentation-maintainer/` - SOUL.md (180 lines), 2 skill(s)
- Standing rules its SOUL must state: `never-implement`

## Entry points

The make targets this lane's instruction files name that the Makefile defines:

- `make agent-profiles-report`
- `make agents-budget-baseline`
- `make agents-budget-report`
- `make auto-merge-explain`
- `make bot-preflight`
- `make chain-probe-report`
- `make changes-index`
- `make changes-index-report`
- `make check-agent-model`
- `make check-agent-model-chain`
- `make check-agent-profiles`
- `make check-agent-profiles-ratchet`
- `make check-agents-budget`
- `make check-architecture-census`
- `make check-docs`
- `make check-fleet-docs-freshness`
- `make check-fleet-entity-pages`
- `make check-fleet-map`
- `make check-fleet-sop`
- `make check-host-space`
- ... and 33 more named in the lane's skill files

## Lanes it works with

- [[llgenie-issse-implementer]]
- [[llgenie-planner]]
- [[llgenie-pr-merge-conflict]]
- [[llgenie-pr-reviever]]

## Sources

- [index](../index.md)
- [2026-12-07-docs-profile-live-fold-6371](../2026-12-07-docs-profile-live-fold-6371.md)
- [2026-12-07-trend-matrix-repin-6383](../2026-12-07-trend-matrix-repin-6383.md)
- [2026-12-07-soul-names-its-targets-6221](../2026-12-07-soul-names-its-targets-6221.md)
- [2026-11-29-arch-sync-direction-fold-3280](../2026-11-29-arch-sync-direction-fold-3280.md)
- [2026-11-27-architecture-cron-table-3091](../2026-11-27-architecture-cron-table-3091.md)
- [2026-11-17-docs-audit-tracker-1645](../2026-11-17-docs-audit-tracker-1645.md)
- [2026-11-17-agent-fold-drift-2090](../2026-11-17-agent-fold-drift-2090.md)
- [2026-11-14-supply-vs-starvation-verdict-2655](../2026-11-14-supply-vs-starvation-verdict-2655.md)
- [2026-11-09-docs-maintainer-2171-remaining-drift-fold](../2026-11-09-docs-maintainer-2171-remaining-drift-fold.md)
- [2026-11-08-refuse-unrunnable-task-shape-2123](../2026-11-08-refuse-unrunnable-task-shape-2123.md)
- ... and 23 more records that mention this lane
