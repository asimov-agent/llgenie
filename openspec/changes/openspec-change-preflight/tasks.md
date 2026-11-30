# Tasks

- [x] Reproduce: read job `141723557879`'s own log (run `46382147090`, head `fbb14b30f`) and quote the `check-pr-openspec-change` error line; reproduce locally with the real make target/underlying script against a product-code diff with no OpenSpec signal
- [x] Add the OpenSpec change `openspec-change-preflight` (proposal, spec, tasks) before any code edit
- [x] Add `bot_preflight.openspec_change_verdict` reusing `check_pr_hygiene.pr_openspec_change_findings`
- [x] Wire the verdict into `bot_preflight.main`: refuse on a supplied non-compliant body (exit 1), WARN without a body (exit 0), silent on docs-only/human-only ranges
- [x] Regression tests: negative-control refusal with gate name + #1807 + remedy, compliant `OPENSPEC:` body passes, no-body WARN, docs-only/human silence — proven red on the pre-fix tree and green on the fix
- [x] Change-note trio (`agent-wiki/`, `docs/changes.d/`, rendered `CHANGES.md`) + `check-docs` / `lint` / `check-wiring` green
- [x] Final verification: `make openspec-validate NAME=openspec-change-preflight`, `make openspec-tasks-check`, the real `make check-pr-openspec-change` reproduction, and the full hermetic unit battery are green on this head
