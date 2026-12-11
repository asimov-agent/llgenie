# llgenie-engine-improver

Compiled by `make wiki-entity-build` from `agents/manifest.json`, this lane's own
instruction files and the wiki records that mention it (issue #6215). Do not hand-edit:
`make check-wiki-entities` reddens a committed page that does not match the render.

## What the lane is

- Tree copy: `agents/llgenie-engine-improver/` - SOUL.md (113 lines), 1 skill(s)
- Standing rules its SOUL must state: `never-merge`

## Entry points

The make targets this lane's instruction files name that the Makefile defines:

- `make bot-preflight`
- `make build-engine`
- `make build-engine-base`
- `make changes-index`
- `make changes-index-report`
- `make check-agent-profiles`
- `make check-agent-profiles-ratchet`
- `make check-agent-skills`
- `make check-architecture-census`
- `make check-docs`
- `make check-engine-capabilities`
- `make check-engine-launchers`
- `make check-engine-params`
- `make check-engine-skill-gap`
- `make check-import-roots`
- `make check-pr-agents-line`
- `make check-pr-authors`
- `make check-pr-base`
- `make check-pr-closing`
- `make check-pr-hygiene`
- ... and 46 more named in the lane's skill files

## Lanes it works with

- [[llgenie-issse-implementer]]
- [[llgenie-planner]]
- [[llgenie-pr-reviever]]

## Sources

- [2026-12-06-fleet-sop-6212](../2026-12-06-fleet-sop-6212.md)
- [2026-11-30-engine-arm-rule-3484](../2026-11-30-engine-arm-rule-3484.md)
- [2026-11-29-host-launcher-serving-drift-3172](../2026-11-29-host-launcher-serving-drift-3172.md)
- [2026-11-28-three-lane-skill-fold-3148](../2026-11-28-three-lane-skill-fold-3148.md)
- [2026-11-19-engine-gap-ownership-routing-2270](../2026-11-19-engine-gap-ownership-routing-2270.md)
- [2026-11-17-agent-fold-drift-2090](../2026-11-17-agent-fold-drift-2090.md)
- [2026-11-09-agent-profile-fold-2172](../2026-11-09-agent-profile-fold-2172.md)
- [2026-11-08-reactor-route-b-lane-2076](../2026-11-08-reactor-route-b-lane-2076.md)
- [2026-11-08-orchestration-skill-size-2084](../2026-11-08-orchestration-skill-size-2084.md)
- [2026-11-08-bots-host-lane-precedence-2122](../2026-11-08-bots-host-lane-precedence-2122.md)
- ... and 17 more records that mention this lane
