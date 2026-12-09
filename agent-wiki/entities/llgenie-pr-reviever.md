# llgenie-pr-reviever

Compiled by `make wiki-entity-build` from `agents/manifest.json`, this lane's own
instruction files and the wiki records that mention it (issue #6215). Do not hand-edit:
`make check-wiki-entities` reddens a committed page that does not match the render.

## What the lane is

- Tree copy: `agents/llgenie-pr-reviever/` - SOUL.md (109 lines), 1 skill(s)
- Standing rules its SOUL must state: `never-merge`, `never-implement`

## Entry points

The make targets this lane's instruction files name that the Makefile defines:

- `make bot-preflight`
- `make bot-verdict`
- `make bot-verdict-claim`
- `make bot-verdict-claim-check`
- `make bot-verdict-done`
- `make changes-index`
- `make changes-resolve`
- `make check-agent-skills`
- `make check-dispatch-forms`
- `make check-docs`
- `make check-pr-acceptance`
- `make check-pr-agents-line`
- `make check-pr-authors`
- `make check-pr-openspec-change`
- `make ci-openspec`
- `make ci-unit`
- `make lint`
- `make openspec-validate`
- `make render-trend-list-matrix`
- `make sync-agent-profile`
- ... and 3 more named in the lane's skill files

## Lanes it works with

- [[llgenie-ci-pipelines-maintainer]]
- [[llgenie-documentation-maintainer]]
- [[llgenie-issse-implementer]]
- [[llgenie-planner]]
- [[llgenie-pr-merge-conflict]]
- [[llgenie-status-keeper]]

## Sources

- [2026-12-06-fleet-sop-6212](../2026-12-06-fleet-sop-6212.md)
- [2026-12-04-agent-profile-tree-fold-3537](../2026-12-04-agent-profile-tree-fold-3537.md)
- [2026-12-03-rebase-verdict-claim-token-3469](../2026-12-03-rebase-verdict-claim-token-3469.md)
- [2026-12-03-bot-verdict-run-token](../2026-12-03-bot-verdict-run-token.md)
- [2026-12-03-bot-verdict-claim-targets](../2026-12-03-bot-verdict-claim-targets.md)
- [2026-11-30-doc-exemption-count-contract-3490](../2026-11-30-doc-exemption-count-contract-3490.md)
- [2026-11-29-soul-claim-version-3282](../2026-11-29-soul-claim-version-3282.md)
- [2026-11-29-rebase-sweep-verdict-claim-3271](../2026-11-29-rebase-sweep-verdict-claim-3271.md)
- [2026-11-29-rebase-skill-live-lines-3320](../2026-11-29-rebase-skill-live-lines-3320.md)
- [2026-11-29-pr-reviever-verdict-retraction-3314](../2026-11-29-pr-reviever-verdict-retraction-3314.md)
- ... and 24 more records that mention this lane
