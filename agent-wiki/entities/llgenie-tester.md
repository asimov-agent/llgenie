# llgenie-tester

Compiled by `make wiki-entity-build` from `agents/manifest.json`, this lane's own
instruction files and the wiki records that mention it (issue #6215). Do not hand-edit:
`make check-wiki-entities` reddens a committed page that does not match the render.

## What the lane is

- Tree copy: `agents/llgenie-tester/` - SOUL.md (92 lines), 1 skill(s)
- Standing rules its SOUL must state: `never-merge`

## Entry points

The make targets this lane's instruction files name that the Makefile defines:

- `make changes-index`
- `make check-agent-profiles`
- `make check-architecture-census`
- `make check-dispatch-forms`
- `make check-docs`
- `make check-import-roots`
- `make check-pr-acceptance`
- `make check-pr-authors`
- `make check-pr-closing`
- `make check-report-hygiene`
- `make ci-install`
- `make ci-openspec`
- `make ci-unit`
- `make ci-wait-engine-images`
- `make lint`
- `make openspec-new`
- `make openspec-validate`
- `make sync-agent-profile`
- `make sync-registry`
- `make test-hub-live`
- ... and 3 more named in the lane's skill files

## Lanes it works with

- [[llgenie-planner]]
- [[llgenie-pr-reviever]]

## Sources

- [2026-11-28-three-lane-skill-fold-3148](../2026-11-28-three-lane-skill-fold-3148.md)
- [2026-11-27-fleet-roster-gate-3106](../2026-11-27-fleet-roster-gate-3106.md)
- [2026-11-16-agent-profiles-rule-scope-2330](../2026-11-16-agent-profiles-rule-scope-2330.md)
- [2026-11-10-tester-fold-live-profile-2475](../2026-11-10-tester-fold-live-profile-2475.md)
- [2026-11-09-tester-fold-live-2180](../2026-11-09-tester-fold-live-2180.md)
- [2026-11-08-tester-home-portability](../2026-11-08-tester-home-portability.md)
- [2026-11-08-bots-host-lane-precedence-2122](../2026-11-08-bots-host-lane-precedence-2122.md)
- [2026-11-07-tester-acceptance-criteria-audit-1857](../2026-11-07-tester-acceptance-criteria-audit-1857.md)
- [2026-11-02-tester-live-round16](../2026-11-02-tester-live-round16.md)
- [2026-11-02-tester-live-round15](../2026-11-02-tester-live-round15.md)
- ... and 19 more records that mention this lane
