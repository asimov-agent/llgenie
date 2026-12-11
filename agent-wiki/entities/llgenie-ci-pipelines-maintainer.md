# llgenie-ci-pipelines-maintainer

Compiled by `make wiki-entity-build` from `agents/manifest.json`, this lane's own
instruction files and the wiki records that mention it (issue #6215). Do not hand-edit:
`make check-wiki-entities` reddens a committed page that does not match the render.

## What the lane is

- Tree copy: `agents/llgenie-ci-pipelines-maintainer/` - SOUL.md (113 lines), 1 skill(s)
- Standing rules its SOUL must state: `never-merge`

## Entry points

The make targets this lane's instruction files name that the Makefile defines:

- `make agent-image-installer-sha`
- `make agent-image-push-check`
- `make agent-image-source-check`
- `make auto-merge`
- `make bot-preflight`
- `make bots-restore-health`
- `make build-engine`
- `make changes-index`
- `make check-dispatch-forms`
- `make check-docs`
- `make check-empty-files`
- `make check-engine-launchers`
- `make check-holds`
- `make check-import-roots`
- `make check-pr-acceptance`
- `make check-pr-acceptance-form`
- `make check-pr-agents-line`
- `make check-pr-base`
- `make check-pr-closing`
- `make check-pr-openspec-change`
- ... and 32 more named in the lane's skill files

## Lanes it works with

- [[llgenie-issse-implementer]]
- [[llgenie-planner]]
- [[llgenie-pr-merge-conflict]]

## Sources

- [2026-11-30-rebase-sweep-stale-behind-docs-3487](../2026-11-30-rebase-sweep-stale-behind-docs-3487.md)
- [2026-11-30-architecture-registry-sync-refuse-contract-3483](../2026-11-30-architecture-registry-sync-refuse-contract-3483.md)
- [2026-11-30-acceptance-run-proof-measured-head-3357](../2026-11-30-acceptance-run-proof-measured-head-3357.md)
- [2026-11-29-stale-behind-readout-3316](../2026-11-29-stale-behind-readout-3316.md)
- [2026-11-29-ci-monitor-triage-gql504](../2026-11-29-ci-monitor-triage-gql504.md)
- [2026-11-29-ci-monitor-triage-3161](../2026-11-29-ci-monitor-triage-3161.md)
- [2026-11-29-ci-monitor-pr3180-dirty-dispatch](../2026-11-29-ci-monitor-pr3180-dirty-dispatch.md)
- [2026-11-29-acceptance-measured-head-3359](../2026-11-29-acceptance-measured-head-3359.md)
- [2026-11-23-ci-monitor-triage-3019](../2026-11-23-ci-monitor-triage-3019.md)
- [2026-11-22-host-ci-monitor-cron-3013](../2026-11-22-host-ci-monitor-cron-3013.md)
- ... and 16 more records that mention this lane
