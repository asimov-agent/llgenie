# llgenie-security

Compiled by `make wiki-entity-build` from `agents/manifest.json`, this lane's own
instruction files and the wiki records that mention it (issue #6215). Do not hand-edit:
`make check-wiki-entities` reddens a committed page that does not match the render.

## What the lane is

- Tree copy: `agents/llgenie-security/` - SOUL.md (128 lines), 2 skill(s)
- Standing rules its SOUL must state: `never-implement`

## Entry points

The make targets this lane's instruction files name that the Makefile defines:

- `make bot-preflight`
- `make check-agent-profiles`
- `make check-docs`
- `make check-engine-launchers`
- `make check-security-scan`
- `make ci-unit`
- `make lint`
- `make sbom`
- `make security-bumps`
- `make security-bumps-plan`
- `make security-issues`
- `make security-issues-plan`
- `make security-scan`
- `make security-scan-all`
- `make security-verdict`
- `make sync-agent-profile`
- `make test-variant-image`
- `make tester-fold-live`

## Lanes it works with

- [[llgenie-issse-implementer]]
- [[llgenie-planner]]
- [[llgenie-pr-reviever]]

## Sources

- [2026-11-30-security-trigger-fail-closed-3441](../2026-11-30-security-trigger-fail-closed-3441.md)
- [2026-11-30-security-handoff-step-presence-3418](../2026-11-30-security-handoff-step-presence-3418.md)
- [2026-11-29-prose-run-id-tick-citation-3253](../2026-11-29-prose-run-id-tick-citation-3253.md)
- [2026-11-29-forced-dispatch-live-vehicle-3303](../2026-11-29-forced-dispatch-live-vehicle-3303.md)
- [2026-11-09-llgenie-security-profile-fold-2178](../2026-11-09-llgenie-security-profile-fold-2178.md)
- [2026-11-09-ci-scope-engines-units-battery](../2026-11-09-ci-scope-engines-units-battery.md)
- [2026-11-06-security-read-the-failing-job-log-pointer-1849](../2026-11-06-security-read-the-failing-job-log-pointer-1849.md)
- [2026-11-06-security-idle-audit-sync-1784](../2026-11-06-security-idle-audit-sync-1784.md)
- [2026-11-04-security-idle-audit-1773](../2026-11-04-security-idle-audit-1773.md)
- [2026-11-03-security-scan-ops-fold](../2026-11-03-security-scan-ops-fold.md)
- ... and 9 more records that mention this lane
