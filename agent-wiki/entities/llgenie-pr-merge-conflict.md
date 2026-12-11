# llgenie-pr-merge-conflict

Compiled by `make wiki-entity-build` from `agents/manifest.json`, this lane's own
instruction files and the wiki records that mention it (issue #6215). Do not hand-edit:
`make check-wiki-entities` reddens a committed page that does not match the render.

## What the lane is

- Tree copy: `agents/llgenie-pr-merge-conflict/` - SOUL.md (111 lines), 1 skill(s)
- Standing rules its SOUL must state: `never-merge`

## Entry points

The make targets this lane's instruction files name that the Makefile defines:

- `make bot-preflight`
- `make changes-index`
- `make check-agent-profiles`
- `make check-architecture-census`
- `make check-docs`
- `make check-import-roots`
- `make check-pr-acceptance`
- `make check-pr-base`
- `make check-pr-hygiene`
- `make check-registry`
- `make check-registry-keys`
- `make check-wiring`
- `make ci-unit`
- `make lint`
- `make openspec-validate`
- `make sync-agent-profile`
- `make test-unit`
- `make tester-fold-live`
- `make worktree-prune`

## Lanes it works with

- [[llgenie-ci-pipelines-maintainer]]
- [[llgenie-documentation-maintainer]]
- [[llgenie-issse-implementer]]
- [[llgenie-planner]]
- [[llgenie-pr-reviever]]
- [[llgenie-security]]
- [[llgenie-tester]]

## Sources

- [2026-12-04-agent-profile-tree-fold-3537](../2026-12-04-agent-profile-tree-fold-3537.md)
- [2026-11-30-sweep-measurement-pitfalls-3500](../2026-11-30-sweep-measurement-pitfalls-3500.md)
- [2026-11-29-rebase-when-behind](../2026-11-29-rebase-when-behind.md)
- [2026-11-29-rebase-sweep-inflight-deferred-3257](../2026-11-29-rebase-sweep-inflight-deferred-3257.md)
- [2026-11-29-rebase-skill-live-lines-3320](../2026-11-29-rebase-skill-live-lines-3320.md)
- [2026-11-29-ci-monitor-pr3180-dirty-dispatch](../2026-11-29-ci-monitor-pr3180-dirty-dispatch.md)
- [2026-11-29-agent-image-pip-pm-digest-3161](../2026-11-29-agent-image-pip-pm-digest-3161.md)
- [2026-11-28-three-lane-skill-fold-3148](../2026-11-28-three-lane-skill-fold-3148.md)
- [2026-11-17-agent-test-controls-2883](../2026-11-17-agent-test-controls-2883.md)
- [2026-11-17-agent-fold-prrebase-2090](../2026-11-17-agent-fold-prrebase-2090.md)
- ... and 35 more records that mention this lane
