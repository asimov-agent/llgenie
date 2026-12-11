# llgenie-planner

Compiled by `make wiki-entity-build` from `agents/manifest.json`, this lane's own
instruction files and the wiki records that mention it (issue #6215). Do not hand-edit:
`make check-wiki-entities` reddens a committed page that does not match the render.

## What the lane is

- Tree copy: `agents/llgenie-planner/` - SOUL.md (209 lines), 30 skill(s)
- Standing rules its SOUL must state: `never-implement`, `never-merge`

## Entry points

The make targets this lane's instruction files name that the Makefile defines:

- `make agent-image`
- `make agent-image-push-check`
- `make agent-image-ref`
- `make agent-jev-preflight`
- `make agent-shell-keys-check`
- `make agent-skills-report`
- `make agents-read-venv`
- `make auto-merge`
- `make auto-merge-explain`
- `make auto-merge-recheck`
- `make auto-merge-resolve`
- `make bot-preflight`
- `make build-engine`
- `make build-engines`
- `make build-variant`
- `make changes-index`
- `make changes-resolve`
- `make check-actions`
- `make check-agent-model`
- `make check-agent-profiles`
- ... and 122 more named in the lane's skill files

## Lanes it works with

- [[llgenie-architect]]
- [[llgenie-business-analyst]]
- [[llgenie-ci-pipelines-maintainer]]
- [[llgenie-documentation-maintainer]]
- [[llgenie-engine-improver]]
- [[llgenie-issse-implementer]]
- [[llgenie-pr-merge-conflict]]
- [[llgenie-pr-reviever]]
- [[llgenie-product-manager]]
- [[llgenie-security]]
- [[llgenie-status-keeper]]
- [[llgenie-tester]]

## Sources

- [2026-12-04-agent-profile-tree-fold-3537](../2026-12-04-agent-profile-tree-fold-3537.md)
- [2026-11-30-tick-board-delegated-db-fallback-3421](../2026-11-30-tick-board-delegated-db-fallback-3421.md)
- [2026-11-30-pipeline-card-stays-on-lane](../2026-11-30-pipeline-card-stays-on-lane.md)
- [2026-11-29-planner-rebase-references-3380](../2026-11-29-planner-rebase-references-3380.md)
- [2026-11-29-ci-monitor-triage-gql504](../2026-11-29-ci-monitor-triage-gql504.md)
- [2026-11-29-ci-monitor-triage-3161](../2026-11-29-ci-monitor-triage-3161.md)
- [2026-11-29-ci-monitor-pr3180-dirty-dispatch](../2026-11-29-ci-monitor-pr3180-dirty-dispatch.md)
- [2026-11-28-agent-image-checkout-skills-3132](../2026-11-28-agent-image-checkout-skills-3132.md)
- [2026-11-27-planner-waiting-is-not-an-outcome-3109](../2026-11-27-planner-waiting-is-not-an-outcome-3109.md)
- [2026-11-27-architecture-four-merges-reaudit-3095](../2026-11-27-architecture-four-merges-reaudit-3095.md)
- ... and 80 more records that mention this lane
