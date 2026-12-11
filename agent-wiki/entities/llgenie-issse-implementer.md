# llgenie-issse-implementer

Compiled by `make wiki-entity-build` from `agents/manifest.json`, this lane's own
instruction files and the wiki records that mention it (issue #6215). Do not hand-edit:
`make check-wiki-entities` reddens a committed page that does not match the render.

## What the lane is

- Tree copy: `agents/llgenie-issse-implementer/` - SOUL.md (69 lines), 3 skill(s)
- Standing rules its SOUL must state: `never-merge`

## Entry points

The make targets this lane's instruction files name that the Makefile defines:

- `make agent-access-report`
- `make agent-skills-report`
- `make bot-preflight`
- `make build-engine`
- `make changes-index`
- `make changes-index-report`
- `make changes-resolve`
- `make check-agent-access`
- `make check-agent-skills`
- `make check-architecture-census`
- `make check-dispatch-forms`
- `make check-docs`
- `make check-engine-coverage`
- `make check-engine-params`
- `make check-engine-skill-gap`
- `make check-host-space`
- `make check-import-roots`
- `make check-pr-acceptance`
- `make check-pr-agents-line`
- `make check-pr-authors`
- ... and 42 more named in the lane's skill files

## Lanes it works with

- [[llgenie-architect]]
- [[llgenie-ci-pipelines-maintainer]]
- [[llgenie-documentation-maintainer]]
- [[llgenie-engine-improver]]
- [[llgenie-planner]]
- [[llgenie-pr-merge-conflict]]
- [[llgenie-pr-reviever]]
- [[llgenie-security]]

## Sources

- [2026-11-29-ci-monitor-pr3180-dirty-dispatch](../2026-11-29-ci-monitor-pr3180-dirty-dispatch.md)
- [2026-11-28-merged-branch-push-guard-3146](../2026-11-28-merged-branch-push-guard-3146.md)
- [2026-11-19-hermes-model-chain-2929](../2026-11-19-hermes-model-chain-2929.md)
- [2026-11-19-agent-access-policy-2923](../2026-11-19-agent-access-policy-2923.md)
- [2026-11-17-agent-fold-issse-bulk-2877](../2026-11-17-agent-fold-issse-bulk-2877.md)
- [2026-11-17-agent-fold-drift-2090](../2026-11-17-agent-fold-drift-2090.md)
- [2026-11-16-agent-profiles-rule-scope-2330](../2026-11-16-agent-profiles-rule-scope-2330.md)
- [2026-11-09-agent-profile-fold-2173](../2026-11-09-agent-profile-fold-2173.md)
- [2026-11-08-refuse-unrunnable-task-shape-2123](../2026-11-08-refuse-unrunnable-task-shape-2123.md)
- [2026-11-08-issse-implementer-home-portability](../2026-11-08-issse-implementer-home-portability.md)
- ... and 25 more records that mention this lane
