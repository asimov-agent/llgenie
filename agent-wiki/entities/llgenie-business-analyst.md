# llgenie-business-analyst

Compiled by `make wiki-entity-build` from `agents/manifest.json`, this lane's own
instruction files and the wiki records that mention it (issue #6215). Do not hand-edit:
`make check-wiki-entities` reddens a committed page that does not match the render.

## What the lane is

- Tree copy: `agents/llgenie-business-analyst/` - SOUL.md (62 lines), 1 skill(s)
- Standing rules its SOUL must state: `never-implement`, `never-merge`

## Entry points

The make targets this lane's instruction files name that the Makefile defines:

- `make check-agent-skills`
- `make check-fleet-map`
- `make check-issue-bodies`
- `make issue-bodies-report`

## Lanes it works with

- [[llgenie-planner]]
- [[llgenie-product-manager]]

## Sources

- [index](../index.md)
- [2026-11-09-agent-profile-fold-2169](../2026-11-09-agent-profile-fold-2169.md)
- [2026-11-02-agents-role-profiles-fold-1341](../2026-11-02-agents-role-profiles-fold-1341.md)
