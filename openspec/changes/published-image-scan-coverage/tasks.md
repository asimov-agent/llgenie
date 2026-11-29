# Tasks — published-image-scan-coverage

Issue: [#3157](https://github.com/asimov-agent/llgenie/issues/3157)

- [x] 1. OpenSpec change-first scaffold (`make openspec-new NAME=published-image-scan-coverage`) and proposal/spec/tasks authored before the PR; issue's six sections and the no-skip constraint read at head `11681f11b4b1d28a79764fdb25c8d13bf228af2e`.
- [x] 2. `scripts/security_scan.py`: the publish cell writes a per-cell `published-scan-<engine>-<variant>.meta.json` with engine, variant and exact `ref@sha256`; added `published_cells`, `scanned_cells`, `coverage`, `check_coverage`, `collect_published_reports`, `published_scan_slug`, the `coverage` / `collect-published` CLI commands, and wiring assertions in `check()` that both lanes carry their half and the scan keeps `continue-on-error: true`.
- [x] 3. `scripts/fetch_published_scans.py` (new): `gh api` run discovery + `gh run download` of `published-scan-*` artifacts through the `proc.py` seam, folding into the same reports dir via `collect_published_reports`; wired to `make security-published-reports STAGING=<dir>`.
- [x] 4. `mk/security.mk` + `Makefile`: `security-scan-coverage` and `security-published-reports` targets, both in `.PHONY`; `make check-wiring` still green.
- [x] 5. `.github/workflows/engine-build.yml`: publish-cell artifact upload keyed by engine/variant with 30-day retention; scan step still `continue-on-error: true`, no weakening.
- [x] 6. `.github/workflows/security-scan.yml`: fold artifacts and assert coverage before the verdict; both captured, both raised by the LAST step after issues are filed; `actions: read` added to top-level and job permissions; trigger surface still schedule/dispatch only.
- [x] 7. `containers/scanned-images.json` note documents the publish-artifact handoff for cells outside the allow-list.
- [x] 8. `tests/test_security_scan.py`: subset assertion with NEGATIVE CONTROL, live-matrix set, unattributed-meta refusal, publish meta key/digest, artifact dedupe, and strengthened committed-wiring test; `83 passed` on `tests/test_security_scan.py` in `llgenie/test:latest`.
- [x] 9. Note trio: `agent-wiki/2026-11-29-published-image-scan-coverage-3157.md`, one-row `docs/changes.d/2026-11-29-published-image-scan-coverage-3157.md`, `make changes-index` regenerated `CHANGES.md`; `make check-docs` green.
- [x] 10. Verification at the current head: `make openspec-validate NAME=published-image-scan-coverage`, `make openspec-tasks-check`, `make check-docs`, `make check-wiring`, `make check-pr-hygiene`, `make test-unit`, plus workflow/gate checks green; PR body carries plain `closes #3157`, AGENTS/BASE stamps, and ACs ticked only for head-proven items.
