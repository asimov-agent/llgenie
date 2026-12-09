# llgenie-architect

Compiled by `make wiki-entity-build` from `agents/manifest.json`, this lane's own
instruction files and the wiki records that mention it (issue #6215). Do not hand-edit:
`make check-wiki-entities` reddens a committed page that does not match the render.

## What the lane is

- Tree copy: `agents/llgenie-architect/` - SOUL.md (92 lines), 1 skill(s)
- Standing rules its SOUL must state: `never-merge`

## Entry points

The make targets this lane's instruction files name that the Makefile defines:

- `make check-agent-profiles`
- `make check-dispatch-forms`
- `make check-docs`
- `make ci-unit`
- `make dispatch-forms-report`
- `make lane-preflight`
- `make openspec-new`
- `make sync-agent-profile`
- `make test-unit`
- `make tester-fold-live`

## Lanes it works with

- [[llgenie-documentation-maintainer]]
- [[llgenie-planner]]
- [[llgenie-pr-merge-conflict]]
- [[llgenie-pr-reviever]]
- [[llgenie-security]]

## Sources

- [2026-11-30-doc-exemption-count-contract-3490](../2026-11-30-doc-exemption-count-contract-3490.md)
- [2026-11-27-architect-skill-live-ahead-versioning-3111](../2026-11-27-architect-skill-live-ahead-versioning-3111.md)
- [2026-11-09-force-push-rule-1960](../2026-11-09-force-push-rule-1960.md)
- [2026-11-09-architect-soul-never-implement-drop](../2026-11-09-architect-soul-never-implement-drop.md)
- [2026-11-09-architect-fold-live-tree-sync-2168](../2026-11-09-architect-fold-live-tree-sync-2168.md)
- [2026-11-02-pr-rebase-host-skill](../2026-11-02-pr-rebase-host-skill.md)
- [2026-11-02-architect-idle-audit-1245](../2026-11-02-architect-idle-audit-1245.md)
- [2026-11-01-architect-live-sync-1259](../2026-11-01-architect-live-sync-1259.md)
- [2026-10-31-advisory-solicitation-1195](../2026-10-31-advisory-solicitation-1195.md)
- [2026-10-30-agent-profiles-live-only-skill-dir](../2026-10-30-agent-profiles-live-only-skill-dir.md)
- ... and 2 more records that mention this lane
